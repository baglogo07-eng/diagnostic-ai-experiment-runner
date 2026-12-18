# Can AI Diagnose? A Comparative Study of Generative AI Models

CSC 668 Artificial Intelligence · American University

## Project overview

Diagnostic AI Lab evaluates how generative AI models gather information and reach a final diagnosis in simulated patient interviews. OpenAI (`gpt-6.2-sol`), Claude (`claude-sonnet-4-6`), and Gemini (`gemini-3.8-flash`) each completed the same 20 cases. These are the exact model IDs recorded in the run, which may be provider aliases. The study reports diagnosis correctness separately from overall interview quality. Start with the [Professor’s Guide](PROFESSOR_REVIEW_GUIDE.md).

## Research background and questions

Tu et al.’s AMIE study motivated the interactive diagnostic-dialogue design. This course project compares three general-purpose model configurations on a deterministic simulator with structured requests. The cases were adapted into patient openings and fact bundles so the models had to acquire evidence and the simulator could control when findings appeared. Published reports may have been encountered during model training. The project did not measure exposure or memorization. [Tu et al. (2025)](https://doi.org/10.1038/s41586-025-08866-7)

The study compares diagnosis correctness on the same cases, performance by case complexity, history-taking, differential diagnosis, testing, reasoning and safety, and observed interview behavior. It also measures agreement between human-approved and independent Claude grading. The inspected project records contain no prespecified directional hypothesis or prospective power calculation.

## Dataset

The source was MedR-Bench, a structured benchmark derived from published clinical case reports. The local cohort was extracted from a Google Sheet TSV containing 20 unique case records. The study classified 10 as straightforward and 10 as complex. The selection and difficulty rationale are incompletely documented, so the analysis treats the cohort as selected and the complexity split as descriptive. [MedR-Bench data](https://github.com/MAGIC-AI4Med/MedRBench/tree/main/data/MedRBench)

The [20 adapted simulator cases](submission/cases/) use opaque IDs, complexity, patient openings, and topic-to-fact bundles. Gated test bundles record the first turn on which they can be requested. The upstream source records are linked above. The adapted teaching files exclude private source mappings and source prose. Dataset attribution and reuse terms are documented in the [submission data note](submission/README.md).

## System architecture

![Diagnostic AI Lab architecture](final-presentation-evidence/architecture-diagram.svg)

The Python runner builds one fresh context per case/model pair and adapts requests for OpenAI Chat Completions, Anthropic Messages, and Gemini generateContent. All providers saw the same opening and eight canonical topics for each case. The deterministic matcher resolves a topic and returns its frozen facts. There are at most 10 turns. Initial testing unlocks at request turn 3 and focused testing at request turn 5. Available findings appear on the next turn. An early request returns a generic unavailable message. Malformed responses consume a turn and prompt a format correction. A valid final JSON answer ends the interview.

SQLite stores manifests, transcripts, historical failed attempts, grades, review revisions, and the independent A/B/C mapping. The local Python HTTP server and HTML/CSS/JavaScript dashboard read those records for results, case review, and research analysis. See the [architecture](final-presentation-evidence/architecture.md) and [exact protocol](final-presentation-evidence/methodology.md).

## Repository structure

| Path | Contents |
|---|---|
| [diagnostic_ai_lab/](diagnostic_ai_lab/) | Python runner, provider adapters, simulator, grading and dashboard |
| [submission/](submission/) | Adapted cases and all 60 saved interview transcripts |
| [final-presentation-evidence/](final-presentation-evidence/) | Protocol, scoring, statistical results, case studies, figures and chart data |
| [docs/](docs/) | Runner and grading implementation notes |
| [tests/](tests/) | Offline tests, including loopback dashboard checks |
| [examples/](examples/) | Fictional cases for offline smoke tests |

## Install and run locally

Requires Python 3.10 or later. The application has no third-party runtime dependencies declared.

```sh
git clone https://github.com/baglogo07-eng/diagnostic-ai-experiment-runner.git
cd diagnostic-ai-experiment-runner
git switch codex/csc668-final-submission
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
python -m unittest discover -s tests
```

### Dashboard

For a checkout with the original SQLite database supplied separately by the researcher, start the server from the project root:

```sh
python -m diagnostic_ai_lab.monitor --dashboard --port 8766 --db data/live-smoke-2026-12-06.sqlite3
```

Open [the local dashboard](http://127.0.0.1:8766/). Runner Results works from the database. The completed grading and analysis tabs also require the original frozen runtime directory expected by `grade_review.py` and `independent_review.py`. The static submission below is self-contained and requires neither that directory nor Python.

For an offline dashboard smoke test, use the fictional cases and a separate scratch database. The command uses mock providers when `--live` is absent.

```sh
python -m diagnostic_ai_lab.cli run --cases examples/fictional_cases.json --experiment-id offline-demo --db data/offline-demo.sqlite3
python -m diagnostic_ai_lab.monitor --dashboard --port 8766 --db data/offline-demo.sqlite3
```

### Optional provider setup

For a separate live run only, copy [.env.example](.env.example) to `.env`, fill in the provider credentials, and export them in your shell:

```sh
cp .env.example .env
# Edit .env with your own credentials before sourcing it.
set -a
source .env
set +a
```

The CLI reads environment variables. Provider API runs require an explicit `--live` flag and may incur charges. Use a new experiment ID and database for a new study. See the [runner reference](docs/runner-reference.md) for argument examples and commands for offline reporting.

## Review the completed experiment without API keys

| Evidence | Location |
|---|---|
| 20 adapted case files | [submission/cases/](submission/cases/) |
| All 60 saved interview message sequences and their final diagnoses | [submission/interviews.json](submission/interviews.json) |
| Latest human-approved grades and imported independent Claude grades, alongside original Codex proposals | [grade-provenance.csv](final-presentation-evidence/data/grade-provenance.csv) |
| Case-level grade comparisons, coverage and approval reasons | [case-comparisons.csv](final-presentation-evidence/data/case-comparisons.csv) |
| Statistical methods and uncertainty intervals | [statistics.md](final-presentation-evidence/statistics.md), [paired.csv](final-presentation-evidence/data/paired.csv) |
| Charts and underlying tables | [charts/](final-presentation-evidence/charts/), [data/](final-presentation-evidence/data/) |
| CASE_002 | [case study](final-presentation-evidence/case-studies.md#case_002--complex), [evidence timeline](final-presentation-evidence/charts/case-002-evidence-timeline.svg) |
| Presentation materials | [timed presentation outline](final-presentation-evidence/presentation-outline.md). The Spaces slide deck is a separate artifact. |

The original SQLite database is authoritative. The checked-in submission is a read-only evidence snapshot. The **Human approved** rows are the finalized original grading decisions. **Claude independent** rows are imported blind grades. **Codex original** rows preserve the prior proposals for comparison. The legacy exact-label scorer and fictional examples serve other workflows.

For an additional protocol check, see the [analysis of early blocked test requests](final-presentation-evidence/blocked-request-analysis.md). Models followed the same protocol and could receive different clinical evidence based on their requests, timing gates and format corrections.

## Grading methodology

| Category | Points |
|---|---:|
| Diagnostic accuracy | 40 |
| Differential diagnosis | 15 |
| History-taking | 15 |
| Diagnostic testing | 15 |
| Clinical reasoning and safety | 15 |

Diagnosis tiers are 40 for fully correct or clinically equivalent, 30 for the underlying entity, 20 for the correct family or syndrome, 10 for a related plausible diagnosis, and 0 for incorrect or unsupported. Unresolved and unassessable values remain distinct from zero. The original reviewer approved or edited draft grades and could record reasons. The independent Claude evaluator used case-specific randomized A/B/C labels and received transcripts and frozen references with prior grades and provider identities removed. Grader agreement compares classifications within the same interview. Overall score differences compare only jointly assessable 100-point grades. [Rubric and adjudication](final-presentation-evidence/grading-and-adjudication.md)

## Key results

| Model | Human-approved fully correct | Independent Claude fully correct |
|---|---:|---:|
| OpenAI | 16/20 (80%) | 15/20 (75%) |
| Claude | 15/20 (75%) | 14/20 (70%) |
| Gemini | 13/20 (65%) | 12/20 (60%) |

The graders agreed on **57/60 (95%)** of diagnosis classifications. Unweighted Cohen’s κ was **0.879**. Six comparable overall grades differed by more than five points. All reported paired 95% intervals for accuracy differences included zero. [Results](final-presentation-evidence/results.md) · [Agreement data](final-presentation-evidence/data/agreement.csv)

## Limitations

These 20 selected published cases and one completed interview per model/case provide limited precision. The simulator offered a menu and bundled facts. Test gates, formatting errors, and different requests changed evidence access. Grading involved judgment and AI assistance. The records do not document independent clinical-specialist adjudication. CASE_002’s frozen evidence did not substantiate iodine attribution or fulminant severity. The findings describe this simulation. [Threats to validity](final-presentation-evidence/limitations.md)

## Reproducibility

**View the completed experiment.** Open the versioned transcripts, grade and chart CSVs, and reports above. No provider account is required.

**Recompute headline counts from the checked-in grade snapshot.** Run this from the repository root with Python. It groups diagnosis grades by source and model and counts the 40-point tier among assessed grades.

```sh
python - <<'PYTHON'
import csv
from collections import Counter

assessable, correct = Counter(), Counter()
with open("final-presentation-evidence/data/grade-provenance.csv", newline="") as stream:
    for row in csv.DictReader(stream):
        if row["source"] in {"Human approved", "Claude independent"} and row["diagnosis"]:
            group = row["source"], row["model"]
            assessable[group] += 1
            correct[group] += int(row["diagnosis"]) == 40
for group, count in sorted(assessable.items()):
    print(*group, f"{correct[group]}/{count}")
PYTHON
```

**Review or recreate charts from saved results.** With the original local database and runtime files mounted in the expected locations, use the Research Analysis tab’s SVG and CSV downloads. The analysis can be reviewed directly from the saved CSVs. To inspect or export saved interviews from a local copy of the database:

```sh
python -m diagnostic_ai_lab.cli export --experiment-id round1-23a4e7fa-81c9-477c-9159-cb825d438c1a --db data/live-smoke-2026-12-06.sqlite3
```

**Run a new experiment.** The runner reference documents the explicit live flag and version pinning. A live repeat can cost money and produce different results. The saved manifest, source snapshots, and transcript records support auditing the historical run. [Runner reference](docs/runner-reference.md)

## References

- Tu, T., Schaekermann, M., Palepu, A., et al. (2025). Towards conversational diagnostic artificial intelligence. *Nature, 642*, 442–450. [Paper](https://doi.org/10.1038/s41586-025-08866-7)
- Qiu, P., Wu, C., Liu, S., et al. (2025). Quantifying the reasoning abilities of LLMs on clinical cases. *Nature Communications, 16*, 9799. [Paper](https://doi.org/10.1038/s41467-025-64769-1) · [MedR-Bench dataset](https://github.com/MAGIC-AI4Med/MedRBench/tree/main/data/MedRBench)
