# Reviewer responses

Use for rebuttal drafts, replies to reviewers and revisions to those replies.
Recover the correct review round, exact concerns, current paper and verified
results before drafting. Follow the current user request and venue limits.

## Make the answer easy to find

Write a separate response for each reviewer. A brief thanks is enough. Follow it
with a short account of what was tested and the main finding, without inflated
acknowledgments or generic praise. Address concerns directly with wording such
as "You asked whether..." and "We tested...". Note overlapping concerns where
useful, while leaving each response understandable on its own.

For each concern, connect the reason for the experiment, its scope, the result
and the answer that follows. Describe scope through dataset and model names,
depth ranges, hyperparameter values, the grid structure and selection rule.
Do not use totals of training runs, validation runs or grid combinations as a
substitute for scientific scope. Retain such accounting in internal evidence
unless it is necessary to answer a question about computational cost.

Explain complex methods through concrete information flow. Name the objects and
representations, where a transformation or loss acts, and what it changes.
For pair-based objectives, state which pairs are aligned or separated. Do not
call a loss a diversity mechanism merely because it is contrastive. Identify
shared and member-specific quantities and where auxiliary gradients go.

End each concern with a direct answer that does not exceed the evidence.
Choose labels and visual separators according to the current project's writing
preferences and the venue's submission form.

## Prefer small comparison tables

Use a table when a repeated list of example scores would be harder to compare.
Cover every requested model, including weaker backbones and negative results,
with one row per model and only the method columns needed for that concern.
Use separate compact tables for tuning, transfer and cost instead of a wide
cross-product of every experiment and diagnostic. Do not repeat the same large
table across multiple reviewer responses. A brief explanation or an appropriate
cross-reference can carry the shared evidence.

Show selected depth separately from the score. If several depth choices must
share one column, state their method order and keep that order fixed. "Best"
means selected by the declared validation rule, not the largest test score.

State whether values are means over splits or seeds and name the metric and
its scale. A compact table can show means only when its purpose is comparison
and variability remains available in the accompanying evidence. Include SD or
intervals when they affect interpretation. Never mix validation and test scores,
different populations or different aggregation rules without clear labels.

Compare the updated method with its earlier reported score where applicable,
as well as the fresh competing method. Identify the earlier reference and show
a gain or loss when it helps answer the concern. Describe changes in selection,
stopping or data scope so the difference is not misattributed to one intervention.

If highlighting the strongest eligible values, state the direction and tie convention,
including ties at displayed precision. Historical reference values need not
compete with current alternatives for highlighting. Boldface does not establish
significance, and a small positive mean difference is not proof of superiority.
Calculate differences before rounding.

## Explain the path without hiding failures

Show why an initial result led to a modification, what changed and whether the
modification helped. Keep plain-method results visible next to extensions.
If a normalization change or auxiliary objective goes beyond the core method,
name it as an extension. Report its transfer to other backbones or tasks when
tested, including cases where it hurts. Do not credit the core method with an
extension's result or imply that an untested transfer has been completed.

Final comparisons use all splits or seeds required by their stated evaluation
scope. A subset can justify an exploratory decision, but must be labeled as such.
Use [fair benchmarks](../../research-fair-benchmarks/SKILL.md) for selection roles,
compatible reuse of saved checkpoints and the distinction between a final score
and a post-hoc maximum.

For an internal prototype, clearly label a proposed follow-up as an unexecuted
author note and place it next to
the concern it would address. Explain the evidence gap and what the experiment
would resolve. Do not launch it merely because the draft recommends it. Remove
internal notes from a submission-ready version, while retaining material
scientific limitations in the response.

When asked to retype or revise responses in chat, show them in chat. Files can
supplement the answer but cannot replace it. For a targeted revision, change the
requested passages and necessary consistency fixes, then preserve the remaining
accepted text. Compress repetition rather than removing the numerical evidence
needed to answer the reviewer.
