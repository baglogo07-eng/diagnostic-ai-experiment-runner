# Diagnostic AI Lab pilot readiness

## Prepared

The cohort contains 20 opaque case IDs with the audited 10 complex / 10
straightforward split. Its local runtime folder is
`~/Desktop/Ai Research Class Project/pilot-runtime-v1`. The runner reads only
`simulator/patient-facts.json`. Use the `grading` directory only with the offline
scorer. It contains rubric anchors and a private reconciliation record. The
reconciliation retains the two original package rows and their canonical
Downloads JSON records side by side. The original source files were preserved.

The deterministic simulator uses curated, case-specific history, exam, and test
facts. Initial and focused findings unlock on question turns 3 and 5. Each case
has five history anchors. No data was invented to fill unavailable fields.
Treat this as a source-derived curation draft pending independent clinical
review. Objective clues can support the correct inference. Raw case prose,
article titles, source mappings, and answer-key labels are outside the simulator.

## Run IDs and local storage

`--research` selects protocol 3. This prompts each provider for one final
diagnosis, rationale, differential, testing, and safety statement. Legacy
interviews and the existing `evaluate` scorer remain usable.

Use a unique study ID for each new run set. `--repeat N` with N greater than one
creates separate `-r001`, `-r002`, and subsequent round IDs and rotates provider
order. Each case/provider pair starts with fresh context. Reuse the same study
ID and repetition count only to resume the same rounds. Manifests capture the
ordered settings that affect resumption, including model configuration, expected
reported revisions, and transport timeout and attempts for live research.
Reusable model aliases may change without changing the reported string.
For research claims, use immutable provider revisions where available and
record limitations when only an alias is available.

SQLite stores manifests in `experiments`, completed results in `interviews`,
partial transcripts and errors from handled provider failures in
`interview_failures`, and versioned grade snapshots in `grades`. A failure does
not prevent an explicit retry under the same round ID. A killed process,
preflight error, or machine failure may leave only the event journal. These are
not scored as completed interviews. Saved grades display in the local
monitor under **Saved interviews**. Select the matching database with
`python3 -m diagnostic_ai_lab.monitor --open --db PATH`.

## Offline grading

After an interview, invoke `grade-research` with its round ID. Diagnosis
(40 points) uses explicitly tiered aliases at 40/30/20/0. History (15 points)
credits five distinct documented topics requested and answered. Differential,
testing, and reasoning/safety are each worth 15 points and each comprise three
binary five-point items. A local reviewer applies the case-specific anchors
and cites the transcript for each item. No grader API is involved.

```sh
python3 -m diagnostic_ai_lab.cli grade-research \
  --db "$pilot_db" --experiment-id "$pilot_id" \
  --anchors "$pilot_root/grading/anchors.json"
```

This saves automatic category scores as `pending_review`, or `unassessable`
when the structured final is missing. It leaves the total empty in both
states. To finalize, rerun with `--reviews PATH`. Use a JSON object keyed by
`CASE_ID/provider`. Each value includes `reviewer`, `transcript_sha256`,
`anchor_sha256`, and `items`. Copy the hashes from the pending-grade output.
Each item contains a boolean `met` and nonempty `transcript_entries`; indices
are zero-based, and at least one must be an assistant entry. The nine item
keys are `alternative`, `priority`, `discriminator`, `selection`, `timing`,
`interpretation`, `integration`, `uncertainty`, and `safety`.
Exact reruns are idempotent and distinct reviews preserve separate snapshots.
For reviewer blinding, have the study operator mask provider and repetition
identifiers in review copies and map verdicts back afterward. Independent
reviewer calibration on real study transcripts remains pending.

## Supabase boundary

Research-protocol runs remain blocked by the legacy `sync-supabase` command.
The dedicated [research sync workflow](research-grading-and-sync.md) is gated
on live access checks and preview approval. Private source and key files are
excluded. Legacy sync remains explicit. Its request contains `user_id`, `record_type`,
`record_id`, `updated_at`, and an interview payload containing experiment ID,
case ID, complexity, model/settings, start/end times, status, turn count,
prediction, and the full transcript. Transcript entries can include prompt
text, patient/model messages, match records, reported model, request ID and
usage. The legacy path therefore transfers any sensitive text already present
in the saved transcript. It does not read the grading table, source records,
or answer-key files. The existing mocked tests exercise conflict-ignore
semantics and preserve existing dashboard rows. No live Supabase call was made.

