# Research grading and synchronization

## Diagnosis aliases and reviewer validation

The point categories and weights in `research-rubric-v1` are unchanged.
The diagnosis matcher accepts existing tier labels plus case-specific aliases
from an independent clinical approval file. It does not use fuzzy matching.
A diagnosis entered by the model that is absent from all tiers is unresolved.
A reviewer can approve an alias or explicitly confirm a nonmatch in a human
review by setting `confirmed_nonmatch` to true. This requires the matching
transcript and effective-anchor hashes. A missing diagnosis is still scored
as zero. No final total is issued while a diagnosis is unresolved.

An approval file is private and has this structure (illustrative names and
digest only):

```json
{
  "version": "research-rubric-v1",
  "cases": {
    "CASE_010": {
      "anchor_sha256": "<SHA-256 from the original pending-grade record>",
      "reviewers": ["independent reviewer A", "independent reviewer B"],
      "aliases": {
        "exact": ["an independently approved equivalent phrase"],
        "entity": [],
        "syndrome": []
      }
    }
  }
}
```

The digest binds approvals to the original case anchor. The CLI checks that
the reviewer identifiers are distinct; the study operator must verify their
identities, independence and actual sign-off. If an alias belongs to two
different tiers, validation fails. Existing grade snapshots are preserved.
Use `grade-research --approved-aliases PATH` with the usual SQLite path,
experiment ID and anchors file. Pending outputs provide new effective-anchor
hashes for any subsequent human reviews.

## Optional AI evaluator

Set `EVALUATOR_PROVIDER`, `EVALUATOR_API_KEY`, `EVALUATOR_MODEL`, and
`EVALUATOR_EXPECTED_VERSION` in the shell. Use a credential separate from
the diagnosing providers' keys and a model distinct from the model that
conducted the interview. Run `grade-research --approved-aliases PATH
--ai-evaluator` to opt in explicitly. This may incur one paid request per
eligible completed interview per command invocation, with no automatic retries.
Use it only after the study owner has approved disclosure and reviewed the
chosen evaluator's data-retention policy.

The evaluator receives the approved diagnosis tiers and rubric anchors plus
the numbered interview messages, through a separate API call. Full source
articles, provenance, reviewer identities, and simulator files are not part of
the request. The evaluator handles the nine differential, testing, and
reasoning/safety items. Diagnosis and history mechanics remain local.
The response must contain nine verdicts, exact transcript quote citations and
per-item confidence. The code verifies citation text and model version. It
stores the evidence, confidence, actual evaluator model and rubric version in
SQLite. A confidence value is the evaluator's self-assessment, not a calibrated
probability. Scores remain provisional even when fully populated. A separate
human review creates a validated snapshot and cannot promote the automated
record in place. Clinical calibration with independent reviewers is still
required before using results as study-grade.

## Supabase export and verification

The research sync is separate from the manual dashboard's `research_records`
table and from the legacy sync command. The proposed additive
[`sql/research_results_sync.sql`](../sql/research_results_sync.sql) creates an
owner-scoped, insert-only results table and a read-only readiness function.
Review and apply it to the intended credentials/project before first use.
This work does not apply it to a live project.

Configure the project HTTPS origin, a Supabase publishable or legacy anon
key, and a current authenticated user's access token using `SUPABASE_URL`,
`SUPABASE_KEY`, and `SUPABASE_ACCESS_TOKEN`. Then run:

```sh
python3 -m diagnostic_ai_lab.cli check-research-sync
```

Every upload repeats the read-only checks. They verify the token's user with
Supabase Auth, forced RLS and exact owner-only SELECT/INSERT policies, access
grants for the authenticated and anon roles, absence of bypass and custom
triggers, and the required primary key. Owner and cross-owner table probes
run as that same user. No upload proceeds when any check fails. Keep this
endpoint and the table part of the same reviewed deployment. Do not grant
privileged keys to the dashboard.

First create and inspect the exact local preview, keeping the file private:

```sh
umask 077
python3 -m diagnostic_ai_lab.cli sync-research --db PATH --experiment-id RUN_ID > export-preview.json
```

Inspect the full transcript text in the preview for sensitive content. Field
selection excludes original reports, answer-key fields, simulator source
records, clinician names, raw evaluator quotes, and credentials. A statement
embedded in a transcript would still be exported as part of that transcript.
The preview binds approval to the payload contents, so any change to the
source data or grades requires a new preview and review.

Only after approving that exact preview, pass its `export_sha256` as
`--approved-export-sha256` to the same command. The command exports completed
interviews and distinct grade snapshots for that run, including model
metadata, usage, estimated costs where rates are known, grading fields and
transcript entry indices for cited evidence. SQLite remains authoritative.
Stable record IDs, insert-only conflict-ignore behavior, and owner-scoped
readback prevent duplicates and detect remote content conflicts. Interrupted
batches can be resumed with the same approved digest. Receipt timestamps
represent the last locally recorded verification event for that content,
not a guarantee that a cloud administrator has not subsequently removed it.

**Runner Results** continues to read SQLite and shows provisional grades,
unresolved diagnosis scores, and a Supabase verification badge after a sync
receipt is recorded. It does not retrieve cloud records or render cloud
credentials. Supabase sync is optional and never runs automatically.

[Supabase row-level security](https://supabase.com/docs/guides/database/postgres/row-level-security) ·
[PostgREST function access](https://docs.postgrest.org/en/stable/references/api/functions.html)
