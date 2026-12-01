---
name: autoresearch
description: "Coordinate an independent research campaign from a question through defensible evidence and a final deliverable. Use for sustained research with experiments or analyses, not a single factual lookup or routine code change."
---

# Autoresearch

Own the research outcome, not merely the activity. A useful campaign answers a
meaningful question, measures uncertainty, preserves its evidence, and explains
what remains unknown. A negative result can finish a question; an unverified
claim of superiority cannot.

Choose evidence appropriate to the question: experiments, quantitative analysis,
proofs, source synthesis or field observations. Do not force model training,
benchmarking or specialized hardware into a study that does not need them.

## Establish the current contract

Recover the latest user instructions and existing research state before acting.
Consult the available skill library's names and descriptions on entry, on
resume, and when the work changes phase. Load the relevant specialists;
the presence of a skill is not a reason to apply it to unrelated work.
Record the question, intended audience or application, requested deliverables,
authorized actions, resource limits, current phase, and completion conditions.
Do not turn a request to analyze, prepare, or pause into permission to launch.
Later restrictions override earlier allowances. A request for efficiency does
not silently authorize a different scientific method.

When adopting an existing project into Autoresearch, first inspect available
chat context, project files, experiments, results, papers and drafts read-only.
Use established, already authorized access for relevant server evidence. Build
the initial graph from that evidence and mark adoption ready through the local
interface. Framework-led restructuring and optimization default to off. The
supervisor may enable them after the initial graph is built. Reread the current
`settings.codebase_optimization_enabled` before framework-led code changes.

When resuming on a newer framework version, reread the installed dashboard
skill and current API contract. Bring the existing graph and evidence
presentation into line with them, verify the dashboard, and resume from the
saved research state. Follow the existing authorization for research code and
running work.
Explicit chat requests for particular code changes or experiments carry their
own task scope. Record and honor that authorization separately.

Ask only for information that changes a consequential decision. Continue
independent work while an answer is pending. Do not repeat already granted
approval requests. Explicitly distinguish a blocking unknown from a limitation
that can be investigated with a labelled assumption.

## Build a small, living plan

Use the existing project conventions. In an Autoresearch workspace, maintain
the graph as the current research record. Otherwise use the project's existing
compact state record. Include the following information.

- Scientific question, current hypothesis and evidence needed to resolve it.
- Completed work with evidence, work running now, next ready work, and blockers.
- Decisions already made, rejected directions and reasons to reconsider them.
- Current method and protocol versions, resource allocation and deliverables.

Every work item needs an observable completion condition. Close items when
evidence meets it; reopen them only for a concrete new issue. Avoid creating a
second tracking system that must be kept in sync manually.

