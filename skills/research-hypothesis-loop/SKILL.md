---
name: research-hypothesis-loop
description: "Develop and test research ideas through falsifiable hypotheses, novelty checks and staged experiments. Use when improving a method, investigating disappointing results or deciding which research direction merits further work."
---

# Research Hypothesis Loop

Optimize for information and practical scientific value. Do not confuse a larger
architecture, a new name, or a familiar combination of components with a novel
contribution.

## Diagnose before redesigning

When performance changes unexpectedly, first check whether the comparison is
valid: same data, splits, targets, metric, observation quality, training budget,
checkpoint selection and evaluation code. Check for leakage, alignment errors,
broken gradients, insufficient updates and changes introduced by optimization.

Use learning curves and representative failures to distinguish undertraining,
optimization failure, overfitting, distribution shift and model limitations.
Do not discard a sound design because a smoke test underperformed. Do not keep
polishing a structurally inadequate method because it took time to build.

## State a testable mechanism

For each candidate record: problem, proposed mechanism, predicted observable
effect, closest prior work, minimum decisive experiment, success criterion,
resource budget and condition for stopping or revising it.

Connect the design to domain structure. For structured or sequential data, make
clear which entities persist, which relations change, what information crosses
boundaries and what invariance or symmetry the method should respect. Consider
local windows, hierarchy, shared computation or approximations only when they
address a measured or argued limitation. Do not alter the benchmark generator
to make a new model convenient.

Derive the computational and statistical implications: what is retained or lost,
where approximation enters, how error is controlled, and how complexity scales.
Compare with a simpler mechanism that could explain the same improvement.
An efficiency contribution can be valuable without claiming an accuracy gain.

When an initial failure motivates a normalization change, auxiliary objective or
other extension, preserve the plain-method result and explain the proposed
failure mechanism. Compare the extension with the original method and relevant
simple alternatives. Where useful and authorized, transfer the change to other
backbones or tasks to test whether it helps generally. Name changes beyond the
core method explicitly and retain negative transfer. Do not attribute an
extension's improvement to the unchanged core method.

For detectors of rare events feeding a branching search, evaluate consequences
for the complete generator as well as classifier scores. Many correlated false
positives can cause combinatorial growth despite high nucleotide accuracy.
Inspect precision, recall, false positives per meaningful input unit, candidate
counts, recovery and compute cost. Compare with a classifier that always predicts
the most frequent class.
Test thresholds, temporal rechecks or search budgets on development/calibration
data. Define whether a budget applies per input, chunk, depth or live path, how
deduplication affects it, and whether a base prediction is always retained.

## Check novelty as the idea changes

Read the closest methods in enough detail to compare their operators, information
flow, objective, assumptions and complexity. Use a compact comparison table to
separate borrowed components from the proposed contribution. Track searches and
unresolved prior-art questions; absence from a quick search is not proof of novelty.

If the idea is established, use it as a baseline or ingredient and revise the
claim. A combination needs a reason it solves a particular problem and evidence
for that reason. Do not manufacture novelty by renaming standard layers.

## Use staged evidence

1. **Correctness:** small tests establish interfaces, invariants and gradients
   where relevant. Stop when the required checks pass.
2. **Development:** meaningful fitting or analysis on a representative subset
   tests the mechanism. Track learning progress and compare to a sound baseline.
3. **Confirmation:** freeze the candidate and protocol, scale to the intended
   setting, assess uncertainty and evaluate untouched test data.
4. **Application:** test practical utility, domain limitations and generalization
   on relevant external data when available and authorized.

Choose the next step from evidence; these are evidence levels, not a requirement
to run every level for every exploratory idea. A few optimization steps remain
a technical check regardless of their score. Using test outcomes to adapt methods,
selection or selective reporting turns that evaluation into development evidence.
Reserve an untouched evaluation for a subsequent confirmation claim. Repeating
fixed-protocol scoring or auditing without adaptation does not itself create
selection leakage.

Run independent, well-motivated candidates concurrently when resources permit.
Prefer a few informative contrasts over an unexplained parameter sweep. Give
ablations conceptual names and test mechanisms; do not publish every discarded
implementation as a main result.

## Close the loop

Record outcome, uncertainty, explanation, next action and evidence reference.
Keep unsuccessful and inconclusive experiments. Revisit a closed hypothesis only
when a new dataset, diagnosis, assumption or implementation change could alter
the conclusion; say what changed. Preserve the previous working model and scores
before replacement. Stop optimizing a metric when broader validation or a more
important unresolved question has greater scientific value.
