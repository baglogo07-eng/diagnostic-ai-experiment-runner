# Evaluating Generative AI in Medical Diagnosis: Accuracy, Complexity, and Model Performance

CSC 668 Artificial Intelligence · American University

## Research question and original objectives

The project title is the one supplied in the CSC 668 study brief. The research question is reconstructed from that brief and the recorded design: How often do OpenAI, Claude and Gemini reach the reference diagnosis on the same simulated case reports, and how do correctness and interview behavior vary with case complexity? The study also compares grading sources and documents evidence-access differences. I found no dated protocol with formally specified hypotheses, directional predictions, or a sample-size calculation. Model ordering, complexity effects and grader differences are exploratory/descriptive analyses.

## Dataset and design

The Desktop case package README records extraction from an uploaded Google Sheet TSV, with 20 unique PMC IDs. The preparation and validation scripts created opaque model-facing IDs, checked uniqueness and counts, and kept source records and answer keys private. The early README labels complexity provisional. The later pilot documentation records an audited 10 straightforward / 10 complex split, which matches the saved interviews. A balanced split permits equally sized within-model descriptive strata. The inspected records do not give the original selection rationale, search strategy, exclusions, random sampling procedure, formal complexity thresholds or independent clinical validation of complexity. Source-derived simulator facts were curated from these reports. Source identifiers and answer keys were separated from model-facing data.

## Verified results

20 cases × 3 models yielded 60 completed interviews. The database has 60 legacy `grades` records, 60 approved original dashboard grades and 60 imported Claude independent grades. Zero separate independent human approvals and zero diagnosis-only approvals were recorded. The original Codex proposals are retained separately. The human-approved diagnosis classification uses the diagnosis tier from the approved overall review when no separate decision exists.

| Model | Human approved | Claude independent |
| --- | --- | --- |
| OpenAI | 16/20 (80%) | 15/20 (75%) |
| Claude | 15/20 (75%) | 14/20 (70%) |
| Gemini | 13/20 (65%) | 12/20 (60%) |

Exact three-class agreement was 57/60 (95%), unweighted Cohen’s κ = 0.879. Six fully assessable overall scores differed by more than five points. Rankings on the same 15 fully comparable cases were OpenAI, Claude, Gemini under all three grading sources. Each reported paired 95% accuracy-difference interval includes zero. The experiment supports descriptive conclusions about these simulator cases and settings. It does not establish clinical validity or a general-purpose model ranking.

**Source queries.** Run ID `round1-23a4e7fa-81c9-477c-9159-cb825d438c1a`. Use `experiments.manifest` for configuration, `interviews.result` for completed predictions and message events, and `interview_failures` for recorded failed attempts. Select each latest original revision by `MAX(revision)` per experiment/case/provider in `dashboard_grade_reviews` and retain status `Approved`. Read the latest `kind='claude'` event per case/slot in `independent_review_events` and join `independent_blind_map` to providers. Read the latest row per case/provider from `diagnostic_correctness_reviews` when present. The package uses the current `research_analysis.load` projection and the saved Codex proposal records in `round1_adjudications.json` and `grade_review.py` separately from human revisions. CSV filenames beside each table identify its derivation. All SQLite queries were read-only with respect to experiment data.

See `data/accuracy.csv`, `agreement.csv`, `differences.csv` and `rankings.csv`.

### How to navigate the package

Start with methodology for the exact prompt, architecture for implementation, results and statistics for quantitative claims, and case studies for evidence-level examples. The presentation outline is a timed plan only. All chart data are in the `data` directory. The model-by-category heatmap uses `score_agreement.csv`, while the other chart filenames correspond directly to CSV dataset names. The underlying CASE_002 timeline is `case-002-evidence-timeline.csv`.
