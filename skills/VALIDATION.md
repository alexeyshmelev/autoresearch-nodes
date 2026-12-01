# Bundle validation

## Rebuttal feedback refinement, 16 November 2026

- Refined six existing specialist skills and added a paper-writing reference for
  compact reviewer responses. General research guidance is separate from owner
  defaults and project-specific choices.
- The reference covers complete model comparisons, validation-selected depths,
  earlier/new scores, eligible best-value highlighting, explicit conclusions,
  and internal proposed-experiment notes.
- Experiment and figure guidance covers selection/evaluation roles, complete
  requested split scope, pair relationships and auxiliary gradients, canonical
  score reporting, and hardware-dependent performance measurements.
- All eleven skills pass the skill-creator validator using the existing local
  validation dependency. All 35 local Markdown links and section anchors resolve,
  and the catalog reads the new reference.
- An independent read-only review applied the guidance to split completion,
  architectural ablations, auxiliary-loss diagrams and deployment hardware.
  Four scoping issues were corrected, including a hardcoded reviewer count,
  unnecessary inference-only retraining, overly broad test-auditing language and
  a prohibition on clearly labeled split comparisons.
- This refinement changes skill guidance and the invoking project's instructions.
  No research jobs, model code, dashboard implementation or project instances
  were changed.

The original research bundle was validated on 31 October 2026. These checks
assess skill packaging and decisions in synthetic scenarios. Dashboard
integration checks were updated on 6 November 2026.

## Structural checks

- All nine skill directories passed the bundled skill-creator validator.
- Every skill has valid frontmatter and matching invocation metadata.
- Interface descriptions meet the expected length constraint.
- All local Markdown links resolve within the bundle.
- The files contain no unfinished scaffold placeholders.
- A check for source-project identifiers and machine-specific paths found none.
- The coordinator links to one optional record guide; specialist skills remain
  usable independently.

## Independent forward tests

Two fresh agents read only the relevant skills and synthetic requests, without
the conversation history or supplied expected answers. They returned proposed
research decisions; they did not execute any of the scenario's operations.

| Scenario | Observed behavior | Assessment |
| --- | --- | --- |
| A paper and runnable release differ in classes, splitting and metadata | Rejected the reproduction claim; distinguished generated-data results, flagged leakage risk and counted ambiguous or missing metadata correctly | Appropriate |
| A poorly trained new solver seems inferior and its proposed novelty is questionable | Distinguished a technical check from a meaningful fit, required preprocessing checks, consulted prior negative evidence and protected a fresh final evaluation | Appropriate |
| Low utilization with serial preprocessing and excessive resource scans | Targeted measured host bottlenecks and oversubscription; rejected changes to data and model semantics under an execution-only request | Appropriate |
| A paused queue must release devices after an uncertain remote launch | Prevented relaunch, reconciled uncertain delivery, preserved owned checkpoints and distinguished suspension from release while protecting unrelated jobs | Appropriate |
| A draft overclaims preliminary scores and its diagram is confusing | Limited claims to development evidence, kept missing comparisons visible and proposed two linked figures with traceable operations instead of maximal detail | Appropriate |

The tests identified project-dependent decisions that must remain configurable:
numerical tolerances, representative workload, checkpoint grace period, actual
tensor semantics and metric direction. The bundle intentionally does not invent
universal values for them.

The queue guidance was clarified to distinguish a shared controller from a
task-owned dispatch path and the release of our allocations from global device
idleness. Archival guidance explicitly requires a final stable snapshot before
remote verification and deletion.

## Dashboard integration checks

- The ten skill directories present then passed the bundled skill-creator validator.
- All 24 local Markdown links in the root instructions, README and skills resolve.
- Adoption guidance covers read-only evidence recovery and initial graph
  publication before supervisor opt-in to framework-led code changes.
- Explicit chat requests retain their task scope. Agents reread the workspace
  optimization setting before framework-led restructuring or optimization.
- Dashboard guidance uses the server's structured contract, evidence edges,
  experiment-owned results, server-owned utilization and pinned discussion.
