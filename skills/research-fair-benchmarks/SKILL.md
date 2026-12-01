---
name: research-fair-benchmarks
description: "Design and verify scientific comparisons with compatible data, training, inference and scoring. Use for benchmark preparation, paper reproduction or investigating suspicious differences in reported performance."
---

# Fair Research Benchmarks

A fair comparison evaluates a defined scientific task under disclosed access to
information and resources. Identical file formats are not required; compatible
tasks, test cases and scoring are.

## Define the claim before the jobs

Distinguish three aims:

- **Reproduce a published result:** recover the paper's data, procedure and
  statistical evaluation closely enough to test that published claim.
- **Run a new fair comparison:** apply methods correctly to the same newly
  generated or selected cases, using a specified reference recipe when relevant.
- **Test a controlled variant:** change one assumption to investigate its effect.

New seeds are normally acceptable for a new simulation comparison. They do not
excuse changes in the sampling population, observation process or training task.
A matched recipe can support a fair comparison without guaranteeing the exact
numbers of a published table. Keep published numbers separate from rerun results.

## Freeze a comparison contract

Record the scientific target and unit of analysis; data provenance and generation
parameters; reference or auxiliary information; split rules; train/validation/test
roles; model selection; inference and postprocessing; metrics, directions and
uncertainty estimates. Choose these before inspecting final test outcomes.

Use independent subjects, studies, simulations or other scientifically meaningful
units for splitting. Closely related windows, repeated measurements, shared
ancestors, augmented copies or neighboring records can leak across naive splits.
Fit normalization, feature selection and tuning only on the allowed data. Record
any intended transductive access rather than treating it as an accidental exception.

Audit access to information, not just dataset filenames. A method receiving
ground-truth structure, labels, future context or extra references has an
advantage over one receiving noisy inferred observations. Either match the access
or separate the experiment and describe what each method is allowed to know.

Separate gradient training, validation with teacher forcing, generation from
predicted prefixes, calibration and final scoring. Trace the executed path
rather than assuming a
shared validation name implies shared conditioning. Report earlier use of an
evaluation cohort for neural checkpoint selection even when a new downstream
detector was fitted on different records.

Reference annotations may supply training targets, evaluation labels or declared
input spans without being permitted to choose internal candidates during
generation. Audit each use separately. A detector trained at annotated positions
is not automatically valid at every predicted position. If a run violates the
information contract, stop its claim of validity, preserve the invalid evidence
separately and correct the protocol before accepting replacement results.

## Preserve each method's scientific meaning

For simulations calibrated from observations, verify the generated data rather
than inferring a match from an unchanged probability multiplier or matched
means. Compare population sizes, edge opportunities and counts, class-specific
degree distributions, dispersion, tails, weights, thresholds and observation
rules. Matching a block-probability matrix can still erase individual degree
heterogeneity and correlations, making classification much easier. Keep the
assumed hidden-class proportions separate from measured unlabeled information.

Recover the estimator's actual denominator and conditioning convention before
comparing it with descriptive probabilities; a difference is not permission to
change the established estimator. Distinguish a faithful observation model from
a controlled synthetic model using empirical parameters. Unusually high scores
warrant checking generation, information access and scoring. A distributional
discrepancy is a plausible explanation, not proof of its causal effect without
a controlled comparison. Preserve existing jobs and evidence while auditing;
protocol changes and replacement runs need their own task authorization.

Run reference methods from their author code using supported preprocessing,
training and inference. Different internal representations may be necessary.
Validate adapters on sample identity, ordering, coordinates, units, label meaning,
missing values and output alignment. Use common evaluable cases and report any
coverage difference; never silently drop difficult cases for one method.

Preserve native output semantics when adapting structured predictors. A
deterministic run may return a set of structures; do not discard members to
manufacture a single-output baseline. Distinguish sampling draws, overlap-track
limits and budgets of distinct candidates. Inspect option semantics, retain raw
outputs and report actual candidate counts. Native file order need not rank
confidence across structures; disclose any adapter-defined ranking before
comparing candidate budgets.

When native predictions contain several structural features, evaluate each
requested feature directly and deduplicate at that feature's identity. Collapsing
transcripts by exon chain can erase distinct CDS alternatives. If feature-specific
candidate pools differ, state their ranking, deduplication and budgets explicitly.

Separate a model's declared output capability from demonstrated subgroup
recovery. An enabled noncoding state, for example, does not establish a dedicated
sequence-only noncoding model. State the options and auxiliary evidence actually
used, and distinguish evaluated zero recovery from excluded or missing cases.

Recover each checkpoint's actual context limits, output heads, label order and
inference settings. Record whether context counts tokens or physical sequence
units, how long inputs are chunked and stitched, and where state resets. For
reverse-complement or other symmetric augmentation, specify the complete
transform, chunking, coordinate restoration and averaging stage. Averaging
embeddings, probabilities and complete generated outputs are distinct methods.

