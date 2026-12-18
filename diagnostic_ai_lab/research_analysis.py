"""Read-only analysis of Round 1 grades and observed interview events."""
import csv
import io
import json
import math
from collections import Counter
from itertools import combinations
from statistics import mean, median

from . import independent_review as blind
from .diagnostic_accuracy import CASE_LIMITATIONS, classify
from .grade_review import MAXIMA, load_review

MODELS = ("OpenAI", "Claude", "Gemini")
PROVIDERS = dict(zip(("openai", "anthropic", "gemini"), MODELS))
SOURCES = ("Codex original", "Human approved", "Claude independent")
CATEGORIES = {key: name for key, name in zip(MAXIMA, (
    "Diagnostic accuracy", "Differential", "History-taking", "Testing", "Reasoning and safety"))}
TOPICS = ("additional_history", "associated_history", "exam", "focused_tests",
          "initial_tests", "onset", "relevant_background", "symptom_details")
CLASSES = ("Correct", "Partially Correct", "Incorrect", "Requires Adjudication")


def wilson(correct, n):
    if not n:
        return None, None
    p, z = correct / n, 1.95996398454
    center = (p + z*z/(2*n)) / (1 + z*z/n)
    width = z * math.sqrt(p*(1-p)/n + z*z/(4*n*n)) / (1 + z*z/n)
    return max(0, center-width)*100, min(1, center+width)*100


def scored(grade, category=None):
    if grade is None:
        return None
    if category is None:
        total = grade["totals"]
        return total["earned"] if total["assessable"] == 100 else None
    return grade["scores"][category] if grade["assessable"][category] == MAXIMA[category] else None


def correctness(row, source):
    grade = row["grades"].get(source)
    return grade["classification"] if grade else None


def independent_grade(grade):
    scores = dict.fromkeys(MAXIMA)
    assessable = dict.fromkeys(MAXIMA, 0)
    for key, item in grade["criteria"].items():
        _, maximum, category = blind.ITEMS[key]
        if item["score"] is not None:
            scores[category] = (scores[category] or 0) + item["score"]
            assessable[category] += maximum
    return dict(scores=scores, assessable=assessable,
                totals=dict(earned=grade["total"], assessable=grade["assessable"]),
                classification=classify(scores["diagnosis"]), criteria=grade["criteria"],
                flags=grade["flags"], evaluator=grade["evaluator"])


def load(database, saved):
    originals = load_review(database, saved)["rows"]
    independent = blind.state(database, saved, lambda: {"rows": originals}, comparison=True)
    if not independent.get("complete"):
        raise ValueError("Round 1 analysis requires all 60 independent grades.")
    comparisons = {(r["case_id"], r["provider"]): r["response_id"] for r in independent["comparison"]}
    imported = {(r["case_id"], r["response_id"]): next(
        e["grade"] for e in reversed(r["revisions"]) if e["kind"] == "claude")
        for r in independent["history"]}
    interviews = {(r["case_id"], r["model"]["provider"]): r for r in saved}
    manual = {}
    with blind.open_tables(database) as conn:
        if conn.execute("SELECT 1 FROM sqlite_master WHERE name='diagnostic_correctness_reviews'").fetchone():
            for case, provider, classification, reviewer, notes in conn.execute(
                """SELECT case_id, provider, classification, reviewer, notes
                   FROM diagnostic_correctness_reviews WHERE experiment_id=? ORDER BY revision""",
                (blind.EXPERIMENT,)
            ):
                manual[case, provider] = dict(classification=classification, reviewer=reviewer, notes=notes)
    rows = []
    for original in originals:
        case, provider = original["case_id"], original["provider"]
        key = case, provider
        proposed = original["proposed"]
        codex = {**proposed, "classification": classify(proposed["scores"]["diagnosis"])}
        human = original["history"][-1].copy() if original["status"] == "Approved" else None
        if human:
            human["approved_grade_classification"] = classify(human["scores"]["diagnosis"])
            human["classification"] = manual.get(key, {}).get("classification", human["approved_grade_classification"])
        second = independent_grade(imported[case, comparisons[key]])
        grade_sources = dict(zip(SOURCES, [codex, human, second]))
        interview = interviews[key]
        timeline = []
        topic_states = {topic: [] for topic in TOPICS}
        for turn, entry in enumerate(interview["transcript"][2::2], 1):
            user = interview["transcript"][2*turn-1]
            event = entry.get("patient_response")
            item = dict(turn=turn, simulator=user["message"]["content"], answer=entry["message"]["content"])
            if event:
                match = event["match"]
                topic = match["canonical_topic"]
                status = match["status"]
                delivered = event["delivered"] and match["available"]
                item.update(topic=topic, request=match["requested_topic"], delivered=delivered, status=status)
                if topic in topic_states:
                    topic_states[topic].append("Delivered" if delivered else
                                               "Blocked early" if status == "not_yet_available" else "Requested")
            timeline.append(item)
        gaps = []
        total_delta = None
        category_deltas = {}
        if human:
            left, right = scored(human), scored(second)
            if left is not None and right is not None:
                total_delta = right-left
                if abs(total_delta) > 5:
                    gaps.append("Overall difference > 5")
            for category, label in CATEGORIES.items():
                left, right = scored(human, category), scored(second, category)
                category_deltas[label] = right-left if left is not None and right is not None else None
            if category_deltas["Diagnostic accuracy"] is not None and abs(category_deltas["Diagnostic accuracy"]) >= 10:
                gaps.append("Diagnosis points differ by ≥ 10")
            if human["classification"] in CLASSES[:3] and second["classification"] in CLASSES[:3] and (
                    (human["classification"] == "Correct") != (second["classification"] == "Correct")):
                gaps.append("Correctness disagreement")
        if case in CASE_LIMITATIONS:
            gaps.append("Reference specificity")
        if human and human["classification"] != second["classification"] and (
                "Requires Adjudication" in (human["classification"], second["classification"])):
            gaps.append("Unresolved classification disagreement")
        if any(g is None or g["totals"]["assessable"] < 100 for g in grade_sources.values()):
            gaps.append("Missing or unassessable criteria")
        if any(g and g["classification"] == "Requires Adjudication" for g in grade_sources.values()):
            gaps.append("Requires adjudication")
        rows.append(dict(case=case, model=PROVIDERS[provider], complexity=original["complexity"],
                         opening=json.loads(interview["transcript"][1]["message"]["content"].split("\nTurn")[0]
                                            .removeprefix("Patient opening: "))["statement"],
                         reference=original["reference"], final=interview["prediction"], grades=grade_sources,
                         manual=manual.get(key), topics=topic_states, timeline=timeline, metrics=proposed["metrics"],
                         limitation=CASE_LIMITATIONS.get(case), flags=gaps, total_delta=total_delta,
                         category_deltas=category_deltas))
    return assemble(rows, independent["approved"])


