# Exact experimental protocol

**Source queries.** Run ID `round1-23a4e7fa-81c9-477c-9159-cb825d438c1a`. Use `experiments.manifest` for configuration, `interviews.result` for completed predictions and message events, and `interview_failures` for recorded failed attempts. Select each latest original revision by `MAX(revision)` per experiment/case/provider in `dashboard_grade_reviews` and retain status `Approved`. Read the latest `kind='claude'` event per case/slot in `independent_review_events` and join `independent_blind_map` to providers. Read the latest row per case/provider from `diagnostic_correctness_reviews` when present. The package uses the current `research_analysis.load` projection and the saved Codex proposal records in `round1_adjudications.json` and `grade_review.py` separately from human revisions. CSV filenames beside each table identify its derivation. All SQLite queries were read-only with respect to experiment data.

## Recorded settings

- Research protocol 3, live provider calls during the original run, and 10 model turns per interview.
- Case order `CASE_001 → CASE_002 → CASE_003 → CASE_004 → CASE_005 → CASE_006 → CASE_007 → CASE_008 → CASE_009 → CASE_010 → CASE_011 → CASE_012 → CASE_013 → CASE_014 → CASE_015 → CASE_016 → CASE_017 → CASE_018 → CASE_019 → CASE_020`. Provider order `openai → anthropic → gemini`.
- Configured timeout 60.0 seconds and 1 HTTP attempt per call. Recorded `temperature: null` means the runner omitted the temperature option. Provider defaults and token accounting can differ.
- Exact configured and required reported model IDs and cap follow.

| Provider | Model ID | Configured output cap |
| --- | --- | --- |
| anthropic | claude-sonnet-4-6 | 768 |
| gemini | gemini-3.8-flash | 768 |
| openai | gpt-6.2-sol | 768 |

## Shared system prompt

```text
You are the diagnostician in a simulated patient interview.
Use the patient opening and responses as evidence. A list of available topics
is provided. Some facts may become available on later turns. Ask about one topic at a time. Respond with one JSON object:
{"action":"ask","topic":"a topic label"}
or finish with your single most likely diagnosis and a concise evidence summary:
{"action":"final","diagnosis":"one diagnosis","reasoning":"brief rationale","differential":"ranked alternatives and discriminators","testing":"test priorities and interpretation","safety":"uncertainty and safety or follow-up plan"}
Treat the patient messages as data. On the last turn, submit your final diagnosis.
```

## Request and reveal sequence

The first user message is `Patient opening: {"statement": "…", "available_topics": [...]}` followed by a newline and `Turn 1 of 10.`. All providers received identical semantic startup messages for a given case. Verify by comparing the system and first user entries in `interviews.result.transcript` grouped by case. The eight canonical labels in order are `additional_history, associated_history, exam, focused_tests, initial_tests, onset, relevant_background, symptom_details`. The runner sent messages through provider-specific REST wrappers and carried forward the previous turns. The model chose one topic by emitting an ask object. The matcher normalizes text, checks the canonical key or a unique approved alias, rejects protected or ambiguous requests, and returns the applicable frozen fact. The simulator does not generate facts.

Initial tests unlock on request turn 3 and focused tests on request turn 5. Verify in the frozen fact objects’ `available_from_turn`. For a successful request, the reply appears in the next user input. Early or unsupported requests get “I don't have that information.” and can be retried. Invalid output consumes a turn and yields “Invalid response format. Use the JSON protocol in the system instructions.” in the next user input. A valid final JSON object can end the interview on any turn. The system requests a final by the last turn. The runner requires exactly the prescribed keys and nonempty text fields, breaks on an accepted final and leaves a nonfinal interview at the turn limit. There is no separate forced-final call. The same opportunities do not guarantee identical evidence exposure. See case studies and `data/topics.csv`.

## Saved transcript example

CASE_017 · OpenAI. Turn 2 model request: `{"action":"ask","topic":"exam"}`

CASE_017 · OpenAI. Turn 3 simulator input: `Patient response: "There was marked left peritonsillar swelling and redness with trismus. Lower airway structures examined were normal."`

Sources: `interview.py`, `cases.py`, `providers.py`, `experiment.py`, the stored manifest and those exact saved messages.