Treat a learned downstream detector and its feature transforms as bound to the
checkpoint and feature semantics used for fitting. Equal feature dimensions do
not establish transfer across independently trained hidden representations or
different forecast horizons. For a matched pipeline comparison, regenerate
checkpoint-specific features and refit on the same allowed splits. A frozen
detector transfer experiment answers a separate question. Define missing
lookahead features explicitly when a single-output model cannot supply them.

When reusing a trained backbone, verify its tensors after loading through the
actual downstream model builder and account explicitly for omitted task heads.
State dictionaries also contain buffers, including integers. Preserve each
tensor's original dtype and values rather than assuming every entry is a
floating-point parameter.

When a comparison controls context, match the actual physical span and chunk
boundaries, including final partial chunks, rather than matching token counts
across different tokenizers. If methods instead retain different trained context
limits, describe that condition explicitly. State which output heads are scored.

Explicitly check the training targets against the scored targets. Training a
finer classifier and merging its predictions is a different experiment from
training directly on the coarse classes. Treat the two separately unless the
reference protocol prescribes that mapping. Apply the same discipline to losses,
calibration, smoothing, thresholds and filtering after prediction.

Use the reference selection protocol or a declared, defensible tuning budget.
Do not weaken a competitor through unsupported defaults or train ours much
longer while claiming equal resources. Equal resources and author-recommended
settings answer different questions; report which design is used. Do not force
equal epochs when methods have different learning procedures.

## Validate once, then run representative work

Before expensive runs, exercise acquisition, preprocessing, fitting, checkpoint
reload, inference and scoring on a small case. Check metric edge cases and a
simple sanity baseline. A smoke test proves the pipeline runs, not that a model
has learned or that the benchmark is complete.

Use enough training to assess convergence or a justified budget. Validate on a
representative scale before a long campaign, including realistic preprocessing
and memory demand. Preserve compatible earlier results; rerun only results
invalidated by a material protocol or implementation change.

## Score and interpret

Produce paired results on the same test cases, with overall and relevant group
metrics, coverage, uncertainty and meaningful failure analyses. Repeated seeds
belong in confirmation when variability matters, not as a substitute for fixing
a broken development experiment. Estimate uncertainty over independent units,
not millions of correlated observations treated as independent samples.

Match the reported evaluation to its declared scope. A pilot can use a subset of
splits to select a rule, while a final table may require all planned splits.
Do not silently retain only the later subset in that final table. Validation
use on early splits does not by itself prohibit evaluating their test portions
under the frozen configuration. Verify that test labels did not select that
configuration and disclose the roles. Preserve a genuinely separate confirmation
set when the protocol requires one. Reuse compatible checkpoints for missing
scoring rather than retraining solely to complete a table. Distinguish repeated
seeds on one fixed split from evaluations on different data splits, and variation
over masks of one graph from evidence over independent graphs.

Select checkpoints, depths and architectures with the declared validation rule.
Keep the largest observed test mean separate from the result of that selection
procedure. A before/after comparison that changes tuning, depth selection and
stopping reports the effect of the updated setup as a whole. It does not isolate
the effect of learning rate, initialization or another single change.

For a before/after protocol audit, separate validation computation frequency,
eligible checkpoint-selection steps, the patience counter and its reset rule,
minimum training duration, caps and random-seed assignments. A restriction on
checkpoint selection does not necessarily reduce validation computation.
Compare recorded fit configurations and the trainer with protocol prose before
claiming that only one setting changed. Distinguish the original paper, an
earlier experimental campaign and a revised campaign explicitly.

For a compute-budget comparison, state what is charged, including all independent
ensemble members, and whether setup, validation, I/O and stopped training are
included. Distinguish a live resource cutoff from a retrospective replay using
measured costs. Keep convergence-cap flags visible. A fit finishing its allocated
updates is not evidence that it converged.

Verify the metric formula and aggregation: denominator, weighting, class averaging,
excluded labels, missing predictions and whether scores are pooled or averaged
over independent units. Matching metric names alone does not establish matching
scoring. Predefine primary comparisons and handle multiple searches or comparisons
when they affect the strength of a confirmatory claim.

For structured outputs, verify the exact matching rule. When exact gene
reconstruction accepts any annotated isoform, require a complete qualifying
exon chain, not partial overlap or matching only a designated representative.
Distinguish this
from isoform recall and from scores combined across other target classes.
Published absolute counts from another cohort do not share a new denominator
merely because the metric name matches.

Report checkpoint metrics under a specified validation protocol. Independent
maxima of several log curves need not belong to one saved model. Label a plot
of best values per metric accordingly, with the relevant steps and modes.
Resumed logs mixing teacher forcing and free generation do not define one
homogeneous validation series, even when the owner wants them displayed together.

Real data without trustworthy labels supports application, consistency or
external-validation analyses; it does not provide measured prediction accuracy.
Do not infer correctness from attractive projections or plots. Explain each
diagnostic visualization's question before copying a figure type from a paper.

Report ties, failures and inferior results. A best observed mean is not a
statistically established advantage, and one benchmark does not prove universal
leadership. Mark missing protocol details next to the claims they limit.
