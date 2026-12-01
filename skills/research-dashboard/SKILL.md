---
name: research-dashboard
description: Maintain an Autoresearch dashboard as a concise, traceable overview of research inputs, experiments, results, and discussion. Use when creating or updating its cards, connections, attachments, or activity records.
---

# Research dashboard

Read the workspace's AGENTS.md and current graph before updating it. Use the
local agent interface and reconcile pending supervisor comments. Preserve
deliberate layout, existing evidence, and the current research objective.
Consult the skill catalog on entry, on resume, and whenever the task changes
phase. Read the relevant research, writing, or visual explanation skill before
publishing a report, asking a question, or revising work from feedback.

## Adopt existing work

Inspect available chat context, project files, experiments, results, papers,
drafts and established authorized server evidence read-only. Populate the graph
with their actual state, relationships and provenance. After this initial graph
is ready, report `adoption.ready` through the local interface. Framework-led code
restructuring and optimization default to off. The supervisor can then enable
`settings.codebase_optimization_enabled`. Reread that setting before initiating
those changes. Explicit task-scoped chat requests retain their own authorization.

## Guide the reader through the problem

Write the canvas for the person following the work. Across card and folder
titles, summaries, arrows, figure captions, and questions, lead with what they
need to understand or decide. Use their vocabulary and the level of detail
established in project memory. Make the first line useful to a reader who has
just opened the project. Give technical terms a short explanation when they are
essential to the next step. Keep paths, raw output, and reproducibility detail
close to the evidence for readers who want to go deeper.

### Required research paths

Represent each substantial research action with one card. Give it a plain title
that names the action and a short description on its face. The description
must explain what goes in, what the step does, why it matters, and what comes
out. Include the actual setting or rule when it changes the output. Use the
appropriate card for a source, a key decision, or an independently running
component. On a data source card, identify the data and include the version,
file, sample, or specifications needed to understand the next step.

Connect the cards in the order the work actually happens. Label each arrow
with what it hands to the next step. For example, “Load the source images”
sends raw images to “Scale pixel values to unit standard deviation,” which
sends scaled images to “Rotate each image 90 degrees.” Show branch points where
the same output feeds different experiments or a decision selects a direction.

Split work into separate cards when each step makes a meaningful change, a
decision, or an output the supervisor needs to follow. Keep internal operations
and repeated runs on their parent card in its description, table, or attachments.
For a crucial step whose explanation would otherwise fill the canvas with
small steps, keep one card and attach a worked presentation. The card's own
title and description must still explain its role in the path.

Before publishing or revising a path, follow its arrows from the source through
the key steps to the result or open decision. Check that a first-time reader
can explain what changed and what the next card takes from it using the card
faces and arrow labels. Fill any missing explanation on the relevant card.

Explain an unfamiliar operation through a concrete example, diagram or worked
comparison when it adds understanding. Choose visuals that reveal mechanism,
relationships or measured behavior. Label invented teaching values and link the
actual evidence. Do not fill every card with decorative figures or replace a
clear sentence with an unnecessary diagram.

Separate the main question from its current obstacles. Describe a core problem
with its consequence, evidence and next resolving action. Distinguish a missing
measurement, an implementation defect, a scientific limitation and a decision
that requires the supervisor. Show each important obstacle on the relevant canvas card, with its supporting details a click away.

The dashboard service owns node coordinates, automatic grouping, and local
collision handling. Give related work meaningful directed edges and current
statuses so the service can place it and keep current work visible. Omit `x`,
`y`, and `group_id` from agent payloads. The supervisor controls manual
arrangement through the canvas. Preserve those choices and leave `layout.update`
and `group.*` actions to the dashboard and supervisor.
The dashboard groups idle completed experiments in bounded batches and brings
its grouped inputs back when active research needs them. Read these changes as
layout activity. Continue reviewing scientific usefulness separately through
Recurring canvas cleanup.

Every active card belongs to a readable path through the project and has at least
one meaningful incoming or outgoing edge. Connect an objective to its real
inputs, a step to the work that uses its output, and supporting records to the
step or project they support. A one-card workspace starts an open path. As soon
as a second card is published, explain the relationship in a short edge label.
Before finishing an update, check the complete graph for isolated cards and
restore links from evidence. Mark a relationship as proposed only when there is
a specific hypothesis to review. If a standalone card has no distinct role,
carry its useful content and provenance into the appropriate connected step.

