import unittest

from diagnostic_ai_lab import independent_review as blind
from diagnostic_ai_lab import research_analysis as analysis
from diagnostic_ai_lab.diagnostic_accuracy import classify


class ResearchAnalysisTests(unittest.TestCase):
    def test_unassessable_criterion_does_not_become_a_full_grade(self):
        criteria = {key: {"score": maximum} for key, (_, maximum, _) in blind.ITEMS.items()}
        criteria["interpretation"]["score"] = None
        grade = analysis.independent_grade({
            "criteria": criteria, "total": 95, "assessable": 95, "flags": [], "evaluator": "test",
        })
        self.assertIsNone(analysis.scored(grade))
        self.assertIsNone(analysis.scored(grade, "testing"))
        self.assertEqual(analysis.scored(grade, "diagnosis"), 40)
        self.assertEqual(grade["classification"], "Correct")

    def test_accuracy_denominator_and_source_provenance(self):
        self.assertEqual(classify(None), "Requires Adjudication")
        self.assertIsNone(analysis.scored(None))
        self.assertEqual(analysis.wilson(0, 0), (None, None))
        low, high = analysis.wilson(16, 20)
        self.assertAlmostEqual(low, 58.3983, places=3)
        self.assertAlmostEqual(high, 91.9342, places=3)
        rows = []
        for model in analysis.MODELS:
            for i in range(2):
                grades = {}
                for source, points in zip(analysis.SOURCES, (None, 40 if i == 0 else 0, 30)):
                    maximum = analysis.MAXIMA.copy()
                    maximum["diagnosis"] = 40 if points is not None else 0
                    grades[source] = dict(scores={**maximum, "diagnosis": points}, assessable=maximum,
                        totals=dict(earned=sum(maximum.values())-(40-points) if points is not None else 60,
                                    assessable=sum(maximum.values())), classification=classify(points))
                rows.append(dict(model=model, case=f"CASE_{i+1:03}", complexity="Complex", grades=grades,
                    metrics={"turns": 7, "valid_requests": 4, "early_final": True, "blocked_requests": 0}, topics={"focused_tests": []}, manual=None, flags=[], total_delta=None))
        out = analysis.assemble(rows, 0)["datasets"]
        result = [r for r in out["accuracy"] if r["model"] == "OpenAI" and r["complexity"] == "All"]
        self.assertEqual([(r["correct"], r["assessable"]) for r in result], [(0, 0), (1, 2), (0, 2)])
        overall = [r for r in out["overall"] if r["model"] == "OpenAI"]
        self.assertTrue(all(r["n"] == 0 and r["mean"] is None for r in overall))
        self.assertEqual(sum(r["count"] for r in out["diagnostic"]), 18)
