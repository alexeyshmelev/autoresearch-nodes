---
name: research-efficient-execution
description: "Profile and optimize research pipelines while preserving their scientific and numerical meaning. Use when preprocessing, training, inference or analysis wastes resources or an execution refactor needs equivalence checks."
---

# Efficient Research Execution

Apply code changes within the user's current authorization. During initial
Autoresearch adoption, inspect existing evidence and record proposed improvements
in the graph. Framework-led optimization requires a completed initial graph and
the supervisor's current `settings.codebase_optimization_enabled` opt-in.
Reread that setting before changing code. A direct request to optimize particular
code supplies task-scoped authorization independently of this framework setting.

Optimize useful work per unit of time and resources. Device occupancy alone is
not evidence of efficiency: a busy accelerator can compute redundant work, and
a short idle interval can be appropriate. Diagnose sustained idle periods that
block ready work. Never manufacture utilization with unnecessary computation.

## Measure the full path

Instrument a representative run from data acquisition to accepted score. Separate
simulation, preprocessing, loading, transfer, forward/backward computation,
optimizer updates, checkpointing, validation, scoring and orchestration waits.
Record useful throughput, wall time, CPU demand, memory peaks, I/O and accelerator
activity over a meaningful interval. Distinguish warm-up, compilation and cache
construction from steady state, while retaining their end-to-end cost.

Benchmark on the intended deployment hardware when available. Otherwise compare
the old and new implementations on the same available hardware and workload,
record the hardware mismatch and avoid presenting that measurement as a target
runtime guarantee. Accelerator generation, CPU/RAM limits, storage, batch size,
compilation and preparation concurrency can change the ranking. Do not remove
an established optimization merely because a rewrite looks simpler. Measure its
effect, include cold-start cost and check the full intended evaluation scope.
Hidden production logs limit observability, not the need to validate behavior.

Find the critical path before changing code. Common causes include serial graph
or feature construction, repeated conversions, small batches, synchronization,
worker starvation, excess validation, large checkpoints, remote file access and
blocking resource checks. Do not assume that low accelerator use means insufficient
accelerator memory or that more workers will solve a memory-bandwidth bottleneck.

## Improve execution before changing the method

Use established accelerated libraries suited to the operation. Consider batching,
vectorization, sparse operations, prefetching, persistent workers, asynchronous
transfer, cached immutable preprocessing and fewer unnecessary synchronizations.
Reuse shared computation instead of rebuilding the same structures per sample.

Retain expensive predictions and intermediate features with their data, model,
conditioning and coordinate identities when this enables useful later analysis.
Share work across identical inputs only when their inference conditions match.
Distributed workers need exclusive sample ownership and durable completion
records so adding workers does not repeat finished work or silently lose samples.

Tune workers, thread pools and concurrent jobs together. Cap nested thread pools,
measure memory growth, and avoid oversubscribing the host. Parallelize independent
records or simulations without changing their meaning. Assign random streams to
stable work-item identifiers, not worker scheduling; check for duplicated streams
and missing or repeated samples. Keep order where the model requires it.

Use bounded, versioned caches keyed by data, preprocessing and configuration
identity. Do not cache labels or fitted statistics across prohibited split
boundaries. Restrict storage checks to the project's relevant paths and cache
expensive inventory results; do not repeatedly scan an entire machine.

When selecting a subset from an immutable cache, consider a compact row index
before recopying large payloads. Verify source identity, selected membership and
order, loader compatibility and representative payload equality before reuse.

For distributed startup with custom model code, initialize a shared dynamic
module cache once or serialize its first writes before workers import it.
Verify startup failures before allowing a retry loop to repeat indefinitely.

Choose precision for the calculation's numerical requirements. Higher precision
may help a small diagnostic or sensitive calculation, but is not a blanket
requirement for model training. Validate reduced precision or approximate kernels
against the reference and monitor stability, convergence and scientific outcomes.

Report parameter storage, training/inference time and peak device memory as
separate measurements. Sharing weights need not share representations or avoid
repeated forward passes. State whether independent members or samples run in
parallel or sequentially, and what each reported update includes. A factor-of-M
parameter reduction or smaller update count does not establish the same reduction
in runtime, total work or peak memory.

## Compare old and new meaningfully

Retain a runnable reference and freeze inputs, random states and configurations.
Define tolerances and acceptance criteria before inspecting differences. Check:

- Exact sample membership, identities, ordering, labels, masks and coordinates.
- Relevant numerical outputs, losses, gradients and parameter updates.
- A meaningful training segment when the change affects training, not only a
  forward pass or a single update. For an inference-only change, check
  representative inference and scoring without requiring retraining.
- Boundary conditions that apply: empty or tiny inputs, irregular sizes, missing
  values, disconnected structures, final partial batches, worker restarts and
  checkpoint reloads.
- End-to-end throughput, memory, setup cost and downstream score validity.

Require exact equality for discrete scientific semantics. Floating-point reduction
order may prevent bitwise equality; use justified tolerances and demonstrate that
differences do not change conclusions. If tolerances fail, investigate rather than
widening them until a test passes. Log the evidence that supports equivalence.

Do not silently change the simulation recipe, class target, observation process,
loss, context available to the model or inference rule under an optimization
label. If execution changes are insufficient, propose a distinct method variant
with explicit scientific tradeoffs and compare it fairly. Preserve reference
competitors' algorithms; isolate any required compatibility changes and verify them.

Committing several future output heads at once can reduce decoder queries, but
those labels share the same existing prefix. This can differ scientifically
from repeatedly querying the first head after every generated label. Treat it as
an explicit inference variant and measure accuracy as well as throughput. On an
accepted alternative decision, invalidate the incompatible forecast suffix and
reconstruct subsequent context consistently. Do not infer an elapsed-time speedup
equal to the number of heads without measurement.

## Integrate with a rollback path

Promote the optimized implementation only after its relevant checks pass. Keep
the previous implementation or revision available, record before/after evidence,
and test the representative full pipeline. Scale concurrency gradually using
measured capacity. Stop broadening tests when the risk is covered; resume useful
experiments. Report remaining scaling limits honestly instead of promising that
future workloads will never need optimization.
