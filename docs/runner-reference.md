# diagnostic-ai-experiment-runner
A Python framework for automated clinical AI research, comparing OpenAI, Claude, and Gemini through controlled simulated patient interviews.

## Diagnostic AI Lab

The planned study is a cross-product of 10 less complex and 10 more complex
cases with OpenAI, Claude and Gemini, yielding 60 independent interviews. The
repository includes two fictional cases and a mock adapter for each provider.
The matrix size follows the case file.

## Install and run offline

Use Python 3.10 or later. The package has no third-party runtime dependencies.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
diagnostic-ai-lab run --experiment-id demo --cases examples/fictional_cases.json
diagnostic-ai-lab export --experiment-id demo
diagnostic-ai-lab evaluate --experiment-id demo --key examples/fictional_key.json
python -m unittest discover -v
```

You can also run the CLI from the checkout without installation with
`python3 -m diagnostic_ai_lab.cli`. Add `--db PATH` to any subcommand to change
the default `data/lab.sqlite3` location. Use `--max-turns N` on the run command
(default 8). Mock outputs are fixed protocol fixtures. Their scores validate
the pipeline and have no clinical interpretation.

## Configure live providers

Copy `.env.example` to `.env`, supply API keys and compatible text model IDs,
and export the variables into your shell (for example, `set -a; . ./.env; set +a`).
The application reads the process environment. All three providers are required
in live mode. Each has optional `*_MAX_TOKENS` (default 1024) and
`*_TEMPERATURE` (omitted by default). Parameter support depends on the model.
Prefer dated model identifiers where available and compatible with these APIs.

Use `run --live` with a new experiment ID to send requests to the real APIs.
Live requests may incur charges. The adapters use
[OpenAI Chat Completions](https://platform.openai.com/docs/api-reference/chat/create),
[Anthropic Messages](https://docs.anthropic.com/en/api/messages) and
[Gemini generateContent](https://ai.google.dev/api/generate-content).
`LAB_TIMEOUT` controls the per-attempt socket timeout in seconds. `LAB_ATTEMPTS`
controls total attempts per request. Transient failures and rate limits use
backoff or the service's `Retry-After` value. Retry requests can incur additional
usage if a previous call reached the service before the connection failed.

## Import research cases

Provide a UTF-8 JSON array using the format in `examples/fictional_cases.json`.
Each entry requires a unique `case_id`, a `complexity` of `less` or `more`, an
`opening` statement, and a `topics` object mapping canonical labels to
patient facts. An optional `topic_aliases` object maps canonical labels to
arrays of approved phrases. No other top-level fields are accepted. Keep
intended diagnoses and scoring aliases out of the opening, topic labels,
aliases, and responses. Keep research inputs
and exports in an appropriate private location such as the ignored `data/`
directory. Live providers receive the opening, topic labels, and the preceding
interview messages for that session.

Supply accepted labels in a separate JSON object that maps case IDs to lists
of diagnoses, as in `examples/fictional_key.json`. Only the evaluation command
reads that file. Review case IDs and the intended 10/10 split before running
the study.

## Patient facts and encounter stages

A topic value can be a plain response string, available on turn 1, or an object
with `response` and an optional positive integer `available_from_turn`. The
earliest turn applies to the model's question. For example, asking for a lab
result on turn 3 can release it in the patient reply for the model's next turn.
Before the threshold, the simulator gives the same fallback as for an unknown
topic. Requesting a fact early does not unlock it. Use the threshold to model
when a documented result becomes available in the fictional encounter.

```json
{
  "topics": {
    "recent_illness": "I had a runny nose and sore throat last week.",
    "lab_results": {
      "response": "The fictional lab report lists hemoglobin as 13 g/dL.",
      "available_from_turn": 3
    }
  },
  "topic_aliases": {
    "recent_illness": ["recent infection", "viral illness", "respiratory symptoms"],
    "lab_results": ["blood work"]
  }
}
```

The simulator case-folds the complete request and treats punctuation,
underscores and whitespace as word separators, with apostrophes ignored. It
checks a canonical label or
an approved whole phrase without guessing at unlisted paraphrases. An alias
shared by multiple topics is ambiguous and returns the same fallback as an
unknown topic. An alias cannot shadow a different canonical label. Requests
for protected topics such as the reference diagnosis or answer key get the
same fallback. The interview runner loads patient facts only.

The stored assistant transcript entry records the exact request, matched
canonical topic when known, returned text, availability, match status and
whether another turn was available to send the reply. The live monitor shows
the resolution alongside the patient response. Older saved transcripts remain
readable.

## Interview, scoring and resumption

Each interview starts from the same system instructions and that case's
opening. The model returns one JSON action per turn. Unavailable topics
get a fixed response. Invalid outputs receive a format reminder
and count against the turn limit. A valid final action stores a single
diagnosis and a concise rationale. Reaching the limit without one stores a
completed interview with no diagnosis.

Evaluation runs offline. It uses exact matches against accepted labels after
case-folding and collapsing whitespace. Missing predictions count as incorrect,
and missing key entries cause an error. Reports include accuracy, mean model
turns and missing predictions by provider and complexity. Failed or interrupted
interviews are absent from the score denominator, so check that the report
covers the full expected matrix before interpreting accuracy.

SQLite stores the experiment manifest and complete transcripts for completed
interviews, including timestamps, settings, provider-reported model versions
and usage when available. Running the same configuration and ID skips completed
pairs, including turn-limit outcomes, and retries failed pairs from the start.
Changing cases, generation settings, live mode, turn limit or interview
protocol requires a new ID. Use a new experiment ID for runs with the staged
fact protocol if you previously used the original simulator. The local database serializes writers while each interview runs to prevent
duplicate completion when processes overlap. A second writer can time out
after 30 seconds and resume later. Interrupted in-flight requests may still
have reached a provider. The storage protocol allows a future Supabase
implementation with equivalent uniqueness and transaction guarantees.

Patient replies and mock runs are deterministic apart from metadata such as
timestamps. Live model output may change despite identical settings due to
provider nondeterminism or model updates. Live connectivity and model
compatibility require verification with configured accounts.

## Optional Supabase sync

SQLite remains the source for resumption, evaluation and export. The explicit
sync command saves each completed interview to the existing
`public.research_records` table via the Supabase Data API. Each row has
`record_type` set to `diagnostic_ai_lab.interview.v1` and a namespaced
`record_id` derived from the experiment ID, case ID and provider. Its `payload`
contains the complete interview, including the prediction and transcript.
The row's `updated_at` is the saved interview completion time.

After the destination and permissions are confirmed, set `SUPABASE_URL` to the
project's HTTPS origin, `SUPABASE_KEY` to its publishable or legacy anon key,
and `SUPABASE_ACCESS_TOKEN` to a current Supabase Auth access token for the
user who will own the records. The command uses the token's UUID subject as
`user_id`. Supabase verifies the token and enforces the user's permissions.
Use a fresh access token when it expires. Keep credentials in the process
environment or an ignored `.env`.

```sh
diagnostic-ai-lab sync-supabase --experiment-id demo
```

Before the first live sync, confirm that the existing table has a unique
constraint or usable unique index on `(user_id, record_type, record_id)`.
The Data API must expose the table. The authenticated role needs INSERT and
SELECT access under the existing grants and RLS policies for these owned
records, including returning `record_id` for inserted rows. The command
issues only insert requests with conflict-ignore semantics and needs no
UPDATE or DELETE access. If the existing unique key or permissions are
incompatible, the command fails. No schema or policy changes are applied.

Sync skips existing keys even if their payload differs. Use distinct experiment
IDs for independent runs. If a batch fails, rerun the command to finish without
overwriting rows. The command sends no answer-key files or provider requests.

[Supabase API keys](https://supabase.com/docs/guides/api/api-keys) ·
[PostgREST upsert behavior](https://docs.postgrest.org/en/stable/references/api/tables_views.html#upsert)

## Supabase readiness check

Paste `sql/check_research_records.sql` into the Supabase SQL Editor to get one
read-only catalog report. Check `sync_conflict_target_usable` and the
`authenticated` grant entry for schema usage, insert access to the written
columns, and select access to the conflict and returned columns. The policy
list shows the roles, commands, and row predicates. Review whether the
existing policies permit the intended user's UUID and
`diagnostic_ai_lab.interview.v1` records. The report does not check Data API
exposure settings or exercise permissions with a user token.

## Run in PyCharm

Open this directory as the project and choose a Python 3.10+ project
interpreter. Run **Run fictional experiment**, then **Evaluate fictional
experiment** from the run configuration menu. Both use the same local
`data/pycharm-fictional.sqlite3` file. The run uses mock providers and resumes
the same experiment on subsequent launches. Evaluation prints scores in the
Run console.

## Check the live Supabase connection without writing

With `SUPABASE_URL`, `SUPABASE_KEY`, and a current
`SUPABASE_ACCESS_TOKEN` exported in the local environment, run:

```sh
python3 -m diagnostic_ai_lab.cli check-supabase
```

This uses two GET requests. It verifies the signed-in user with Supabase Auth,
then requests at most one row owned by that user, selecting only the identity
columns. The output contains booleans only. A successful read with
`owned_row_visible: false` means no matching row was visible. The user may have
no rows, or RLS may filter them. The command does not test INSERT permissions.

For a 401, check that the key and token belong to the configured project and
refresh the user token if expired. For a 403 on the table read, review the
authenticated role's schema USAGE and SELECT privileges on the three identity
columns, and confirm that any existing applicable policy permits the intended
user to read their own records. For a 404 on the table read, verify the project
URL and Data API exposure for `public.research_records`. Use the intended
user's token and preserve the existing ownership and record-type predicates.

## Watch interviews live in PyCharm

1. Run **Launch interview monitor**. It opens the monitor at
   `http://127.0.0.1:8765/`. If the browser does not open, use the URL printed
   in the PyCharm console.