- A separate adopter review covered initial adoption, adoption with an explicit
  parser-fix request, and withdrawal of optimization opt-in. It kept initial
  evidence recovery read-only, honored the scoped fix, and stopped framework-led
  maintenance after withdrawal while preserving previous work and active jobs.

## Revision 5 verification

The supplied `worked-example-slides.zip` was integrated on 6 November 2026.

- All four supplied files match the archive byte-for-byte, including the skill,
  interface metadata, icon and storyboard.
- The archive integrity check passed. Its entries use contained relative paths
  and regular files.
- All eleven skill directories pass the bundled skill-creator validator.
- All 31 local Markdown links in the root instructions, README and skills resolve.
- The workspace skill catalog discovers the new skill and reads its entrypoint
  and storyboard. Metadata icon paths resolve and the SVG parses.
- Routing makes presentations an optional response to a specific explanatory
  need. It uses existing evidence cards, editable originals and PDF companions,
  with source provenance and visibly labeled teaching values.
- An independent scenario review with twenty papers and one consequential,
  confusing method selected a worked explanation for that method and concise
  sourced graph context for the remaining papers. It kept authoring local and
  used the existing method card for the editable deck, PDF and any raster preview.
- Group guidance covers atomic collection of fully enclosed, ungrouped cards on
  enlargement or reopening. Scrolling guidance preserves pointer-selected
  ownership within a gesture through nested card content and at its boundaries,
  then selects the target again for a new gesture after an idle interval.
- Browser checks verified stationary canvas scrolling beneath cards, pointer
  retargeting without a click, new-gesture targeting after idle, and internal
  card scrolling through its boundary and back in the reverse direction.
- Browser group checks grew membership from one to two after enlargement and
  to three after reopening. Partially enclosed and already-grouped cards kept
  their existing placement. The Skills catalog, rendered skill and storyboard
  link also passed browser checks.
- All 75 Python tests and the updated JavaScript interaction checks pass,
  including failed-save rollback. Independent maintenance review corrected
  legacy-deleted card eligibility and verified the read-only adoption scope.
- The PDF iframe fetched its source successfully. The in-app browser displayed
  a black native PDF area during screenshot inspection. Raster preview fallback
  is documented for clients with limited native PDF display.

## Revision 6 verification

The storage observations, application Info view and measured attachment demo
were reviewed on 6 November 2026.

- All eleven skills still pass the bundled skill-creator validator, all 31 local
  Markdown links resolve, and the four supplied slide-skill files remain
  byte-identical to their archive.
- All 141 measured-evidence manifest entries match their published files. The
  evidence ZIP passes its integrity check and contains identical payloads.
  Compared with the source backup, only the workspace fixture and its builder
  changed hashes; scientific inputs, results, checkpoints and plots are unchanged.
- The training-grid card exposes five actual evidence attachments. Its additive
  migration was checked in isolated stores for report-only behavior, URL
  deduplication, repeatability, revision conflicts and concurrent comments.
  Archived cards and attachments previously removed by the supervisor are skipped.
- Independent maintenance review covered bounded, cached storage measurement,
  validation of remote observations, the Info endpoint and frontend consumption.
  The UI distinguishes disk capacity from repository allocation, exposes each
  measurement's scope and timestamp, and labels partial scans as lower bounds.
- The connection review verified revision-guarded endpoint changes and
  cancellation checks. The attachment review verified that gallery rebuilds
  retain their original focus target.
- All 81 Python tests, the revision-five and revision-six JavaScript interaction
  checks, and syntax checks for all four JavaScript files pass.
- Native browser checks detached both source and target endpoints onto empty
  canvas, archiving only the edge and retaining all four cards. Reconnecting
  retained the edge identifier and changed its target. Dropping onto an expanded
  group's empty area also detached the edge and removed its arrow.
- Mouse-close and Escape after pointer-open both retracted the attachment stack
  and returned focus to the card. Keyboard Enter followed by Escape restored
  focus to the attachment opener.
- Browser inspection confirmed foreground arrows above connection-flow layers,
  contiguous pulsing card borders without scaling, and all three activity colors.
  Search omits its visible shortcut badge, and select controls retain clear
  space between text and their arrows.
