# Reconstruct a main-text paper from code and execution records

Use this workflow when the author has source, configurations, and recorded outputs
and must infer the completed study independently. Read the supplied artifacts as
evidence. Keep source and logs read-only. Use fresh local analysis scripts or
tables to assemble claims. The implementation gives possible behavior, the
configuration gives requested behavior, and completed runs give the evidence
for what was actually tested. A README or folder name helps locate evidence.

## Recover the study before drawing the outline

- Inventory source entry points, data preparation, training, application, metric
  calculation, parameter files, and recorded reports. Trace a representative
  complete run from data eligibility to a logged metric. Map human-facing
  condition names to the exact run directories and configuration fields. Record
  feature and cohort identities, target eligibility, exclusion rules, independent
  repetition counts, and selection versus test evidence. Look for legacy runs,
  partial repetitions, duplicate names, diagnostic configurations, or reused
  baseline arrays before grouping results.
- Reconstruct test availability from the evaluation unit. Specify which labels,
  features, objects, and edges are retained in each split and at the instant
  that a query is scored. Separate input selection, construction, fitting,
  epoch/model selection, and inference. Distinguish the intended protocol from
  implementation behavior if they differ. If a supervised target is treated as
  unknown for its prediction, establish what is masked, when, and how the
  displayed or derived features and loss are recomputed. Explain why independent
  queries can be scored against the same fitted reference when supported.
- Compile a private map of primary cohort, strictness or policy variants,
  controls that share their baseline, and generalization or simulation settings.
  Determine the scientific reason for each comparison from its varied and fixed
  quantities before deciding which results are central. Treat observed unknowns
  and deliberately hidden labels as distinct evidence. Treat a simulated graph
  as a controlled setting grounded in its calibration.
- For quantitative results, use complete sets of independent repetitions
  rather than reading off a figure or averaging subgroup averages. Match split
  IDs for before-and-after and significance comparisons. Keep mean, sample
  or population deviation, scope, model selection policy, and tested units
  visible in the analysis and apply the recorded convention consistently.
  Check exact shared endpoints, use validation for selection when supported,
  and disclose post hoc winner selection rather than implying it was
  prospective. Test that the manuscript values, generated data tables, and
  plot marks use the same records.
- Read complete configuration and results families before concluding a
  comparison is unavailable. If an exact value, citation, external precedent,
  affiliation, or cohort fact cannot be recovered from the allowed materials,
  leave it out or identify it in separate notes. The main text should say
  what the evidence supports directly. Never invent a citation or claim a
  broad priority from repository absence.

## Bind settings and summaries to the recorded run

For each important protocol qualification, check which executable and
configuration entry names the dataset or experiment, and whether the
per-run snapshot or a dated launch record connects it to the saved
outcomes. A shared launcher, reused folder name, or nearby study-specific
script can establish a possible configuration without certifying it for
other completed runs. Look for explicit statements of setting ownership
and a conflicting launcher target. When the executed setting cannot be
resolved, name the confirmed implementation difference and leave the
realized value open. Carry the same qualification into captions and the
discussion. Inspect setup and prediction behavior as separate claims.

Group linked empirical displays by the scientific question. A calibration
matrix and a response measured under that calibration can be neighboring
panels of one figure, with the caption giving their dependency. Show a
supplementary comparator in the main figure when it answers that figure's
question. Document omitted recorded series in the analysis trace whenever
the reader might otherwise infer that the comparison was unavailable.

When the fixed inputs contain both individual run scores and an authoritative
persisted summary of matched scores, recompute its mean and spread and
identify its normalization and aggregation order. Reuse that convention
for comparable displays in a reconstruction. If no convention was
recorded, choose one, name it and apply it throughout. Round each displayed
value directly from the unrounded number at its final precision. Keep the
original numerical precision for rankings, changes and ties.

## Check examples and displays against the same evidence boundary

Trace illustrative cases as carefully as reported measurements. For a
reference that persists from fitting to scoring, identify the composition
of that reference, what is temporarily hidden, and what enters during
evaluation. Show exact state changes in the figure and avoid shorthand
routes that imply a different sequence or allow another target's
information to enter. Calculate explanatory values from the illustrated
object. Use a separate audit note for values invented for illustration
and keep them distinct from observed results. In a full-paper build,
verify that the figure and caption cover the same scientific objects and
operations. Assign each panel an intended question in the outline. Check
its marks and terminology against that question in the final PDF. Verify
that any highlighted score agrees with both its displayed scale and the
object to which it belongs. Keep a direct, minimally detailed account of
the input restriction and its effect on independent replication when the
records establish that limit.