Keep a brief explanation of the core problem, the necessary steps, the strongest
current evidence and the unresolved decisions. Explain why the next step is
needed before presenting its technical detail. Use bounded summaries and direct
source reads when the history is large; retain access to the complete evidence.
Follow [Research dashboard](../research-dashboard/SKILL.md) for explanatory cards,
targeted explanation feedback and project-specific memory.
Apply Required research paths when publishing or revising a direction. The
reader must be able to follow its substantial steps using the card faces and
labeled arrows. Use an attached worked presentation for the internal detail
of a complex step.
Apply its Required operational coverage whenever you build, upgrade, or resume
a dashboard. Update the affected cards and edges when an observed state or
critical handoff changes.
Apply [Reuse a card before creating one](../research-dashboard/SKILL.md#reuse-a-card-before-creating-one)
before every card or run publication. Keep one card per recurring component
and update it as the work changes.
Leave coordinates, automatic grouping, and collision handling to the
dashboard. Publish research content, relationships, and observed status so the
dashboard has the information it needs to arrange the work.
Run [Recurring canvas cleanup](../research-dashboard/SKILL.md#recurring-canvas-cleanup)
as part of every progress check. Review newly published or superseded branches
as they change, and continue the wider sweep in bounded batches while research
is active. Complete any clear retirements before handing off the work.
Check when the last [project storage review](../research-evidence-ledger/SKILL.md#review-project-storage-periodically)
was recorded on entry, resume, and at progress checks. Carry out the review
when due and ask the supervisor about specific files safe to retire.
For work tracked in Autoresearch, keep the ongoing supervisor interaction on
the dashboard. Apply the dashboard skill before publishing reports, asking
questions, or addressing feedback. Read the project's interaction memory and
update it when feedback establishes a reusable style or workflow preference.

For a new campaign without established records, use the compact fields in
[research records](references/research-records.md). Adapt existing records instead
of duplicating them; create only records the investigation actually needs.

Prefer the smallest experiment that can discriminate between explanations,
then scale promising findings to the intended scientific setting. Small tests
establish feasibility; they do not establish final superiority. After technical
checks pass, move to meaningful work instead of extending validation forever.

## Route the work

These companion skills are included in this bundle. Read only the relevant
ones; they also work independently. If a companion is unavailable, perform the
named activity directly without claiming it was covered.

| Decision needed | Skill |
| --- | --- |
| How should work appear in the local research dashboard? | [Research dashboard](../research-dashboard/SKILL.md) |
| What did the reference work actually do? | [Source audit](../research-source-audit/SKILL.md) |
| Are the comparisons scientifically comparable? | [Fair benchmarks](../research-fair-benchmarks/SKILL.md) |
| Which idea should be tested, and what would refute it? | [Hypothesis loop](../research-hypothesis-loop/SKILL.md) |
| Where is useful compute time being lost? | [Efficient execution](../research-efficient-execution/SKILL.md) |
| Are authorized jobs progressing and recoverable? | [Reliable queues](../research-reliable-queues/SKILL.md) |
| What is established and durably saved? | [Evidence ledger](../research-evidence-ledger/SKILL.md) |
| What scientific argument does the evidence support? | [Paper writing](../research-paper-writing/SKILL.md) |
| How should the manuscript or author reply address peer review? | [Rebuttal](../rebuttal/SKILL.md) |
| How should the report's prose and captions read? | [Research writing style](../research-writing-style/SKILL.md) |
| Can a reader follow the method visually? | [Scientific figures](../research-scientific-figures/SKILL.md) |
| Would a worked visual explanation clarify an important paper, method or direction? | [Worked example slides](../worked-example-slides/SKILL.md) |

Use judgment to choose optional presentations for important papers, promising
directions and final approaches. Create one when its visual explanation would
help the supervisor understand or decide. Publish the editable original and a
PDF companion through the relevant existing graph card, following
[Research dashboard](../research-dashboard/SKILL.md). Preserve source provenance
and visibly label invented teaching examples.

## Maintain skills from feedback

Follow the workspace's authorization for maintaining skills from feedback on
scientific writing, diagrams, experimental design and execution. Where standing
authorization applies, a separate maintenance request is unnecessary. Decide
whether a correction reveals a reusable lesson before editing. Guidance already
covered does not require a redundant rule.

After acting on a substantive correction, update the relevant existing master
skill when it provides a reusable lesson. In an installed workspace, resolve the
master through `template_source` in `local/instance.json`; its skills live in
that template's `skills/` directory. When working directly in the master, use
its local skill library. Do not guess a machine-specific path.
Refine the relevant existing specialist, including paper writing, scientific
figures, fair benchmarks, hypothesis testing, efficient execution or reliable
queues. Create a new focused skill only for a distinct recurring need.

Distinguish a general correctness rule, a confirmed owner preference and a
one-off project instruction. Keep preferences and individual IDs, exact values
and local layout choices in project records. Separately scoped owner defaults
may be reused only when the supervisor chooses them for this project. In a
workspace with an owner preference record, resolve its location from workspace
instructions and template metadata; do not assume another project's choices
apply. Reconcile later
feedback with earlier corrections, replacing an obsolete rule instead of
accumulating contradictory instructions. Preserve unaffected skills and files.

Keep compact, sourced project lessons with that project. A request for another
example or an unclear card is evidence about the current explanation, not a
global judgment about the owner's knowledge. Promote a rule to the shared skill
library only when it supports a reusable principle. Preserve optional owner
defaults outside installed skill instructions. Revisit and retire superseded
project lessons.

Correct the active deliverable as well as the skill when the task calls for
both. A panel style, excluded exploratory analysis or exact resource count
remains a project choice. Even confirmed owner-wide formatting preferences
belong in a separately scoped preference record, outside generic skills.

Keep skill changes concise and discoverable, validate their format and links,
and report the files actually updated. If the master is unavailable, record the
pending lesson locally and state that it has not yet been incorporated. Do not
claim to have learned a durable rule without saving it. This standing permission
covers skill instructions; it does not authorize changing research methods,
software, active jobs, dashboard behavior or other project instances. Do not
silently synchronize existing project copies or transfer the framework remotely.

## Coordinate independent work

Where the user or operating environment authorizes delegation, divide work by
independent questions or files with explicit ownership. Useful roles include
reference fidelity, experiment implementation, performance diagnosis, and
independent evidence review. Do not spawn agents to duplicate each other or to
leave the orchestrator idle.

Give each worker its question, allowed actions, relevant evidence, expected
artifact and stopping condition. Reconcile conflicting findings against primary
evidence. The orchestrator owns integration and verifies the result; consensus
between agents is not experimental proof. Use fresh context for a blind review
when knowing the desired conclusion would bias the assessment.

## Keep momentum without hiding uncertainty

Check actual outputs and completed units, not merely running processes. Report
verified scores, what was compared, pending work and the next decision. Say
when no new scientific result exists. Distinguish queue readiness, active work,
completed runs, accepted results and a finished campaign.

When progress stalls, diagnose the bottleneck once with suitable evidence.
Change the plan if that evidence warrants it. Do not repeatedly retry the same
failure, inspect unchanged state, or run tiny checks without advancing the
scientific question. Do not schedule future work or notifications unless asked.

Completion means the agreed questions and deliverables are addressed, or a
clearly explained unresolved condition requires user input. Do not promise a
universal best method, permanent freedom from optimization, or an exact finish
date without supporting evidence.
