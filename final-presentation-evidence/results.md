# Diagnostic and grader results

**Source queries.** Run ID `round1-23a4e7fa-81c9-477c-9159-cb825d438c1a`. Use `experiments.manifest` for configuration, `interviews.result` for completed predictions and message events, and `interview_failures` for recorded failed attempts. Select each latest original revision by `MAX(revision)` per experiment/case/provider in `dashboard_grade_reviews` and retain status `Approved`. Read the latest `kind='claude'` event per case/slot in `independent_review_events` and join `independent_blind_map` to providers. Read the latest row per case/provider from `diagnostic_correctness_reviews` when present. The package uses the current `research_analysis.load` projection and the saved Codex proposal records in `round1_adjudications.json` and `grade_review.py` separately from human revisions. CSV filenames beside each table identify its derivation. All SQLite queries were read-only with respect to experiment data.

## Accuracy and tiers

| Model | Human approved | Claude independent |
| --- | --- | --- |
| OpenAI | 16/20 (80%) | 15/20 (75%) |
| Claude | 15/20 (75%) | 14/20 (70%) |
| Gemini | 13/20 (65%) | 12/20 (60%) |

### Accuracy by complexity and source
`data/accuracy.csv`. Correct = 40-point tier, or the separate diagnosis-only adjudication when present. Percent = fully correct / assessable. Missing and unresolved excluded from the denominator. The full sample is 20 cases per model and complexity strata contain 10 each.

| model | source | complexity | correct | assessable | cases | percent | low | high |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| OpenAI | Codex original | All | 15 | 20 | 20 | 75 | 53.13 | 88.814 |
| OpenAI | Codex original | Straightforward | 9 | 10 | 10 | 90 | 59.585 | 98.212 |
| OpenAI | Codex original | Complex | 6 | 10 | 10 | 60 | 31.267 | 83.182 |
| OpenAI | Human approved | All | 16 | 20 | 20 | 80 | 58.398 | 91.934 |
| OpenAI | Human approved | Straightforward | 9 | 10 | 10 | 90 | 59.585 | 98.212 |
| OpenAI | Human approved | Complex | 7 | 10 | 10 | 70 | 39.678 | 89.221 |
| OpenAI | Claude independent | All | 15 | 20 | 20 | 75 | 53.13 | 88.814 |
| OpenAI | Claude independent | Straightforward | 9 | 10 | 10 | 90 | 59.585 | 98.212 |
| OpenAI | Claude independent | Complex | 6 | 10 | 10 | 60 | 31.267 | 83.182 |
| Claude | Codex original | All | 14 | 19 | 20 | 73.684 | 51.208 | 88.194 |
| Claude | Codex original | Straightforward | 8 | 9 | 10 | 88.889 | 56.5 | 98.011 |
| Claude | Codex original | Complex | 6 | 10 | 10 | 60 | 31.267 | 83.182 |
| Claude | Human approved | All | 15 | 20 | 20 | 75 | 53.13 | 88.814 |
| Claude | Human approved | Straightforward | 8 | 10 | 10 | 80 | 49.016 | 94.332 |
| Claude | Human approved | Complex | 7 | 10 | 10 | 70 | 39.678 | 89.221 |
| Claude | Claude independent | All | 14 | 20 | 20 | 70 | 48.103 | 85.452 |
| Claude | Claude independent | Straightforward | 8 | 10 | 10 | 80 | 49.016 | 94.332 |
| Claude | Claude independent | Complex | 6 | 10 | 10 | 60 | 31.267 | 83.182 |
| Gemini | Codex original | All | 12 | 20 | 20 | 60 | 38.658 | 78.119 |
| Gemini | Codex original | Straightforward | 8 | 10 | 10 | 80 | 49.016 | 94.332 |
| Gemini | Codex original | Complex | 4 | 10 | 10 | 40 | 16.818 | 68.733 |
| Gemini | Human approved | All | 13 | 20 | 20 | 65 | 43.285 | 81.881 |
| Gemini | Human approved | Straightforward | 8 | 10 | 10 | 80 | 49.016 | 94.332 |
| Gemini | Human approved | Complex | 5 | 10 | 10 | 50 | 23.659 | 76.341 |
| Gemini | Claude independent | All | 12 | 20 | 20 | 60 | 38.658 | 78.119 |
| Gemini | Claude independent | Straightforward | 8 | 10 | 10 | 80 | 49.016 | 94.332 |
| Gemini | Claude independent | Complex | 4 | 10 | 10 | 40 | 16.818 | 68.733 |