Derive the term for each representation or comparator from the active
behavior and use it consistently. State in the text what was fit, what
was held fixed, and what was measured. Start with the experiment needed
to establish the central claim. Give an alternative policy its own
question, comparator and conclusion. Keep raw-data provenance,
counts and model implementation details with the evidence when they
would interrupt this sequence. Bring the necessary assumption or
qualification back where it changes interpretation.

## Decide what each comparison holds fixed

If a propagation sweep records a recommended configuration selected by
mean validation performance across splits for each graph condition, plot
that recommended series. Use per-split tuning as a distinct sensitivity
analysis. A fixed default is a different benchmark and is primary only
when the design deliberately holds hyperparameters fixed or no primary
selection is recorded. Report these choices separately from fixed
labeled-only guides. Inventory unplotted clustering or partitioning
comparators too. If one serves as a guide because it leads its classical
family, explain that empirical selection in Results. In Discussion,
explain why a cluster without labeled reference members yields no
majority-vote class and how that affects comparison scope.

For graph augmentation, classify every completed run on two separate
axes: how eligibility for a known label is defined and how additional
nodes or edges are retained. When both a permissive and a stringent label
rule have a common sweep that retains unknowns connected to known cases,
use those two matched sweeps in the main comparison. A second retention
policy under only one rule is an ablation. Keep it in a brief additional
results passage. Apply the same factorization to the reference/table
scope and to the row and legend labels.

In a regional ranking based on the tested model space, if a feed-forward
family has a completed depth/width search, select its best complete
member within each cohort on its standard tabular feature representation.
Exclude richer graph-feature variants from the fixed tabular comparison
when the raw records distinguish them as separate feature families. Use
the same winner-selection rule for every cohort, and use fixed protocols
for methods evaluated under only one configuration. When reporting how
the best attainable score changes over each cohort's support sweep,
compute the complete per-cohort, per-condition winning model rather than
reusing one architecture from the primary graph.

In a calibration figure, distinguish a curve chosen for visual comparison
with observed values from the distribution actually sampled by the
simulator. Reconstruct exact location and scale parameters from the
correct source and check the implied expectation before making a
preserved-moments claim.

Before calling an evidence table complete, verify every distinct method
role and intervention family.

- A graph vote or relational classifier evaluated only on the labeled
  graph and a propagation method evaluated as unknowns are added answer
  different questions. Keep both when the records support them. Keep the
  relational vote as an invariant reference guide alongside fixed linear
  and feed-forward comparators. Carry all four benchmark roles through
  the figure, caption and results prose.
- To reconstruct an exploratory paired comparison of full augmentation
  with a labeled-only baseline, cross the trained feature representations
  with the available augmentation policies under the primary labeling
  rule, and pair each with its own restricted baseline by split identity.
  Do not substitute cross-feature contrasts or a second labeling rule.
  Unless documented otherwise, use a two-sided exact Wilcoxon signed-rank
  test where ties and assumptions permit and Bonferroni adjustment over
  this comparison family. State the adjustment and qualification that
  resampled partitions share the evaluation cohort.
- For a cross-cohort support intervention, look for the matching perturbation
  in every supporting cohort. Summarize the common change and give exceptions
  alongside it. An experiment limited to the main cohort cannot establish
  cross-cohort behavior. Verify that the named intervention is the one
  changed by its run configuration.
- Generate rounded prose results directly from the unrounded summaries
  behind the plot. Check the abstract and results against those rendered
  values. Distinguish the implementation's actual branch, availability
  and training effects from intended or illustrative behavior.

Before drafting or plotting, write a small evidence table from the inventory.
For every primary series or bar, enter its scientific role, record family,
exact configuration or winner-selection rule, allowable inputs, repetition IDs,
and uncertainty convention. Give every planned figure a data series list,
including baseline-only marks. Use this table to cross-check the prose,
captions, and plot data. Resolve these common ambiguities in that table.

