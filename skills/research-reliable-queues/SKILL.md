---
name: research-reliable-queues
description: "Prepare, operate and recover authorized research job queues with explicit dependencies, progress evidence and resource ownership. Use for stalled campaigns, idle assigned devices, duplicate work or checkpointed pause and resume."
---

# Reliable Research Queues

A running process is not a completed experiment. Operate a queue that can explain
what is running, why other jobs are waiting, and what evidence will complete each
job. Apply only within the currently authorized hosts, directories and devices.

Use visible plaintext operational commands and scripts. Keep credentials private
as data; do not conceal executable payloads in encodings or decoder wrappers.
Follow the environment's approved access routes without silently changing or
restarting connectors to bypass a restriction.

## Make the campaign executable

Describe jobs as a dependency graph with stable job identifiers, immutable
configurations, input identities, expected outputs, stage, resource requirements,
checkpoint policy and completion criteria. A job is complete only when its outputs
pass semantic validation; an exit code or existing filename is insufficient.

Use states such as pending, ready, running, paused, completed and failed, with
explicit reasons for blocked work. Keep stage progress separate from job status.
Preparation-only requests stop before launch. Once execution is authorized,
exercise a small end-to-end path, then launch meaningful jobs and verify that
completed work units increase.

## Admit work using actual capacity

Map the user's allowed resources to physical device identities, including any
runtime remapping. Preserve this mapping in job records. Estimate host memory,
device memory, CPU threads, storage and I/O for each phase; reserve sufficient
capacity for coexistence without imposing arbitrary unused margins.

Fill independent ready work on authorized idle resources when it improves useful
throughput. Do not invent GPU work for a CPU-only stage or interfere with unrelated
jobs. Other users' activity does not authorize stopping their processes. Sharing
resources is permitted only within the owner's current instructions and measured
capacity. Avoid queue deadlock caused by mutually waiting resource reservations.

Distinguish resource requests from actual placements. When the owner requests
compact node occupancy, verify scheduler allocations, node identities and device
counts after launch. Pending jobs may be constrained by CPU, RAM or reservations
even when GPUs appear free. Distinguish short backfill windows from normal jobs
and honor the requested runtime. No resource count or limit from a past campaign
becomes a default for a new one.

For nested Slurm steps, inspect inherited resource environment variables alongside
explicit `srun` flags. An inherited `SLURM_TRES_PER_TASK` can conflict with a new
GPU-per-task request before the training code starts. When explicit step flags
fully specify the intended resources, remove only the conflicting inherited
variable in that child environment and verify the resulting placement in a small
real allocation. Preserve the parent allocation and unrelated jobs.

Use cheap, bounded resource checks rather than repeated full filesystem scans.
Surface stale telemetry and unavailable checks; do not silently block forever.

## Make retries safe

Use exclusive ownership or leases to prevent duplicate controllers. Persist job
state atomically and validate expected outputs before resuming. A timeout or lost
connection leaves delivery uncertain: reconcile the recorded process/job identity
and artifacts before resubmitting. Partial outputs are not accepted results. For completed jobs purged from the live
scheduler view, reconcile through accounting and retained verified run artifacts;
a missing live record alone does not invalidate completed work.

Classify failures as transient infrastructure, deterministic code/data, or
resource exhaustion. Retry transient failures with a bounded policy. Diagnose
deterministic failures before rerunning them. Change memory or concurrency only
with evidence. Record failure, repair and recovery; an endless restart loop is
not autonomy. Test stale locks, interrupted writes, failed dependencies, resumption
and duplicate launch prevention in an isolated small workload.

Keep cumulative scheduler preemptions as telemetry rather than a lifetime retry
budget that can disable a progressing campaign. Bound infrastructure recovery
using new failures and validated work since the last progress event, with
backoff for repeated failures without progress. Rechecking the same terminal
jobs must not consume additional retries. Exercise the installed controller
entry point so a shadowed or duplicate handler cannot leave the effective
failure policy untested.

## Observe scientific progress

Track stage, completed/total work units, recent progress timestamp, throughput,
checkpoint and available scores. Heartbeats establish liveness only. If devices
are busy but no score exists, state the stage being computed, how much is done,
and the event that will produce the first score. If a device is idle, identify
whether it is blocked, unassigned, between phases or no longer needed.

For campaign updates, follow the current project's reporting preferences and
[the evidence ledger](../research-evidence-ledger/SKILL.md#adapt-the-campaign-update).

For progress across resumed runs, include prior processed work and distinguish
optimizer updates from examples or sequence units. Account for changed batch
sizes, accumulation and data populations before converting steps into epochs.

Use progress thresholds appropriate to the workload, not arbitrary short runtime
limits. Respect an explicit request to remove time limits while retaining stall
detection and resource boundaries. Estimate completion only from measured rates
and remaining work; distinguish unknown duration from zero progress. Prefer
event-based or bounded waits over frequent unchanged polls. Do not create a
recurring monitor unless the user requests one.

## Pause, release and resume precisely

Distinguish stopping dispatch, suspending a process, checkpointing and releasing
resources. Operating-system suspension can retain accelerator memory. When asked
to release devices, disable new dispatch, checkpoint task-owned work when possible,
then stop those workers and verify release. If a user instead requires literal
suspension, disclose retained allocations rather than claiming resources are free.

Identify processes by verified job identity, owner, working directory, command
and start time, not a broad name match. Avoid recycled PID mistakes and unrelated
sessions. Resume only after authorization and restore the verified checkpoint
with its configuration. Keep scheduling paused after deletion or decommissioning.

Verify that the normal resume path actually restores the intended weights and
progress rather than inferring this from a job name or resume flag. If no usable
checkpoint exists, disclose that a fresh initialization would be required.
For distributed training after a scheduler requeue, derive a fresh shared launch
identity from the current rendezvous and restart generation; a watchdog attempt
number can repeat. Before optimizer work, require all ranks to agree on the run
directory, configuration, saved checkpoint and restored step, with a bounded
timeout. Reject mixed or missing rank state rather than continuing into a later
validation hang. Confirm recovery with advancing steps from the new attempt;
GPU memory allocation and old progress bars do not establish resumed training.
When stopping work, disable the responsible watchdog before cancelling jobs so
it cannot recreate them. Preserve or rearm recovery when continuation with a
watchdog is requested, within the user's current scope.

When changing distributed world size, explicitly account for the new global
batch, restored optimizer/scheduler step, rank RNG states and data cursor. A
trainer may reinterpret old update counts using the new sharding and skip
unconsumed data. Preserve the cursor correctly or document a deliberate new
data-order phase; do not describe the latter as bitwise continuation. Record
cumulative example presentations separately from the trainer's epoch display.

If a controller serves other projects, disable only this task's dispatch path.
Verify that this task released its allocations; unrelated authorized activity
may mean the devices are still busy. Report that distinction accurately.