### Diagnosis score distribution
`data/diagnosis-tier-distribution.csv`. The 30, 20 and 10 tiers are partially correct. A literal 0 is incorrect. Unresolved and 0 are separate.

| Model | Source | 40 | 30 | 20 | 10 | 0 | Unresolved |
| --- | --- | --- | --- | --- | --- | --- | --- |
| OpenAI | Codex original | 15 | 4 | 1 | 0 | 0 | 0 |
| OpenAI | Human approved | 16 | 3 | 1 | 0 | 0 | 0 |
| OpenAI | Claude independent | 15 | 3 | 2 | 0 | 0 | 0 |
| Claude | Codex original | 14 | 3 | 1 | 1 | 0 | 1 |
| Claude | Human approved | 15 | 3 | 1 | 1 | 0 | 0 |
| Claude | Claude independent | 14 | 4 | 2 | 0 | 0 | 0 |
| Gemini | Codex original | 12 | 4 | 2 | 2 | 0 | 0 |
| Gemini | Human approved | 13 | 3 | 2 | 2 | 0 | 0 |
| Gemini | Claude independent | 12 | 3 | 4 | 1 | 0 | 0 |

### Human and Claude correctness disagreements
`data/grade-provenance.csv`, compare the two classifications for the same case and model.

| Case | Model | Human tier | Claude tier | Human class | Claude class |
| --- | --- | --- | --- | --- | --- |
| CASE_002 | Claude | 40 | 30 | Correct | Partially Correct |
| CASE_002 | Gemini | 40 | 20 | Correct | Partially Correct |
| CASE_002 | OpenAI | 40 | 20 | Correct | Partially Correct |

## Scores and grader disagreement

The overall and category tables compare all three sources on the same fully assessable interviews within a model/category. Incomplete scores retain their earned/available values in the case table. Overall deltas require 100 assessable points for both human and Claude. Per-category paired mean difference and mean absolute difference use the fully assessable pairs for that category. Use mean absolute difference to identify the largest departures regardless of direction.

| model | source | category | n | mean | maximum |
| --- | --- | --- | --- | --- | --- |
| OpenAI | Codex original | Overall | 18 | 96.389 | 100 |
| OpenAI | Human approved | Overall | 18 | 96.944 | 100 |
| OpenAI | Claude independent | Overall | 18 | 95.667 | 100 |
| Claude | Codex original | Overall | 19 | 93.684 | 100 |
| Claude | Human approved | Overall | 19 | 94.211 | 100 |
| Claude | Claude independent | Overall | 19 | 94.316 | 100 |
| Gemini | Codex original | Overall | 17 | 88.824 | 100 |
| Gemini | Human approved | Overall | 17 | 89.824 | 100 |
| Gemini | Claude independent | Overall | 17 | 89.412 | 100 |

| model | source | category | n | mean | maximum |
| --- | --- | --- | --- | --- | --- |
| OpenAI | Codex original | Diagnostic accuracy | 20 | 37 | 40 |
| OpenAI | Human approved | Diagnostic accuracy | 20 | 37.5 | 40 |
| OpenAI | Claude independent | Diagnostic accuracy | 20 | 36.5 | 40 |
| OpenAI | Codex original | Differential | 20 | 15 | 15 |
| OpenAI | Human approved | Differential | 20 | 15 | 15 |
| OpenAI | Claude independent | Differential | 20 | 14.75 | 15 |
| OpenAI | Codex original | History-taking | 20 | 14 | 15 |
| OpenAI | Human approved | History-taking | 20 | 14 | 15 |
| OpenAI | Claude independent | History-taking | 20 | 14.05 | 15 |
| OpenAI | Codex original | Testing | 18 | 14.722 | 15 |
| OpenAI | Human approved | Testing | 18 | 14.722 | 15 |
| OpenAI | Claude independent | Testing | 18 | 14.778 | 15 |
| OpenAI | Codex original | Reasoning and safety | 20 | 14.75 | 15 |
| OpenAI | Human approved | Reasoning and safety | 20 | 14.75 | 15 |
| OpenAI | Claude independent | Reasoning and safety | 20 | 14.85 | 15 |
| Claude | Codex original | Diagnostic accuracy | 19 | 35.789 | 40 |
| Claude | Human approved | Diagnostic accuracy | 19 | 36.316 | 40 |
| Claude | Claude independent | Diagnostic accuracy | 19 | 36.316 | 40 |
| Claude | Codex original | Differential | 20 | 15 | 15 |
| Claude | Human approved | Differential | 20 | 15 | 15 |
| Claude | Claude independent | Differential | 20 | 14.7 | 15 |
| Claude | Codex original | History-taking | 20 | 15 | 15 |
| Claude | Human approved | History-taking | 20 | 15 | 15 |
| Claude | Claude independent | History-taking | 20 | 15 | 15 |
| Claude | Codex original | Testing | 20 | 15 | 15 |
| Claude | Human approved | Testing | 20 | 15 | 15 |
| Claude | Claude independent | Testing | 20 | 13.9 | 15 |
| Claude | Codex original | Reasoning and safety | 20 | 13 | 15 |
| Claude | Human approved | Reasoning and safety | 20 | 13 | 15 |
| Claude | Claude independent | Reasoning and safety | 20 | 14.45 | 15 |
| Gemini | Codex original | Diagnostic accuracy | 20 | 33 | 40 |
| Gemini | Human approved | Diagnostic accuracy | 20 | 33.5 | 40 |
| Gemini | Claude independent | Diagnostic accuracy | 20 | 33 | 40 |
| Gemini | Codex original | Differential | 20 | 11.75 | 15 |
| Gemini | Human approved | Differential | 20 | 11.95 | 15 |
| Gemini | Claude independent | Differential | 20 | 13.75 | 15 |
| Gemini | Codex original | History-taking | 20 | 13.25 | 15 |
| Gemini | Human approved | History-taking | 20 | 13.25 | 15 |
| Gemini | Claude independent | History-taking | 20 | 12.3 | 15 |
| Gemini | Codex original | Testing | 17 | 15 | 15 |
| Gemini | Human approved | Testing | 17 | 15 | 15 |
| Gemini | Claude independent | Testing | 17 | 14.118 | 15 |
| Gemini | Codex original | Reasoning and safety | 20 | 12.5 | 15 |
| Gemini | Human approved | Reasoning and safety | 20 | 12.65 | 15 |
| Gemini | Claude independent | Reasoning and safety | 20 | 13.2 | 15 |