- Read archived tabular logs as well as live nested run files. Group by the
  experiment, cohort, configuration, feature representation, and split ID.
  When live results are sparse and an archive completes the same family, check
  overlapping values and use the complete recorded family. An incomplete run
  directory is insufficient grounds to replace the family's comparator with
  a different method. Keep a standard linear learner, a feed-forward baseline,
  and the relevant graph-only baseline visible when each tests a separate
  capability and its evidence exists.
- A primary intervention sweep usually holds the trained architecture and
  comparison settings fixed. An independent-cohort ranking usually compares
  the best complete tested configuration of each proposed feature family
  within that cohort when a full cohort-specific grid is available. Search that
  grid for each feature family, including architecture and training variants.
  Treat baseline configurations as their recorded protocols. Keep the simple
  feed-forward and linear methods alongside an applicable graph baseline.
  Identify the metric and evaluation partitions used for any retrospective
  selection. A ranking within one architecture answers a separate question.
- When a graph baseline has a sweep of tuning policies in the same log, examine
  the fixed production or default variant and the aggregate or per-split
  tuned variants separately. Use the established fixed protocol with fixed
  comparators in the primary plot when the logs and code support it. Report
  alternate selection as a check if it changes interpretation. Keep the
  methods in the legend and the quantified text matched to the plotted policy.
- Check the complete results inventory for secondary axes such as label
  strictness, eligibility or threshold changes, alternative edge selection,
  added representations, artificial hiding of labels, and reduced support
  or connectivity. Group the meaningful recorded checks in one or two
  main-text results paragraphs, even when their full tables are out of scope.
  If raw files support a related simulation but not an empirical experiment,
  attribute the numbers only to the simulation.
- When full settings share logged split IDs and comparisons are paired by
  design, give consistency across repetitions. Recover a justified exploratory
  paired test when its family and repetition unit are recoverable. Keep any
  adjustment and shared-cohort limitation beside the result. Check the actual
  reduction of optimization objectives before attributing an effect to a
  parameter that may cancel under the implemented reduction.

## Allocate space by the study's main question

Pair the evidence plan with [Scientific exposition](../../research-writing-style/references/scientific-exposition.md).
Draft the explanatory paragraphs as paragraphs, keeping the scientific
setup from turning into an inventory of records or benchmark settings.
Give complete secondary comparisons a brief separate passage in Results.

Before writing, annotate the planned section boundaries with the concepts
the introduction must bring into view. Typical boundaries distinguish the
scientific task and comparable outputs, the source and scale of the
evidence, the access conditions at deployment, and the proposed method
and study design. Use the main study's exact cohort definition where
recoverable and keep different geographical and sampling scopes separate.
If some records have an explicit unknown category, distinguish required
record slots from known values. Give the rationale and limits of a
proxy-based target when the evidence permits.

In an applied methods paper, use a compact abstract and the venue's standard
main divisions. Open the introduction with the applied task and what makes a
specific distinction difficult. Explain the evidence unit before the learning
gap, then bring the problem, method, and empirical contribution together in
the closing introduction paragraph. Follow with a method roadmap, the reference
construction and the scientific meaning of its objects, the rule or policy
variants, a separate calibration and simulator subsection when this construction
has its own parameters, the feature representations, the reference graph and
partition, and model training. Keep the simulator with construction when its
inputs are recovered from an empirical graph. Give the weighted representation
and each compact feature definition enough notation to support the rest of the
method. State which records can be unknown and which graph elements stay
available to a held-out target. Keep verified design caveats beside their
affected procedure, then explain the one-case evaluation without conflating the
absence of a label with the absence of the object or its relationships. A method diagram belongs
where the reader first needs the complete route.

Open Results with the empirical comparison that directly tests the main
contribution. Establish the labeled or otherwise restricted baseline before
presenting gains from additional reference structure. If the setup includes
parallel eligibility rules and a subgroup outcome, explain the strongest
aggregate result, identify the subgroup driving it, then report the behavior
of the other rule with its exceptions. Put a separate simulation comparison
after the observed-data result, and independent cohorts after that when those
experiments support generality. In each group, pair an aggregate finding and
its comparator, give only the endpoints or departures that determine the
interpretation, and let plots carry the remaining measured settings. Summarize
supporting checks only when they bear on the main conclusion and are supported.
For a main-only request, include no appendix and avoid references to missing
displays or sections.