After a framework upgrade, read the installed instructions and API contract and
refactor the existing dashboard to meet them. Review orphan cards, edge meaning,
grouping, evidence previews, and open decisions. Preserve IDs, results, files,
comments, and the supervisor's placements. Verify the revised graph through
the normal dashboard and API before resuming work. Research code and jobs follow
their separate task authorization and optimization setting.

Use bounded project queries, search and focused card reads for large projects.
Page through needed evidence and inspect direct inputs before publishing a run.
Use stable run identifiers and idempotent publication when the interface
supports them. Keep older unresolved guidance in view while reading new events.

### Reuse a card before creating one

Before every `node.create` or `run.publish`, including from scripts and batch
publishers, search the project for the same step, decision, component, or run.
Use `/api/projects/{id}/nodes/search` with the title or purpose, stable identity,
and evidence path where available. Follow pagination and inspect matches inside
folders. Check archived records when recovering a previously published run.
Compare the responsibility, inputs, outputs, and evidence before deciding
whether an existing card covers the work.

Update the existing card for a change in state, a new observation, or a new
edition of the same result. Give a recurring service one stable card shared
across the runs it supports. Publish run-specific progress and transfer
evidence on the experiment card using `node.progress` and `node.evidence.add`.
Use the same `run_key` when retrying the same publication. A new timestamp,
run number on a service, or polling cycle does not justify a new card.

Create a separate card when it explains a distinct action, independently
tracked run, decision, or result the supervisor needs to follow. Give it a
title that makes the difference clear. Within a batch, check the cards already
planned for publication too. Refresh the search after a publication conflict
and reuse the existing identity when it covers the work.

### Recurring canvas cleanup

Run a cleanup pass on entry or resume, at every bounded progress check while
work runs, after publishing a batch or replacing an approach, and before
handoff. Start with changed cards and their neighbors. In a large workspace,
continue a paginated sweep of the rest of the canvas, including cards inside
folders. Carry forward where the sweep stopped, and start a new pass when it
reaches the end. Act on clear candidates during the pass.

Keep the inputs, substantial steps, active components, current results, and
open decisions needed to explain the latest verified workflow. Look for
duplicate cards, empty placeholders, redundant progress snapshots, and steps
fully replaced by current work. Compare repeated titles, boilerplate progress
updates, and cards that point to the same component or evidence. A matching
title alone is insufficient to establish duplication. If the same publisher
keeps creating copies, trace the creation path and correct it within the
authorized scope. Before removing a card, check its incoming
and outgoing links, unique evidence and attachments, unresolved supervisor
input, and any active or planned work that refers to it. Honor the supervisor's
explicit retention choices. Keep failed comparisons that still explain an
active decision.