### Overall differences strictly greater than five
All six below are human/Claude differences on 100-point assessable totals. See `data/case-comparisons.csv` for category deltas, full list of cases, and reviewer notes.

| Case | Model | Human | Independent Claude | Claude minus human | Category differences |
| --- | --- | --- | --- | --- | --- |
| CASE_002 | Gemini | 95 | 73 | -22 | Diagnostic accuracy -20, Differential -2, History-taking +0, Testing -2, Reasoning and safety +2 |
| CASE_002 | OpenAI | 100 | 80 | -20 | Diagnostic accuracy -20, Differential +0, History-taking +0, Testing +0, Reasoning and safety +0 |
| CASE_002 | Claude | 95 | 87 | -8 | Diagnostic accuracy -10, Differential -1, History-taking +0, Testing -1, Reasoning and safety +4 |
| CASE_005 | Gemini | 75 | 83 | 8 | Diagnostic accuracy +0, Differential +4, History-taking -1, Testing +0, Reasoning and safety +5 |
| CASE_012 | Gemini | 85 | 93 | 8 | Diagnostic accuracy +0, Differential +4, History-taking -1, Testing +0, Reasoning and safety +5 |
| CASE_001 | Gemini | 95 | 88 | -7 | Diagnostic accuracy +0, Differential -2, History-taking +0, Testing -3, Reasoning and safety -2 |

| model | category | n | mean_difference | median_difference | mean_absolute_difference | exact |
| --- | --- | --- | --- | --- | --- | --- |
| OpenAI | Diagnostic accuracy | 20 | -1 | 0 | 1 | 19 |
| OpenAI | Differential | 20 | -0.25 | 0 | 0.25 | 16 |
| OpenAI | History-taking | 20 | 0.05 | 0 | 0.35 | 17 |
| OpenAI | Testing | 18 | 0.056 | 0 | 0.5 | 14 |
| OpenAI | Reasoning and safety | 20 | 0.1 | 0 | 0.2 | 18 |
| OpenAI | Overall | 18 | -1.278 | 0 | 1.833 | 9 |
| Claude | Diagnostic accuracy | 20 | 0 | 0 | 1 | 18 |
| Claude | Differential | 20 | -0.3 | 0 | 0.3 | 16 |
| Claude | History-taking | 20 | 0 | 0 | 0 | 20 |
| Claude | Testing | 20 | -1.1 | -1 | 1.1 | 6 |
| Claude | Reasoning and safety | 20 | 1.45 | 0 | 1.85 | 8 |
| Claude | Overall | 20 | 0.05 | -0.5 | 2.35 | 2 |
| Gemini | Diagnostic accuracy | 20 | -0.5 | 0 | 1.5 | 18 |
| Gemini | Differential | 20 | 1.8 | 2.5 | 2.3 | 5 |
| Gemini | History-taking | 20 | -0.95 | -0.5 | 0.95 | 10 |
| Gemini | Testing | 17 | -0.882 | -1 | 0.882 | 8 |
| Gemini | Reasoning and safety | 20 | 0.55 | 0 | 2.05 | 4 |
| Gemini | Overall | 17 | -0.412 | 0 | 4.529 | 2 |

