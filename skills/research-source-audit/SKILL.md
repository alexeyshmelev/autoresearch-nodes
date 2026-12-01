---
name: research-source-audit
description: "Audit papers, supplements, datasets and released code to recover a reference method and identify discrepancies. Use before reproduction or when the validity of a scientific comparison is questioned."
---

# Research Source Audit

Recover the reference procedure from evidence. Do not replace an unresolved
detail with a plausible choice and later describe that choice as author supplied.

## Establish the sources

Identify the exact paper edition, supplement, data release, code revision,
configuration, model weights and evaluation scripts. Read the full relevant
paper and supplement, not just abstracts and tables. Follow references for data
and preprocessing when the primary paper delegates those details elsewhere.

Inventory the repository: source, notebooks, configuration, scripts, tests,
examples, data manifests, documentation and bundled results. Trace the actual
execution path from acquisition through scoring, including shell defaults and
notebook overrides. Distinguish downloaded, inventoried, inspected and executed.
If asked to review every file, account for every file: read text, inspect binary
metadata or structure appropriately, and record justified exclusions such as
generated dependencies. A filename scan is not a full code review.

## Build a source-to-procedure map

For each consequential choice, record the paper section, released code location
or data field that supports it, the planned behavior, and any disagreement:

- Population or cohort definition, sample selection and metadata joins.
- Data generation, observation noise, filtering and preprocessing.
- Splits, supervision, pretraining, fitting and model selection.
- Inference, output semantics, postprocessing and metric aggregation.

Distinguish author facts, directly derived facts, reconstructions and unknowns.
Paper and code can disagree: neither silently overrides the other. Name the
target precisely, such as the published protocol or a particular author release.
If historical artifacts are absent, inspect tags, release files, cited archives
and documented history before concluding that the detail cannot be recovered.

For record linkage, verify identifier transformations, uniqueness, one-to-many
matches, units and missingness. Report the denominator, exact matches, ambiguous
matches and unmatched records. Do not invent metadata, confuse date conventions,
or claim a join succeeded solely because its output has the expected row count.

## Resolve differences without changing the competitor

Keep upstream source immutable and versioned. Environment repair or a format
adapter is acceptable only when its semantic effect is understood and verified.
Do not change a reference loss, output classes, sampling, inference rule,
hyperparameters or postprocessing to make it easier to run or easier to beat.

If an upstream bug prevents execution, document it with a small reproducer.
Preserve the released version. A necessary correction belongs in an explicitly
labelled variant, with the scope authorized by the user; it is not an unqualified
score for the original method. Missing checkpoints may justify training from
scratch under a documented protocol, not claiming to have used pretrained weights.

Use a discrepancy table with: intended behavior, observed behavior, supporting
source, expected effect, resolution, remaining uncertainty and affected claims.
Separate missing information from an implementation mistake in our own pipeline.

## Deliver a bounded conclusion

State what is matched, what differs, what is blocked and which comparisons remain
valid. Use understandable consequences: a different training target changes
the learned task; a different observation process changes the data difficulty.
Avoid vague labels such as historical mismatch without defining what differs.

Absence from the files inspected is not proof that information was never
released. State the search coverage and stop once further retrieval has low
expected value. Choose a disclosed assumption for a new comparison when its
scientific effect is acceptable, or keep the affected claim unresolved when it
is not. Never claim exact reproduction from an incomplete source audit.

For an important paper whose mechanism would benefit from a visual walkthrough,
consider [Worked example slides](../worked-example-slides/SKILL.md). Choose this
optional explanation for its value to the current investigation. Ground the
trace in the audited sources, label invented teaching values and carry unresolved
details into the explanation. In an Autoresearch workspace, attach the editable
original and PDF companion to the existing paper or method card with its evidence.