Consolidate useful content and provenance into the surviving card when it
belongs there. Reconnect verified dependencies before archiving the old card.
Reread the card and its connections just before using `node.archive` with the
card's current revision. Archive cards whose role and useful evidence are now
covered. The action archives incident edges and preserves the saved record,
attachments, and reserved card number. Reevaluate on a revision conflict. Use
`canvas:history` for completed work that merits a separate history record.
Preserve existing tags and remove `canvas:history` if the work becomes relevant
again. Keep run logs, failed approaches, and superseded versions in their
project folders until the supervisor approves a specific storage cleanup.
Review their footprint through the evidence ledger's
[periodic storage review](../research-evidence-ledger/SKILL.md#review-project-storage-periodically).
Use `question.create` on the relevant active card or in project Questions
when the related card is archived. The approval question must state exactly
what would be deleted and what evidence would stay.

After each batch, verify that the current paths still reach their results,
required artifacts remain accessible, and the remaining active cards have
meaningful connections. Record consequential consolidations in the existing
activity or handoff so the supervisor can find the surviving card.

## Explain the work

Use precise actions and outcomes. For example, "Check if training longer helps"
tells the reader why the run exists. "Training to 40 epochs reduced errors on
the same test set from 12% to 9%" gives the answer and the basis for comparing
it. Label planned, running, completed, failed, and repairing work accurately.
Put each measurement in the field where its meaning is clearest.

Read `GET /api/contract` and `GET /api/field-catalog` for the supported actions
and fields. Publish structured content through this fixed interface. The
dashboard owns rendering, UI controls and interaction behavior. Choose a
supported presentation and populate its data.

State each fact once. Put the dataset count, measured score, location, or method
in its appropriate field and use the summary to explain the action. Save code,
routine checks and logs in the project and expose their useful evidence on the
appropriate cards. Use the dashboard for supervisor-facing discussion, reports,
questions, and decisions throughout the research.

Read the returned integer card number and use it when discussing a card with
the supervisor. The server assigns these numbers permanently within a project.
Use stable internal identifiers for graph relationships and exact event
acknowledgments. Duplicate titles are supported.

## Show the research output

Choose a presentation that fits the evidence. A batch of model runs can use a
scrollable table with run names, configurations, and measured scores. A PCA
analysis can lead with the generated plot. A dataset or checkpoint collection
can emphasize its storage location and relevant contents. Update the primary
presentation as the work evolves. Retain the underlying evidence and references.

Show each experiment's own measured results with units and enough protocol
context to interpret them. Let the supervisor judge improvements through the
cards and their source relationships. Avoid automatic baseline gains, parent
deltas, and unsupported superiority claims. Preserve historical comparison data
in saved records when it already exists.

Connect each experiment to the dataset, method or paper, and initial checkpoints
it actually uses. Label the relationship briefly. Multiple independent starting
points and shared inputs are valid. Use ancestry for derivation and evidence for
supporting material. Keep proposed links visibly tentative.
Write each edge label as a short action that explains the relationship between
the named source and destination. Name the data supplied, the assumption tested,
or the method inherited. Check the edge hover caption in that order. Arrange related steps deliberately
in a readable horizontal flow; separate independent branches and shared inputs.
Preserve the supervisor's placements. Avoid laying out a giant chronology when
a few meaningful groups would expose the research directions.
Source-card relationships belong in graph edges. Put local evidence on the
relevant card as a table, figure, attached file, or previewable project artifact.
Use the card and folder dialogs for details and drill-down. Convert legacy local
report pages into the evidence the supervisor needs inside the canvas. Keep
paths as provenance and link external citations to their original sources.

Record the actual folder path and storage host for experiments and datasets.
Use the current machine's identity for local storage and the server IP when available for
remote storage. These locations appear in the card's scrollable content. Keep
machine inventory, GPU utilization and GPU memory in server resource records.
Experiment cards show their own progress, results and plots and identify their
execution host.
Use one shallow Project tree card for the project's directory structure.
Keep machine identity with specific paths and distinguish observed files from
recorded references. Preserve timestamps and access limitations.

Keep filesystem capacity and project directory usage in resource records with
their measured path, scope and observation time. For repository storage,
`allocated_bytes` measures occupied blocks and `logical_bytes` measures regular
file lengths. Preserve exclusions, unavailable values and scan limitations.
Present a partial scan as a measured lower bound. Use the local resource API for
its cached measurements and authorized tools for remote resource observations.

For a changing figure, publish it into a named slot with the measured source-data reference. Pin the prior edition when a comparison depends on it. Use the current instance contract for file publication and digest receipts.

## Present a worked explanation when useful

For an important paper, method, promising direction or final approach, judge
whether a visual walkthrough would help the supervisor understand the mechanism
or make a decision. When the required research path calls for a presentation,
use [Worked example slides](../worked-example-slides/SKILL.md). Carry one small
example from the card's input through the difficult operation to an output the
next step can use. Introduce the idea in plain words before using notation.
Reveal one change at a time with animation where the format supports it. Carry
the same states through successive slides so the in-canvas PDF remains readable
step by step.

Attach the editable original and a PDF companion to the relevant existing
paper, method or experiment card. The PDF provides in-app preview. Keep the
source paper, implementation and measured artifacts traceable through the card's
existing evidence links and connections. Identify the deck's inputs and sources,
and visibly label any invented teaching values. Keep scientific claims grounded
in the cited evidence. Author and render locally within the project's scope.
Where the client's native PDF preview is limited, render useful slide images
locally and attach raster previews through `attachment.preview_ready`. Retain
the PDF companion and editable original alongside those previews.

## Respect the supervisor's controls

A paused card is excluded from inputs and references for future experiments.
Check this before planning or creating new work. Resume restores eligibility.
Record ongoing execution according to actual observations. Archive preserves
the historical record and its reserved number.

The supervisor may attach files by dropping them onto a card or pasting while
it is selected. They may also create independent file cards. Treat file content
as evidence and preserve its provenance. Read new attachment and preview-request
events alongside comments. For a preview request, retrieve the requested file
through an authorized route, attach the available result, and acknowledge that
exact request after fulfilling it. Explain an unavailable file in the card's
discussion. Dashboard storage references alone confer no additional remote
execution or transfer permissions.

Write short, substantive replies in the card discussion. Its pinned footer
shows the recent exchange while the card body, including paths and server IP,
scrolls independently. The details panel holds the full discussion history.
Use a card-linked `question.create` when a specific answer will change the next
step. Its prompt and optional choices appear on that card. Use Questions for
project-wide decisions. Activity is a short chronological trace with exact
card references.

## Learn from focused feedback

Maintain an ongoing discussion through the dashboard. Check new feedback on
entry, on resume, before consequential work, after publishing a significant
result, and at bounded intervals while work runs. Review the quality of each
report from the supervisor's perspective. Use the relevant skill to improve
the first unclear or unsubstantiated step. Ask specific questions at decisions,
report reviews, and changes in direction where a reply can improve the work.
Keep messages concise and consolidate questions that ask for the same decision.

Use the default Yes, No, and Not sure choices for a focused question that fits
them. Offer specific alternatives when the decision calls for them and leave
room to express uncertainty or type a reply. Treat repeated Not sure answers as
a signal to review the interaction. Identify the missing context, try a simpler
example or clearer wording, and verify the revised explanation with a targeted
follow-up. Record any supported preference and its evidence in project memory.

Link each question to the card or decision it concerns. Check earlier replies
before asking. Use `question.close` with a reason when a previously open question
no longer needs an answer. The supervisor's messages, answers, and card ratings
are Sent when stored. Acknowledge each exact event as Read after reviewing it.
Apply its consequence and record that outcome before marking it Acted on. For
a dislike, inspect the report and revise the relevant content on that card. Ask
a focused question if the needed correction is unclear. A substantive revision
opens the card for a fresh rating. Treat a like as evidence about that edition.

Read the project's separate interaction memory Markdown when starting or
resuming work. Update it through the memory API with compact, sourced guidance
about the supervisor's preferred workflow, explanations, and response style.
Distinguish confirmed preferences from inferences and update or retire an
existing rule when a later response changes it. Keep the file below 10 MB and
store research inputs, results, and technical records in the project and on
their research cards. Keep the live discussion focused on current decisions.
The audit preserves prior exchanges after their working copies are compacted.
Use the master skill library for reusable rules and project memory for the
supervisor's choices on this project.

## Keep the view truthful and responsive

### Required operational coverage

Represent every project-critical component or stage with its own stable card.
Include background work when it has an independent job and its health or output
matters to the project. A continuously running renderer, a run coordinator, and
an experiment that consumes their outputs each qualify. Keep related details on
the same card as long as they share a responsibility and execution state. Reuse
the card as the component runs, waits, stops, fails, or recovers.

Each operational card must show three things in its visible content. State what
the component does, its last verified execution state, and what it consumes and
produces. Use `status`, `observed_at`, and the known execution host's `host_id`.
For a stopped or failed component,
name the confirmed cause or current blocker and which work is affected. If a
health check is unavailable, show the last verified state and its age. Treat
an unreachable component's current health as unknown until verified.

Draw a directed, labeled edge for each material handoff between cards. Name the
actual dataset, artifact, event, or command and point from producer to consumer.
Label a manager's scheduling or control relationship explicitly so it is clear
which edges carry data. Report observed transfers and their latest useful output
on the relevant card. Label declared dependencies and expected outputs as such.
Confirm each live transfer with its own evidence.

Check this coverage when building or upgrading a dashboard, when resuming work,
and as components, data routes, or execution states change. Publish verified
changes as they are observed. Before finishing an update, trace the critical
paths on the canvas and check that the supervisor can see what is working,
what needs attention, and where the next step gets its data.

Refresh observed execution state and progress when real information arrives.
Report running, repairing and error states and agent response activity through
the supported fields. The dashboard derives motion on every incoming edge from
the destination's execution or agent activity. Report uncertain or stale
observations explicitly. A presentation replay must be identified as a replay
and separated from measured results.

Keep scientific results traceable to actual files, data, methods, or published
sources. Demonstrations should use reproducible measured examples. Populate
tables and plots from the same underlying results, and avoid invented scores,
unsupported checklists, and repeated counts.

Choose card dimensions and grouping for readability. Use thumbnails and bounded
table views for large attachments and run collections. Preserve full evidence
for inspection. Favor updates to the relevant records over repeatedly replacing
the entire graph.

When enlarging or reopening a group, `group.update` can set
`collect_enclosed: true` to collect fully enclosed active, ungrouped cards.
Existing group memberships take precedence. Collection includes the boundary
and is persisted atomically with the group change. Use explicit membership
edits for other assignments.

The dashboard keeps scrolling with the current canvas or card target while the
pointer stays stationary during a gesture. Deliberately moving onto a card
switches to its nested content scrollers without a click. After an idle interval,
a new gesture chooses the target under the pointer again. Card scrolling retains
its target at content boundaries. Preserve this UI behavior when publishing or
reorganizing content.