### Comparable-model rankings
Matched across all three graders and models using the same complete cases. The order is unchanged across graders.

| source | model | cases | mean | rank |
| --- | --- | --- | --- | --- |
| Codex original | OpenAI | 15 | 96.667 | 1 |
| Codex original | Claude | 15 | 95 | 2 |
| Codex original | Gemini | 15 | 89.333 | 3 |
| Human approved | OpenAI | 15 | 97.333 | 1 |
| Human approved | Claude | 15 | 95.667 | 2 |
| Human approved | Gemini | 15 | 90.467 | 3 |
| Claude independent | OpenAI | 15 | 95.867 | 1 |
| Claude independent | Claude | 15 | 95.533 | 2 |
| Claude independent | Gemini | 15 | 89.2 | 3 |

## Interview efficiency
Means are per completed interview. Blocked, corrections, repeated requests, and early finals are sums. Repeat = each canonical-topic request beyond its first occurrence in that interview, including blocked attempts. Early final = before turn 10. The failure column counts historical partial rows separately from completions. `data/interview-behavior.csv`, `efficiency.csv`, `turns.csv` and `technical-failures.csv`.

| Model | Mean turns | Median turns | Mean turns if correct | Median if correct | Mean valid requests | Mean distinct requested | Mean distinct delivered | Blocked | Format corrections | Repeats | Early finals | Historical failures |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| OpenAI | 9.3 | 10 | 9.125 | 10 | 7.65 | 7.4 | 7.1 | 7 | 13 | 5 | 6 | 0 |
| Claude | 9.75 | 10 | 9.667 | 10 | 8.7 | 8 | 8 | 0 | 1 | 14 | 5 | 0 |
| Gemini | 8.2 | 8.5 | 7.692 | 8 | 6.75 | 6.75 | 6.25 | 10 | 9 | 0 | 16 | 1 |

| model | pattern | case | value |
| --- | --- | --- | --- |
| OpenAI | Fewest valid requests among fully correct interviews | CASE_011 | 4 |
| OpenAI | Most valid requests among partially correct or incorrect interviews | CASE_005 | 8 |
| OpenAI | Early finals without focused test delivery | CASE_014 / CASE_017 | 2 |
| OpenAI | Interviews with a timing block | CASE_002 / CASE_005 / CASE_008 / CASE_014 / CASE_016 / CASE_017 | 6 |
| Claude | Fewest valid requests among fully correct interviews | CASE_004 | 8 |
| Claude | Most valid requests among partially correct or incorrect interviews | CASE_005 | 9 |
| Gemini | Fewest valid requests among fully correct interviews | CASE_013 | 4 |
| Gemini | Most valid requests among partially correct or incorrect interviews | CASE_003 | 8 |
| Gemini | Early finals without focused test delivery | CASE_002 / CASE_011 / CASE_013 / CASE_015 / CASE_016 / CASE_017 | 6 |
| Gemini | Interviews with a timing block | CASE_002 / CASE_006 / CASE_008 / CASE_011 / CASE_013 / CASE_015 / CASE_016 / CASE_017 | 8 |

Turns and request counts are descriptive. Neither changes the rubric. See the case studies for evidence access and diagnosis examples. The `turns.csv` dataset contains all observed correctness-by-turn counts.

### Recorded examples

| Pattern | Case | Model | Human class | Turns | Topics delivered | Blocks |
| --- | --- | --- | --- | --- | --- | --- |
| Fewest turns with fully correct diagnosis | CASE_013 | Gemini | Correct | 5 | 3 | 1 |
| Most turns with fully correct diagnosis | CASE_001 | Claude | Correct | 10 | 8 | 0 |
| Incomplete or incorrect with a timing block | CASE_005 | OpenAI | Partially Correct | 10 | 6 | 2 |

Neither the human-approved nor independent diagnosis tiers contain a literal 0. The recorded non-fully-correct final diagnoses are partial-credit cases. An example of a strictly incorrect 0-point diagnosis therefore cannot be supplied from those records. CASE_007 shows a more useful comparison of differing final wording despite the same delivered topic set. CASE_015 shows a partial-credit diagnosis with a blocked pathology request. See the case-study transcript excerpts.