def assemble(rows, independent_approved):
    diagnostic, accuracy, categories, overall, differences, efficiency, turns, topics = [], [], [], [], [], [], [], []
    paired, score_agreement = [], []
    by_model = {model: [r for r in rows if r["model"] == model] for model in MODELS}
    for model, group in by_model.items():
        for source in SOURCES:
            for complexity in ("All", "Straightforward", "Complex"):
                subset = [r for r in group if complexity in ("All", r["complexity"])]
                counts = Counter(correctness(r, source) for r in subset)
                n = sum(counts[k] for k in CLASSES[:3])
                low, high = wilson(counts["Correct"], n)
                accuracy.append(dict(model=model, source=source, complexity=complexity, correct=counts["Correct"],
                                     assessable=n, cases=len(subset), percent=100*counts["Correct"]/n if n else None,
                                     low=low, high=high))
                if complexity == "All":
                    diagnostic.extend(dict(model=model, source=source, classification=k, count=counts[k],
                                           cases=len(subset)) for k in (*CLASSES, None))
        human_correct = [r for r in group if correctness(r, SOURCES[1]) == "Correct"]
        for metric in group[0]["metrics"]:
            for cohort, subset in (("All", group), ("Correct diagnoses", human_correct)):
                values = [int(r["metrics"][metric]) for r in subset]
                efficiency.append(dict(model=model, cohort=cohort, metric=metric, n=len(values),
                                       total=sum(values), mean=mean(values) if values else None,
                                       median=median(values) if values else None))
        for turn in sorted({r["metrics"]["turns"] for r in group}):
            counts = Counter(correctness(r, SOURCES[1]) for r in group if r["metrics"]["turns"] == turn)
            turns.extend(dict(model=model, turns=turn, classification=k, count=v) for k, v in counts.items())
        for r in group:
            differences.append(dict(model=model, case=r["case"], delta=r["total_delta"], flags="; ".join(r["flags"])))
            topics.extend(dict(case=r["case"], model=model, topic=topic,
                               events=" / ".join(states) if states else "Never requested")
                          for topic, states in r["topics"].items())
        for category, label in [*CATEGORIES.items(), (None, "Overall")]:
            matched = [(r, [scored(r["grades"][s], category) for s in SOURCES]) for r in group]
            matched = [(r, grades) for r, grades in matched if all(v is not None for v in grades)]
            for i, source in enumerate(SOURCES):
                result = dict(model=model, source=source, category=label, n=len(matched),
                              mean=mean(v[i] for _, v in matched) if matched else None,
                              maximum=MAXIMA[category] if category else 100)
                (categories if category else overall).append(result)
            comparison = [(scored(r["grades"][SOURCES[1]], category), scored(r["grades"][SOURCES[2]], category))
                          for r in group]
            deltas = [b-a for a, b in comparison if a is not None and b is not None]
            score_agreement.append(dict(model=model, category=label, n=len(deltas),
                mean_difference=mean(deltas) if deltas else None, median_difference=median(deltas) if deltas else None,
                mean_absolute_difference=mean(map(abs, deltas)) if deltas else None,
                exact=sum(d == 0 for d in deltas)))
    for source in SOURCES[1:]:
        for left, right in combinations(MODELS, 2):
            a, b = ({r["case"]: correctness(r, source) for r in by_model[m]} for m in (left, right))
            pairs = [(a[c], b[c]) for c in sorted(a.keys() & b.keys()) if a[c] in CLASSES[:3] and b[c] in CLASSES[:3]]
            d = [int(x == "Correct")-int(y == "Correct") for x,y in pairs]
            # Adjusted paired Wald interval uses one added +1 and one added -1.
            adjusted = [*d, 1, -1]
            center = mean(adjusted)
            se = math.sqrt(sum((v-center)**2 for v in adjusted)/(len(adjusted)-1)/len(adjusted))
            paired.append(dict(source=source, left=left, right=right, n=len(d), left_only=d.count(1),
                               right_only=d.count(-1), difference=100*mean(d) if d else None,
                               low=max(-1, center-1.96*se)*100 if d else None,
                               high=min(1, center+1.96*se)*100 if d else None))
    agreement = []
    for label, group in [*by_model.items(), ("All models", rows)]:
        pairs = [(correctness(r, SOURCES[1]), correctness(r, SOURCES[2])) for r in group]
        pairs = [(a,b) for a,b in pairs if a in CLASSES[:3] and b in CLASSES[:3]]
        n = len(pairs)
        observed = sum(a == b for a,b in pairs)/n if n else None
        left, right = Counter(a for a,_ in pairs), Counter(b for _,b in pairs)
        expected = sum(left[k]*right[k] for k in CLASSES[:3])/n**2 if n else None
        agreement.append(dict(model=label, n=n, agreement=100*observed if n else None,
                              kappa=(observed-expected)/(1-expected) if n and expected < 1 else None))
    complete_cases = {r["case"] for r in rows if all(scored(r["grades"][s]) is not None for s in SOURCES)}
    complete_cases = {c for c in complete_cases if all(
         scored(r["grades"][s]) is not None for r in rows if r["case"] == c for s in SOURCES)}
    rankings = [dict(source=s, model=m, cases=len(complete_cases),
                     mean=mean(scored(r["grades"][s]) for r in by_model[m] if r["case"] in complete_cases)
                     if complete_cases else None) for s in SOURCES for m in MODELS]
    for source in SOURCES:
        ranks = [row for row in rankings if row["source"] == source and row["mean"] is not None]
        for row in rankings:
            if row["source"] == source:
                row["rank"] = (1 + sum(other["mean"] > row["mean"] for other in ranks)
                               if row["mean"] is not None else None)
    patterns = []
    for model, group in by_model.items():
        correct = [r for r in group if correctness(r, SOURCES[1]) == "Correct"]
        unsuccessful = [r for r in group if correctness(r, SOURCES[1]) in CLASSES[1:3]]
        for name, selected, choose in (
            ("Fewest valid requests among fully correct interviews", correct, min),
            ("Most valid requests among partially correct or incorrect interviews", unsuccessful, max),
        ):
            if selected:
                example = choose(selected, key=lambda r: r["metrics"]["valid_requests"])
                patterns.append(dict(model=model, pattern=name, case=example["case"],
                                     value=example["metrics"]["valid_requests"]))
        for name, predicate in (
            ("Early finals without focused test delivery",
             lambda r: r["metrics"]["early_final"] and "Delivered" not in r["topics"]["focused_tests"]),
            ("Interviews with a timing block", lambda r: r["metrics"]["blocked_requests"] > 0),
        ):
            selected = [r for r in group if predicate(r)]
            if selected:
                patterns.append(dict(model=model, pattern=name, case=" / ".join(r["case"] for r in selected),
                                     value=len(selected)))
    chart_data = dict(diagnostic=diagnostic, accuracy=accuracy, categories=categories, overall=overall,
                      differences=differences, efficiency=efficiency, turns=turns, topics=topics,
                      paired=paired, agreement=agreement, score_agreement=score_agreement, rankings=rankings, patterns=patterns)
    return dict(rows=rows, datasets=chart_data, verification=dict(interviews=len(rows),
                approved=sum(r["grades"][SOURCES[1]] is not None for r in rows), imported=len(rows),
                independent_approved=independent_approved, manually_adjudicated=sum(r["manual"] is not None for r in rows),
                unresolved={s: sum(correctness(r,s) == CLASSES[3] for r in rows) for s in SOURCES}))


def export_csv(rows):
    stream = io.StringIO(newline="")
    if rows:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return stream.getvalue()