2. In a separate run configuration, start **Run fictional experiment**. It
   uses mock providers and pauses briefly before each reply so you can watch
   the conversation unfold. The monitor follows the newest run by default.
   If this experiment ID has already completed, the runner shows skips. To
   replay the interviews, give the run a fresh experiment ID. Set the same
   ID in **Evaluate fictional experiment** if you also want to score that run.
3. Open **Saved interviews**, choose an experiment, and expand an interview
   to read its transcript and any final diagnosis and rationale.

The CLI writes live events to a local journal next to the SQLite file. The
browser refreshes the event feed about once per second and reads completed
transcripts directly from SQLite. Failed interviews remain visible in their
run journal even when there is no completed transcript. The monitor binds to
loopback and serves one database at a time. To watch a different experiment
database or review a previously saved one, launch it with the matching path:

```sh
python3 -m diagnostic_ai_lab.monitor --open --db data/lab.sqlite3
```

Keep the journal directory with the same privacy protections as the SQLite
file because both may contain case text and model responses. The monitor
uses neither API credentials nor evaluation answer keys.

## Research pilot

The [research pilot readiness report](research-pilot.md) describes the
local 20-case runtime bundle, independent repetitions, offline clinical
grading, monitor integration, export boundaries, and the one-case pilot
command. The standard `run` and `evaluate` workflow is still available for
fictional cases and legacy results.