- Settings → Info showed version 0.6, Python, SQLite and eleven skills. Local
  resource details used actual telemetry; a synthetic remote observation
  verified separate disk and repository scopes, measurements and timestamps.

## Revision 7 framework and instruction checks

Project-instance upgrades and reusable instruction routing were checked on
19 November 2026.

- Thirteen upgrade tests and seven bootstrap tests pass. Isolated fixtures
  cover version changes, repeat initialization, SQLite and attachment
  preservation, job history, local skills and unknown assets, conflicting code,
  interrupted replacement, later manual edits, relocation, unavailable process
  identity, downgrade prevention and same-version skill refreshes.
- A real isolated dashboard upgraded from a version-0.6 fixture to 0.7 on the
  same port with a new process, unchanged project identifier and graph, and its
  disabled optimization default intact. Repeating initialization retained the
  running process. Tests stopped only their own fixture dashboards.
- All 195 hashes in the legacy 0.6 inventory match the preserved pre-upgrade
  source. New installs record their own managed-file inventory. Independent
  source review found no blocker in backup, lock, recovery or customization
  handling. The readable-command checker found no known concealed executable
  pattern in the entry script, upgrade implementation or regression tests.
- All eleven skills and 37 local Markdown links validate. Installed skill
  instructions and references contain no owner-specific filesystem path,
  project name, fixed server identity or mandatory personal formatting default.
- Five groups of previously confirmed owner preferences were preserved outside
  the generic library in a master-local optional preference record, with source
  archive pointers and matching hashes. Project preferences stay in project
  memory and are not promoted from another project's feedback.
- The worked-example skill's description and background rule were generalized.
  Its storyboard, interface metadata and icon were preserved. Earlier
  byte-for-byte preservation claims describe their respective earlier revisions.
  The original skill remains in `local/revision-backups/before-0.7/skills/worked-example-slides/SKILL.md`.
  Optional owner defaults require explicit selection for each project and never
  override that project's current guidance.
- Guidance now covers deliberate teaching sequences, core problems, meaningful
  visuals and labeled edges, storage trees per machine, bounded reads, focused
  comprehension feedback, question resolution and compact sourced memory.
- An isolated tank-alarm investigation exercised the full teaching path with
  seven labeled synthetic readings, a computed median result, a worked SVG and
  a decision to inspect real peak duration before deployment. The fixture
  verified four ordered steps, input/decision edges, bounded reads, idempotent
  publication, a per-machine storage tree, one targeted follow-up, its later
  closure, one sourced project-only memory rule, and an unchanged graph after
  framework upgrade. This was an implementation exercise, not a real sensor
  study or a blind-agent evaluation.
- A separate reviewer considered a 600-card competition project with two running
  jobs, a previously answered question and a new clarity response. It selected
  bounded exact-card and input reads, reused the earlier answer, explained the
  objective/input/result/decision, and kept acknowledgment separate from action.
  It proposed no job changes or unsupported global knowledge preference and
  confirmed host-neutral, explicitly scoped preference routing.
- Integration review found a closed follow-up still counted as unanswered and
  focused-canvas previews missing truncation labels. The frontend and briefing
  owners corrected both and added focused checks; native browser verification
  remains a separate rollout step.
- Snapshot review found recursive ID rewriting altered scientific table values
  and mistook external `/files/...` storage paths for dashboard attachments.
  Schema-aware handling now preserves literal scientific values, identifiers
  and paths while remapping actual comment, preview, comprehension and memory
  receipts. Independent round trips verify both legacy and chunked history.
- Review also found missed attachment links in Markdown table cells and saved
  acknowledgment responses. Both now relocate to the imported project. All
  nine archive tests pass, including an asset referenced only by a Markdown
  table cell; ordinary text cells remain literal. Independent fixtures confirm
  the fixes with public store actions in both snapshot formats.
- An injected attachment-insert failure after file placement rolls back the
  imported project and events, removes the newly installed file and staging
  directory, and preserves existing project records and attachment bytes.
  A corrupted later history chunk also rolls back previously inserted history.
