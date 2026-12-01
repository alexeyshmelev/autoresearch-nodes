---
name: research-evidence-ledger
description: "Maintain concise research results, decisions, experiment history and durable artifacts. Use for progress reporting, preventing repeated dead ends, campaign handoff, publication traceability or authorized archival and cleanup."
---

# Research Evidence Ledger

Make it possible to answer what is known, what changed, what remains, and why a
direction was abandoned without reading every log. Preserve evidence once and
derive public summaries from it instead of maintaining conflicting copies.

## Record experiments and decisions

Assign stable identifiers to experiments. Record question or hypothesis, code and
configuration identity, data/split identity, method, stage, resources, status,
training or analysis budget, result artifact and conclusion. Preserve failures,
negative results and superseded runs. A revised protocol gets a new identity;
do not silently replace an old score with a differently defined one.

Keep a short conclusion for each experiment: what it supports, what it does not,
and what action follows. Link detailed logs for investigation rather than copying
them into status reports. Reopening an old hypothesis requires a recorded reason
that could change its outcome. Do not rerun a completed experiment merely because
its history was inconvenient to locate.

Maintain open issues with impact, owner when applicable, next action and closure
evidence. Track coverage across requested datasets, methods and conditions so a
long-running subset does not hide an omitted comparison.

## Keep a reader-facing scoreboard

Use the project's main overview or equivalent agreed location. Show the current
method name, its established advantages, scope, limitations, and best eligible
results for each setup. Include dataset/condition, comparison methods, metric
direction, score, uncertainty when available, evidence level and missing results.

Separate development, confirmation, reported publication and application results.
Label split-specific results and keep prescribed split aggregates explicit.
Do not combine scores from different label definitions, information access or
evaluation protocols as though they were one comparison. Use meaningful names
for methods and conceptual ablations. State
whether the selected result is a validation-selected model, a final test score,
or simply the best observed development run. Preserve the complete run catalogue
so a headline does not conceal cherry-picking.

Use one canonical score source keyed by experiment version, dataset, method,
evaluation role and split or seed. Resolve aliases before building tables so
one method is not counted twice under different names. Keep a verified cell
stable across reports unless new evidence changes it. Explain missing cells as
not planned, pending, failed, invalid or unavailable to the current collector.
A reader failing to load an artifact does not mean its score was never produced.

## Answer progress questions with evidence

Lead with the actual state: completed comparisons and scores, work progressing,
remaining jobs, blocker if any, and next result expected. Use a compact table when
several setups matter. Distinguish verified facts from estimates. If no new scores
exist, explain the measured work done and the stage preventing them; do not imply
that accelerator usage alone is scientific progress.

Keep routine updates concise. Report meaningful changes, failures, decisions and
completion; avoid narrating unchanged polling. A final response must stand on
its own even if earlier progress messages are hidden.

When the owner requests a campaign-wide report, preserve coverage of the agreed
experiment branches rather than shrinking to the newest successful subset.
Separate GPU allocations from requests and job counts, completed training fits
from completed scoring, and execution completion from scientific acceptance.
Organize by the owner's experiment plan when requested, with relevant metrics
and a clear explanation of each blocker or unfinished comparison.

### Adapt the campaign update

Read the project's current reporting preferences. Choose prose, tables and
emphasis according to the decision the report supports. Give the snapshot time,
show completed work against its denominator and label conditional totals. Keep
planned stages distinguishable from completed work. Explain changes in resource
use through verified causes, with an explicit statement when no new comparison
is ready. Formatting choices grant no permission to alter experiments or jobs.

## Save results durably

Use the approved repository or artifact store. When continuous pushing has been
authorized, save code, configurations, concise results and decisions at meaningful
milestones, then verify the remote revision or artifact receipt. Do not claim
local commits are pushed. Do not publish private data, secrets or restricted
artifacts just because a repository exists.

Keep large raw data, caches and environments separate from source history when
possible. Preserve the material needed for the promised level of reproducibility:
data provenance, retrieval or generation recipe, code, configurations, metrics,
and essential predictions or checkpoints. Regenerable, licensed and irreplaceable
artifacts may require different storage choices. A paper links to the repository;
internal file inventories belong in the evidence records, not the narrative.

## Review project storage periodically

Review project storage on the first pass and at least every 24 hours while
research is active. Review sooner when disk use grows unexpectedly, available
space threatens upcoming work, or a batch of experiments is archived. Compare
the current allocated sizes with the previous reading. Reuse cached repository
measurements and run a bounded read-only scan of the directories responsible
for the growth. Record the date, measured scope, largest contributors, and any
pending decisions in the existing project evidence record, even when there is
nothing to propose. Use only authorized paths and hosts.

Include archived and superseded experiments whose files remain on disk. Use
the saved run record to distinguish disposable files from evidence needed for
replay, audit, or active or planned work. Check actual consumers, running jobs,
recorded artifact paths, and retention decisions. Look for regenerable caches,
unused environments, duplicate outputs verified against the retained copy, and
old backups eligible for retirement. Preserve the code, inputs, definitions,
metrics, and unique evidence needed to explain and reproduce results.

Ask about a specific candidate when the checks support deletion. Give its
exact path and host, experiment or purpose, estimated reclaimable space,
what will remain, and the consequence of losing it. Record any pending
approval so another agent can resume it without asking again. Use the
dashboard's `question.create` action when available. A Yes authorizes only
the named target. Keep files when the answer is No, uncertain, or pending.
Respect recorded decisions and revisit a declined candidate only when a
material change warrants a new discussion.

## Archive and clean up only when authorized

Verify the current approval and repeat dependency, writer, and size checks
before acting. If the target or consequences changed, obtain fresh approval.
Resolve the exact project boundary, symlinks and mounted paths before deletion.
Inventory what will be retained and what will be lost, including untracked and
ignored results. Leave files with active writers for a later review. Verify
retained files or selected backups directly at their destination before cleanup.

Remove only the authorized target. Verify that the target is gone, retained
evidence still opens, and its parent and neighboring projects remain. Record
the files removed, the verified space change, and the approval reference. Mark
an approved dashboard request Acted on after verification. Never treat canvas
archival or this skill as approval to delete files.