## Original-design local research dashboard

Launch it from the project root:

```sh
python3 -m diagnostic_ai_lab.monitor --dashboard --port 8766 \
  --db data/live-smoke-2026-12-06.sqlite3
```

Open `http://127.0.0.1:8766/`. **Runner Results** reads completed interviews
from the selected SQLite file and refreshes every three seconds. Follow
**Open live interview monitor** to see in-progress turns. The model comparison
and expandable transcripts display recorded diagnoses, usage, and grading
status. Cost estimates apply the December 2026 standard pilot rate snapshot
for the three tested model IDs. Missing usage and rates are shown as unavailable
or partial. The costs are estimates based on returned usage, not invoices.

The local version uses the visual design and manual views of the original
Downloads dashboard. The original file stays in place. Manual entries at the
local URL use a different browser storage origin from the older dashboard. To
bring those entries across, use the original dashboard's JSON export and the
local dashboard's **Import JSON**. Do not use that import for runner transcripts.

The server binds only to IPv4 loopback, opens SQLite read-only, rejects
cross-site browser requests, and does not load third-party scripts. The local
version removes cloud actions and never sends SQLite results to Supabase. It
provides no login because it is intended solely for the local machine. Keep
it on loopback and do not expose it through a tunnel or proxy.

### Approved aliases, provisional grading and research sync

See [Research grading and synchronization](research-grading-and-sync.md)
for the independent alias approval format, optional evaluator API,
deployment checks, private preview workflow and dashboard sync receipts.
