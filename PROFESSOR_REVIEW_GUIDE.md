# Professor's Guide: Reviewing the Diagnostic AI Lab

This CSC 668 project compares OpenAI, Claude, and Gemini on the same 20 simulated medical cases. For each of the 60 interviews, the model selected interview topics and submitted a final diagnosis. The project reports diagnostic correctness separately from overall interview quality and compares approved original grades with a blind independent review.

## Five- to ten-minute walkthrough

1. **Start with the findings.** Read the [research summary](final-presentation-evidence/research-summary.md). Human-approved fully correct counts are 16/20 for OpenAI, 15/20 for Claude, and 13/20 for Gemini. Independent counts are 15/20, 14/20, and 12/20.
2. **Inspect the saved interviews.** Open [interviews.json](submission/interviews.json) and search by case ID or model. It includes all 60 message sequences and the parsed final diagnoses. The [20 case files](submission/cases/) show the adapted simulator inputs.
3. **Review scoring.** Read the [rubric and adjudication notes](final-presentation-evidence/grading-and-adjudication.md). The [grade CSV](final-presentation-evidence/data/grade-provenance.csv) separates Codex proposals, human approvals, and independent Claude grades.
4. **View charts and uncertainty.** Start with [fully correct diagnoses](final-presentation-evidence/charts/fully-correct-counts.svg), then see the [statistics](final-presentation-evidence/statistics.md) and [chart directory](final-presentation-evidence/charts/). The paired intervals include zero.
5. **Open CASE_002.** The [case study](final-presentation-evidence/case-studies.md#case_002--complex) explains the test timing, the missing evidence for the reference’s qualifiers, and the recorded grading decision. The [timeline](final-presentation-evidence/charts/case-002-evidence-timeline.svg) shows what arrived before diagnosis.
6. **Try the dashboard if desired.** The [README dashboard instructions](README.md#dashboard) describe an offline smoke test with fictional cases. Reviewing the original run in the dashboard requires the separately held database and frozen runtime files. The static evidence in this guide requires neither.

The essential submission files are the README, [source package](diagnostic_ai_lab/), [saved cases and transcripts](submission/), and [final evidence package](final-presentation-evidence/). All static research evidence can be reviewed without API keys or charges.
