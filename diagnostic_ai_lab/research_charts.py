"""Self-contained, downloadable SVG charts for the Round 1 analysis."""
from html import escape

from .research_analysis import MODELS, SOURCES

COLORS = dict(zip(MODELS, ("#315ac9", "#a34915", "#087a67")))
SERIES = ("#46536c", "#6550a3", "#147b86")
CHARTS = {
    "accuracy": "Diagnostic accuracy by case complexity",
    "diagnostic": "Diagnostic correctness by grader",
    "categories": "Mean scores across the five rubric categories",
    "heatmap": "Model-by-category score differences",
    "overall": "Overall scores by grader",
    "differences": "Case-level overall differences",
    "efficiency": "Turns to final diagnosis",
    "topics": "Interview topics by case and model",
}


def label(x, y, value, size=14, anchor="start"):
    return f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}">{escape(str(value))}</text>'


def rect(x, y, w, h, color):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{color}" rx="3"/>'


def frame(title, caption, body, height):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="1120" height="{height}" '
            f'viewBox="0 0 1120 {height}" role="img"><title>{escape(title)}</title>'
            f'<rect width="1120" height="{height}" fill="#fff"/>'
            '<g font-family="system-ui,sans-serif" fill="#17233b">'
            + label(24, 38, title, 24) + label(24, 65, caption, 13) + "".join(body) + "</g></svg>")


def bars(title, caption, groups):
    body = []
    y = 102
    for heading, entries in groups:
        body.append(label(24, y, heading, 15))
        y += 24
        for name, amount, maximum, annotation, color in entries:
            body.append(label(30, y+12, name, 13))
            body.append(rect(352, y, 520, 14, "#ebeff5"))
            if amount is not None:
                body.append(rect(352, y, max(0, min(520, amount/maximum*520)), 14, color))
            body.append(label(888, y+12, annotation, 13))
            y += 21
        y += 15
    return frame(title, caption, body, y + 16)


def matrix(title, caption, headers, rows, width=118):
    body = [label(150 + i*width + width/2, 102, h, 11, "middle") for i,h in enumerate(headers)]
    y = 114
    for heading, cells in rows:
        body.append(label(24, y+18, heading, 12))
        for i,(value, color) in enumerate(cells):
            x = 150+i*width
            body.extend((rect(x+2,y,width-4,25,color), label(x+width/2,y+17,value,11,"middle")))
        y += 30
    return frame(title,caption,body,y+20)


def chart(name, datasets):
    title = CHARTS[name]
    if name == "accuracy":
        rows = datasets[name]
        return bars(title, "Fully correct / assessable. Wilson 95% intervals are in the CSV.",
                    [(f"{s} · {c}", [(r["model"],r["percent"],100,
                      f'{r["correct"]}/{r["assessable"]} · {r["percent"]:.1f}%' if r["percent"] is not None else "No data",
                      COLORS[r["model"]]) for r in rows if r["source"]==s and r["complexity"]==c])
                     for s in SOURCES[1:] for c in ("All","Straightforward","Complex")])
    if name == "diagnostic":
        return bars(title, "Twenty cases per model. Unresolved and missing are reported separately.",
                    [(f"{s} · {model}", [(r["classification"] or "Missing",r["count"],r["cases"],
                      str(r["count"]),COLORS[model]) for r in datasets[name]
                      if r["source"]==s and r["model"]==model]) for s in SOURCES for model in MODELS])
    if name in ("categories","overall"):
        rows = datasets[name]
        return bars(title, "Three graders compared on the same eligible interviews within each model and category.",
                    [(f"{model} · {cat}", [(r["source"], r["mean"],r["maximum"],
                      f'{r["mean"]:.1f}/{r["maximum"]} · n={r["n"]}' if r["mean"] is not None else "No data",
                      SERIES[SOURCES.index(r["source"])]) for r in rows if r["model"]==model and r["category"]==cat])
                     for cat in dict.fromkeys(r["category"] for r in rows) for model in MODELS])
    if name == "heatmap":
        values = datasets["score_agreement"]
        return matrix(title, "Mean Claude minus human points. Each cell shows the paired sample size.",
                      list(dict.fromkeys(r["category"] for r in values)),
                      [(model, [delta_cell(r["mean_difference"], f' · n={r["n"]}')
                                for r in values if r["model"]==model]) for model in MODELS], 157)
    if name == "differences":
        rows = datasets[name]
        body = []
        for i, case in enumerate(sorted({r["case"] for r in rows})):
            y = 111 + i*30
            body.append(label(24, y+9, case, 12))
            for j, model in enumerate(MODELS):
                row = next(r for r in rows if r["case"]==case and r["model"]==model)
                value = row["delta"]
                if value is None:
                    body.append(label(780+j*100,y+9,"—",12))
                    continue
                length = value*9
                body.append(rect(480+min(length,0),y+j*6,max(1,abs(length)),5,COLORS[model]))
                body.append(label(780+j*100,y+9,f"{value:+g}",12))
        body.append('<line x1="480" y1="101" x2="480" y2="708" stroke="#8291aa"/>')
        body.extend(label(780+j*100, 96, model, 13) for j,model in enumerate(MODELS))
        return frame(title,"Claude minus human, full grades only. Right-hand values are points.",body,740)
    if name == "efficiency":
        return bars(title, "Turns are descriptive only. Correct subset uses human-approved diagnosis classifications.",
                    [(f'{r["model"]} · {r["cohort"]}', [(kind,r[kind.lower()],10,
                       f'{r[kind.lower()]:.1f} · n={r["n"]}' if r["n"] else "No data", COLORS[r["model"]])
                       for kind in ("Mean","Median")]) for r in datasets[name] if r["metric"]=="turns"])
    rows = datasets["topics"]
    return matrix(title,"D delivered · B blocked early · R requested without delivery · — never requested. B+D indicates both occurred.",
                  [r["topic"].replace("_"," ") for r in rows[:8]],
                  [(case+" "+model, [topic_cell(r["events"]) for r in rows if r["case"]==case and r["model"]==model])
                   for case in sorted({r["case"] for r in rows}) for model in MODELS])


def delta_cell(value, suffix=""):
    if value is None:
        return "—" + suffix, "#eef0f4"
    strong = abs(value) >= 3
    color = ("#a1dcd0" if strong else "#d7f1eb") if value > 0 else (
        "#ffc8b4" if strong else "#ffe6dd") if value < 0 else "#eef0f4"
    return f"{value:+.1f}" + suffix, color


def topic_cell(events):
    signal = "+".join(short for word,short in (("Blocked early","B"), ("Delivered","D"), ("Requested","R"))
                      if word in events)
    return signal or "—", ("#ead9fa" if "B" in signal else "#c0eade" if "D" in signal
                            else "#ffe4ba" if signal else "#eef0f4")
