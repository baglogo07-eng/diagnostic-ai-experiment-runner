# Statistical methods and results

Accuracy is the proportion of fully correct diagnoses among assessable interviews within each source/model. Use the two-sided Wilson 95% interval with z = 1.95996. Raw denominators and interval endpoints are in `data/accuracy.csv` and the results report. Intervals quantify sampling-style uncertainty conditional on this analysis and do not make the hand-selected cases representative.

The same case was answered by each model. Within each source, use only pairs for which both diagnosis classes are assessable. Let d per case be +1 where only the left model is fully correct, −1 where only the right model is fully correct and 0 otherwise. The reported difference is mean(d). For an adjusted paired Wald interval add one +1 and one −1, use the adjusted sample mean and sample SD divided by the square root of the adjusted n, then apply ±1.96 SE and limit to [−1,1]. Table values are percentage points. All intervals include zero. No p-values were calculated or claimed.

| source | left | right | n | left_only | right_only | difference | low | high |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Human approved | OpenAI | Claude | 20 | 2 | 1 | 5 | -15.752 | 24.843 |
| Human approved | OpenAI | Gemini | 20 | 3 | 0 | 15 | -5.902 | 33.175 |
| Human approved | Claude | Gemini | 20 | 3 | 1 | 10 | -12.904 | 31.086 |
| Claude independent | OpenAI | Claude | 20 | 2 | 1 | 5 | -15.752 | 24.843 |
| Claude independent | OpenAI | Gemini | 20 | 3 | 0 | 15 | -5.902 | 33.175 |
| Claude independent | Claude | Gemini | 20 | 3 | 1 | 10 | -12.904 | 31.086 |

## Grader agreement

Exact agreement is the diagonal count divided by the number of interviews jointly classified in the three assessable categories. Expected agreement multiplies the graders’ marginal class shares and sums them. Unweighted Cohen’s κ = (observed − expected)/(1 − expected). The pooled result is 57/60 = 95%, κ 0.879. These are repeated interviews across cases. The pooled statistic is descriptive and no independence-based interval is reported.

| model | n | agreement | kappa |
| --- | --- | --- | --- |
| OpenAI | 20 | 95 | 0.857 |
| Claude | 20 | 95 | 0.875 |
| Gemini | 20 | 95 | 0.894 |
| All models | 60 | 95 | 0.879 |

Score agreement uses paired fully assessable categories, signed Claude minus human mean and median, mean absolute difference and exact matches. Ranking comparisons use only cases fully assessable across all models and graders. See `data/score_agreement.csv` and `data/rankings.csv`. Twenty pairs limit precision, particularly with few discordant pairs. Complexity strata are descriptive.

**Source queries.** Run ID `round1-23a4e7fa-81c9-477c-9159-cb825d438c1a`. Use `experiments.manifest` for configuration, `interviews.result` for completed predictions and message events, and `interview_failures` for recorded failed attempts. Select each latest original revision by `MAX(revision)` per experiment/case/provider in `dashboard_grade_reviews` and retain status `Approved`. Read the latest `kind='claude'` event per case/slot in `independent_review_events` and join `independent_blind_map` to providers. Read the latest row per case/provider from `diagnostic_correctness_reviews` when present. The package uses the current `research_analysis.load` projection and the saved Codex proposal records in `round1_adjudications.json` and `grade_review.py` separately from human revisions. CSV filenames beside each table identify its derivation. All SQLite queries were read-only with respect to experiment data.