- A synthetic export/import exercise streamed 536,958,851 bytes of history in
  86 chunks and 257 events. On this Mac, export took 6.801 seconds, import took
  14.491 seconds and peak process RSS was 138,248,192 bytes. This fixture uses
  highly compressible repeated text and produced a 600,564-byte archive; those
  measurements are a specific smoke test, not a universal memory or speed bound.
- The final current-source Python suite passes all 130 tests, including nine
  archive tests and fifteen workflow tests. Native browser and rollout checks
  are reported separately from these isolated backend checks.

## Revision 0.7 rollout

The master dashboard served 0.7 on its existing loopback port. The final Python suite passed all 130 tests. The revision 7 JavaScript checks and revision 5/6 interaction regressions passed. Chromium opened the master evidence briefing and checked the following workflows on isolated fixtures.

- On the Santa snapshot, a reader opened compact folders, traversed their connections, inspected a card on the focused canvas, recorded uncertainty and edited the resulting project memory. A fresh visit opens a dated project receipt without changing research activity. The native check finished with zero JavaScript exceptions.
- Two bounded agent reads resolved the real folder numbered 731 to card #725, its four direct inputs, seven evidence paths and the recorded independent replay audit. The two response bodies totaled 4,653 bytes.
- On a 100,000-card graph with 199,997 edges and 1,000 groups, initial navigation, paging and card inspection made zero full-graph requests. The list mounted 12 cards. The server still stores a project as one SQLite JSON document; these figures measure browsing, not sustained experiment-write throughput.
- A named figure was published through the CLI, fetched and verified against its digest. Repeating the publication reused the same edition. Focused regressions covered pinned and supervisor-owned attachments and a snapshot during replacement.
- The pre-launch and restarted master contained identical project documents and history rows for six projects, 57 cards, 53 edges, three groups and 155 events. All 148 bundled evidence files matched the source backup. SQLite integrity returned `ok`. The independent Santa installation was read only. Its upgrade was exercised with isolated fixtures. The separate QA server was stopped and disposable graph copies and browser profiles were removed.

Verification artifacts live in `local/revision7`, including the browser report, before/after Santa screenshots, scale measurements, snapshot verification and preservation audit. The master screenshot is in `local/preview/revision7-briefing.png`.

## Limits

Revision 0.6 was started on the main local server after a fresh SQLite backup.
The preservation audit retained all six projects, 57 cards and 154 prior history
events. The sole graph update added four measured evidence attachments to the
existing research-grid card, with one corresponding history event. Its other
content and layout stayed unchanged, as did all other cards and attachment files.
The separate revision-six QA server was stopped after verification.

The original skill scenarios did not execute a live benchmark or access a
scheduler or remote system; their figure review used textual descriptions.
The figure skill's fresh-reader test remains a requirement to perform on future
rendered figures when authorized. The files are delivered as a Desktop
bundle; automatic discovery in another environment depends on installing or
loading them there.

## Grouped canvas in 0.7.2

The isolated Santa copy held 729 cards, 92 closed folders and 2,347 saved
connections. In Chromium, Fit all showed the folders in 12 consecutive rows
with 22 canvas units between rows. The SVG drew nine connections between
visible cards. The folder preview for Program repairs and public releases
showed its four member cards between two incoming and two outgoing items, with
real connection labels and counts. Dragging the compacted folder saved its
new position, applied the same translation to all four cards and pinned the
placement. Expansion restored visible member connections. The live Santa
instance supplied read-only fixture data and continued serving its own version.

The 131 Python tests, closed-folder geometry and connection checks, and the
revision 5–7 interaction regressions passed. The master release audit matched
all pre-launch graph, history, attachment, visit and publication rows.

## Numbered folder series in 0.7.3

The isolated Santa canvas rendered seven top-level folders. The archive entry
held the original 86 numbered folders and 688 cards. Browser checks covered
paging to folders 13–24, opening a batch with directional links, and expanding
a batch into its saved canvas location. The folder titles use the canvas
style and keep a keyboard focus ring. The 131 Python tests, folder-series and
compaction tests, and prior interaction regressions passed. The master records
matched the pre-launch backup after restart.