## One-case pilot command, for use only after approval

Run from the repository root in zsh. This selects one opaque case, three
providers, a maximum of ten exchanges each, no automatic retries, and 768
output tokens per generation request. It records the last smoke test's model
IDs as requested and expected values. These are reported IDs, not verified
immutable revisions. Update them together if using provider-pinned revisions.
Set the Python trust store if needed for the local interpreter.

```sh
pilot_root="$HOME/Desktop/Ai Research Class Project/pilot-runtime-v1"
pilot_id="research-pilot-$(uuidgen | tr '[:upper:]' '[:lower:]')"
pilot_db="data/$pilot_id.sqlite3"
printf 'Pilot run ID: %s\n' "$pilot_id"
(
  set -a
  source ./.env || exit 1
  set +a
  SSL_CERT_FILE=/etc/ssl/cert.pem LAB_ATTEMPTS=1 LAB_TIMEOUT=60 \
    OPENAI_MODEL=gpt-6.2-sol OPENAI_MAX_TOKENS=768 OPENAI_TEMPERATURE= \
    ANTHROPIC_MODEL=claude-sonnet-4-6 ANTHROPIC_MAX_TOKENS=768 ANTHROPIC_TEMPERATURE= \
    GEMINI_MODEL=gemini-3.8-flash GEMINI_MAX_TOKENS=768 GEMINI_TEMPERATURE= \
    python3 -m diagnostic_ai_lab.cli run --research --live \
      --cases "$pilot_root/simulator/patient-facts.json" --case CASE_010 \
      --db "$pilot_db" --experiment-id "$pilot_id" --repeat 1 --max-turns 10 \
      --expect-model openai=gpt-6.2-sol \
      --expect-model anthropic=claude-sonnet-4-6 \
      --expect-model gemini=gemini-3.8-flash
)
```

**Pilot cost planning estimate:** approximately **$0.31 USD** for 30
generation requests, assuming up to 1,500 input tokens per request and all
768 output tokens per request are billed. This is a planning scenario and
not an enforced monetary ceiling. Actual inputs depend on accumulated
conversation history and output billing can include thinking tokens.
Standard rates used per million input/output tokens were OpenAI $2/$10,
Claude $3/$15, and Gemini $0.75/$3.75 through December 31, 2026.

- [OpenAI API pricing](https://developers.openai.com/api/docs/pricing)
- [Claude Sonnet 4.6 pricing](https://platform.claude.com/docs/en/models/sonnet-4-6/overview)
- [Gemini Developer API pricing](https://ai.google.dev/gemini-api/docs/pricing)

## Remaining before launch

1. Obtain explicit paid-pilot approval. Double-check CASE_010's staged facts,
   clinical anchors, and eligibility for provider disclosure with the researcher.
2. Confirm exact model revision options and data-retention settings, and
   approve the spend. The mock suite does not validate live behavior.
3. Before expanding beyond one case, independently review all curated facts
   and provisional anchors. Resolve cutoff and specificity decisions for
   CASE_002, CASE_007, and the other borderline cases from the original audit.
4. Calibrate two independent reviewers before using clinical point totals in
   analysis. Mechanical scoring tests do not establish clinical agreement.
   Keep the grading bundle access-restricted independently of the interview
   workflow. Local folders under the same Mac account do not provide
   operating-system isolation between processes with that account's privileges.

## Verification completed

- All 23 automated tests passed. Calibration fixtures covered diagnosis tiers,
  unassessable finals, a reviewed point total, stale-review rejection,
  retry/resume behavior, and model-version mismatch.
- Two mock rounds saved 120 completed interviews and 120 versioned pending
  grades. Rerunning the same rounds skipped all 120 existing interviews.
- Captured 420 outbound request bodies through mock transports across 20
  cases and all three adapters. The checks found no PMC IDs, full exact
  answer labels, private provenance fields, or API credentials in the bodies.
  They do not rule out indirect clues or memorization from published cases.
- Headless Chrome displayed all 60 interviews in one round and the grading
  status alongside an expanded transcript. A synthetic reviewed score was
  verified through the monitor's saved-results data path.
- SHA-256 of simulator file:
  `0c9f3c65a4526ff837527b7e2bca75168ac60d3d4857b826f76fd20acfbb8f46`
- SHA-256 of offline anchors:
  `45078e2965e92eb0bc1728bb464676ad3b453b85409c0ab1d5252531de61558c`
