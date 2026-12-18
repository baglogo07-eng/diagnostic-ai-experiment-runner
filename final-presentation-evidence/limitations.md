# Threats to validity and unresolved information

## Observed design and measurement limitations

- This was a selected cohort of 20 published case reports and one completed interview per model per case. The split was 10 straightforward and 10 complex, with no documented independent clinical validation of difficulty. The study does not estimate population-level clinical performance.
- The eight-option menu scaffolds interviews and bundles findings. For example, CASE_002 focused tests supply cardiac imaging and thyroid studies in one response. Initial and focused evidence is gated by request turn. Information paths differ even under identical starting prompts.
- Formatting repairs consumed turns. Early/blocked requests provided the same generic response as unknown requests. Absence of a delivered fact does not establish what the model inferred, memorized or would have answered under equal evidence.
- Provider-specific request payloads and output-token semantics differ. Temperature was omitted. One historical Gemini network failure or timeout is recorded and the completed run was resumed. The reported model names can be mutable aliases.
- Codex and Claude grades are AI-assisted. Blinding removes explicit metadata but style may permit inference. Human approvals are recorded, with no documented independent clinical specialist review. Approval does not resolve the evidentiary weakness of an anchor.
- The stored analysis flags reference specificity in CASE_001, CASE_002, CASE_005, CASE_007, CASE_008, CASE_016. In CASE_002 the frozen data do not establish iodine attribution or fulminant severity. In CASE_007 there is no source-discriminating evidence of the exact hernia. See case studies.

## Possible risks without direct evidence

Published reports may have appeared in model training. Actual inclusion, recall or memorization was not measured. Provider alias drift and grader self-preference are possible but unverified. The observed numbers do not establish that one provider is clinically safer, faster or more reliable.

## Missing or unresolved

- No original formal hypothesis, search or exclusion log, formal complexity rubric, sample-size justification, independent specialist decision or fixed-evidence comparison was found.
- One Codex proposal has an unresolved diagnostic tier. Some graders have partially assessable totals. See the per-grade availability values in `data/grade-provenance.csv`.
- The independent grades have no separate human approvals. There are no diagnosis-only approval records at this snapshot.
- CASE_002’s etiology and severity qualifiers and CASE_007’s exact obstruction cause remain unestablished in the frozen evidence.

**Source queries.** Run ID `round1-23a4e7fa-81c9-477c-9159-cb825d438c1a`. Use `experiments.manifest` for configuration, `interviews.result` for completed predictions and message events, and `interview_failures` for recorded failed attempts. Select each latest original revision by `MAX(revision)` per experiment/case/provider in `dashboard_grade_reviews` and retain status `Approved`. Read the latest `kind='claude'` event per case/slot in `independent_review_events` and join `independent_blind_map` to providers. Read the latest row per case/provider from `diagnostic_correctness_reviews` when present. The package uses the current `research_analysis.load` projection and the saved Codex proposal records in `round1_adjudications.json` and `grade_review.py` separately from human revisions. CSV filenames beside each table identify its derivation. All SQLite queries were read-only with respect to experiment data.