Close by connecting the measured improvement to the operation that can use
the extra evidence, qualifying it where a comparison changes the available
sample or definition of labels. Separate what the target labels encode from
what can be inferred about their correctness. Give the most relevant limits
on transfer, selection, and replication where they affect a claim. Keep a
short trace of claims, exact configurations, and missing evidence beside the
paper so it can be audited without embedding run names in manuscript prose.

## Place controlled and secondary comparisons in readable order

Introduce the edge or relation first through its scientific meaning and
formula. Then explain how cases qualify for labels and which eligibility or
filtering operations change the prepared graph. Give the deployment constraint
a separate paragraph before writing formulas for individual feature
representations. Keep implementation settings together in a later fitting
paragraph and reserve run flags and cancellations for evidence notes except
where they change interpretation.

Place the main result before unplotted sensitivity analyses. Give an observed
trend, subgroup interpretation and paired check room to develop before
moving to the stricter or alternate supervision condition. Around any
simulation figure, give each intervention its own paragraph explaining the
condition, finding and coverage qualification. Follow the supporting cohort
results with a short sensitivity subsection. Distinguish real reference
reduction from label masking and probability perturbation. Check distinct
run families for each reported ablation and trace the primary result and
both directions of a secondary change from their actual comparisons.

## Audit the main-text level of detail

- Define the available record types and range of availability, then explain
  which records the stricter and looser eligibility criteria use and how
  they interpret unknown and disagreeing entries. State what is known about
  the evaluated population separately from what an operational proxy labels.
- Explain which nodes, edges and reference features remain fixed during
  query insertion, and which parts are recomputed. For a concatenated
  feature vector, state the implemented block and index order. Keep
  training isolates and unscorable evaluation queries distinct.
- Summarize the actual architecture or model grid before naming the
  selected setup, then give the settings that change the interpretation.
  If archived configurations show different target budgets or objectives,
  report both saved settings and distinguish them from realized behavior.
  Explain any baseline that cannot assign a class without labeled examples.
- In Results, state the main score and its split dispersion together.
  Mention the aggregate subgroup pattern, including the least resolved
  group if supported. For ancillary comparisons report branches with
  opposite trends and any interior reversal that changes the endpoint
  interpretation. State which records support a prepared-file comparison
  when feature activation is uncertain at execution.

## Verify the reader's path in the assembled paper

Use consistent margins, text measure and type hierarchy. Keep line and
paragraph spacing calm and legible. Put a figure near the first substantive
discussion of its subject, and keep its caption attached. Choose a
placement that preserves the reading order rather than leaving a large
unintended void. Fit the intended figure as a whole before reducing its
annotations. Ensure the next paragraph opens where the previous one leaves
the reader. Use separate short technical paragraphs rather than a crowded
block when each explains a different scientific action. Preserve the
operational units, thresholds and comparisons while revising layout or prose.

Plan an actual window for each float. Put the first figure callout before the
float and give readers only the paragraph they need to interpret it before
the display. Continue the detailed results afterward. Place a float barrier
after the figure-bearing passage when later figures or sections would otherwise
overtake it. Keep the first full paragraph with its heading where possible.
In LaTeX a small `needspace` check at this particular boundary is preferable
to blank lines or repeated hard page breaks. Reinspect the rendered page
after changing these constraints, especially around a full-width figure.
A stable gap, clear heading and attached caption matter more than fitting
a fixed number of pages.

## Render a plain scientific preprint when a venue is unspecified

Use a one-column 11-point serif manuscript. A LaTeX amsart layout with
letter paper, approximately 0.85-inch top and side margins, and a
0.90-inch bottom margin is suitable for this profile. Use automatic
numbered sections and modest run-in lower headings, a centered title
in plain black, justified body paragraphs, and conventional serif figure
captions. Put figure contents nearly full text width with space above
and below. Keep a figure beside its first substantive interpretation and
check the actual float flow. In a review draft, use discreet marginal line
numbers and simple page numbers. Omit a byline or citations that cannot be
verified from the allowed evidence and record the omission in the trace.
Avoid manual page breaks that force an unrelated passage away from its
figure. Keep the full core scientific argument even when the manuscript
is shorter than a published version with a bibliography and appendix.
