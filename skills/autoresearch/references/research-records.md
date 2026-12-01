# Minimal research records

Use the project's existing formats. These fields are a starting point, not a
requirement for a new database or a file per field. For a small investigation,
one document plus a results table is enough. Keep large artifacts separately
and link to them with stable identifiers.

## Campaign state

| Field | Content |
| --- | --- |
| Question and practical value | What uncertainty matters and who benefits from resolving it |
| Current contract | Latest scope, permitted actions, resources, limits and deliverable |
| Phase and success condition | What evidence will finish the current question |
| Current method/protocol | Stable version identifiers and important assumptions |
| Established findings | Concise claims linked to evidence |
| Running and next ready work | Job identifiers, dependency and intended result |
| Blockers and unknowns | Scientific impact, next action and whether user input is necessary |
| Recent decisions | What changed, why, and which older result remains usable |

## Experiment record

Keep a scientific experiment identifier separate from execution attempt IDs.
A repaired process retry is not automatically a new scientific experiment.
A changed dataset, target, model or protocol usually is.

| Field | Content |
| --- | --- |
| Experiment / parent | Stable identity and the earlier idea or run it builds upon |
| Hypothesis | Mechanism, expected observation and what would refute it |
| Novelty status | Closest known work and the actual proposed difference |
| Protocol | Data identity, splits, method, inputs, selection and scoring rules |
| Evidence level | Technical check, development, confirmation or application |
| Planned budget and decision | Enough work to answer the question; continue/stop criteria |
| Attempt and artifacts | Revision, configuration, execution identity, outputs and checkpoints |
| Result | Scores and uncertainty, coverage, runtime and failures as relevant |
| Conclusion | Supported inference, limitation and next action |
| Reopen condition | What new evidence would justify revisiting a closed direction |

## Comparison record

Identify the question, unit of analysis, reference sources, data and splits,
information available to each method, author implementation revisions, adaptations,
training and model selection, postprocessing, metric definition and uncertainty.
Record the unresolved differences and exactly which claims they limit.

## Decision or issue record

Use one concise entry: identifier; problem; impact; evidence; action; owner if
delegated; current status; closure evidence. Preserve the reason for a decision,
not just the chosen setting. Do not erase superseded decisions; mark their
replacement so another researcher can follow the change.

## Reader-facing results table

Show condition, method, metric and direction, score with appropriate uncertainty,
data/protocol identity, evidence level and status. Missing results remain visibly
missing. Keep incompatible comparisons in separate groups. Link the full records
instead of reproducing logs in the table.

## Resumption note

Before a handoff or pause, record the latest verified state, authorized resource
mapping, live job identities, checkpoint location, pending decisions and next
safe action. State whether execution is authorized to continue. An old plan or
an existing checkpoint does not override a later pause instruction.
