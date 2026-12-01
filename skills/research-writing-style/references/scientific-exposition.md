# Scientific exposition from implementation evidence

A reader should be able to read the paper as a scientific argument and learn
the method in its natural order. Treat the implementation and run records as
evidence for that argument. Keep the audit trail in the evidence note.

## Build a full main paper

Use this profile when the user wants a full applied methods paper with
several related experiments and sufficient evidence. Size each section to the explanations it owes the reader and use the
requested venue or reference to gauge its pace. Check the paragraph map
for missing explanations before adding settings. An experiment with a
longer chain of evidence may need more room for methods or uncertainty.
An explanatory gap calls for the missing evidence or mechanism, without
repeated results or an inflated scope claim.

A calm reading rhythm gives each conceptual paragraph a distinct question
and a few sentences that advance it. The first sentence names the scientific
object or process. Use a familiar verb and ordinary words for the action.
Let the second or third sentence introduce a technical term once the reader
has its referent. Keep exact configurations and run names out of those
sentences. Keep the abstract at the level of the problem, representation,
evaluation design and central qualitative finding when the manuscript has
no quantitative-abstract requirement. Numerical comparisons belong in
Results with their designs and reference conditions.

## Set the pace before writing

Plan a full paragraph for each reader question. Write a coherent first
sentence about the scientific thing the paragraph explains, then spend
several sentences on the explanation. Repeat the same concrete term where a
synonym would change the referent. After the explanation, carry forward the
object, question, or constraint that makes the next paragraph necessary.
Additional transitions are rarely needed. Use “we” where the authors make a
choice, introduce a method, or describe a test. Use the method, population, or
measured result as the subject where it acts. Put the qualifier with the
statement it qualifies.

The introduction of an applied methods paper can use four developed
paragraphs in this order.

1. Start with the scientific task in ordinary language. Explain how nearby
   formulations differ in what their outputs represent, and then narrow to
   the difficult case here. Give a concrete reason why closely related
   alternatives are hard to distinguish before introducing the method.
2. Explain the measurement. Define its unit or object, explain the physical
   or scientific reason it carries information, then show how observations
   become the objects and relations the method uses. Keep a short, sound
   explanation of this chain even if named antecedents cannot be cited.
3. Introduce the method family by stating what evidence it can use. Then
   explain the deployment restriction through the chronology of an ordinary
   prediction. State what is available during fitting, what arrives later,
   which parts of the reference remain fixed, and why this differs from tools
   that have every target present during fitting.
4. Introduce the proposed method in the authors' voice. Tie its design to the
   established restriction, name what the comparisons test, and explain
   what happens to one target before the next is considered. Save detailed
   score endpoints, optimizer settings and comparator mechanics for their
   own paragraphs.

Use the [abstract structure](../SKILL.md#build-the-abstract-from-the-core-idea)
for the standalone opening. Make the method's core idea recoverable from
the allowed evidence and explain how it solves the specific problem.
State the main finding in words by default. Name the scope needed to
interpret it and keep numerical comparisons in Results.

## Review paragraph size and vocabulary

For a full-length main paper with substantive evidence, give each main
introduction passage room to develop one idea. About 90–130 words per
paragraph is a useful check on the initial plan. A shorter paragraph is
appropriate when it completes its job. Longer technical text belongs where
its details explain a choice. In the measurement passage, explain what
process affects the size, persistence or range of the measured signal
before saying how to aggregate it. Develop this physical explanation in
connected prose. A list of downstream methods cannot perform that job. Distinguish ordinary scientific knowledge
from claims about this cohort or the history of the literature.

Use the established methodological distinction and define it at the point
where a new case enters the problem. Explain how having all inputs present
during fitting differs from receiving each case later. Use the formal terms
the field recognizes once their meaning is clear. Preserve the manuscript's
scientific vocabulary through Methods, Results, captions, and legends. In
particular, keep standard family and architecture names in the main paper.
A configuration string, suffix or capitalization convention belongs in
the evidence note unless a reader needs it to distinguish procedures.

Give the main Discussion an actual sequence of paragraphs. Open with the
empirical finding and the design that makes it meaningful. Explain the
information path in a paragraph of its own. Next discuss what the proxy
label measures, what alternative sources of information change, and why
the boundaries on comparators matter. Use a distinct limitations paragraph
when the cohort or available data affects independent replication. Make the
last paragraph return to the boundary of the scientific output and a
concrete extension where warranted.

## Explain the method and findings in the author's order

The Methods opening identifies the target of prediction, explains the main
dataset's role, and introduces supporting cohorts by the question they answer.
Let the overview figure carry the broad route. In the following subsections,
give the data and labeling logic before graph variants, the representation
problem before the two feature definitions, and the evaluation design before
the training details that implement it. The first time a quantity or term
appears, name what it represents and when it matters. Place symbols,
equations, and exact settings after readers know the operation.

Use the original task and evidence in the results. Open the main comparison
with the strongest supported result and its setting. Explain the trend and
its baseline in the next passage. At class level, explain which classes
drive it, which remain hard to resolve, and how the secondary labeling
rule changes the pattern. Distinguish the simulation's question from the
observed comparison. Give supporting cohorts their own question, and
describe robustness and follow-up contrasts in a short separate section.
Recover each useful ablation from the evidence inventory, including
direction reversals and both branches of a comparison where available.
Move explanatory paragraphs only after their predecessors establish the
necessary terms. Keep a small difference in proportion to its size.

Discussion paragraphs progress from the main result to its mechanism, then
to what the target labels establish, how the choices of evidence and
comparator restrict interpretation, and a concrete extension or unresolved
question. Explain why unlabeled or partially observed units might help
where the mechanism supports it. Avoid attributing a measured effect to
one knob when run configurations change other conditions as well.

## Keep the reader close to the scientific object

Use terminology that someone in the field would recognize in a figure,
caption or published Methods. Prefer a short established name to a new
synonym for each panel. Use exact scientific scope for cohorts and
interventions. Abbreviate a method or population name only after readers
can recover its unique identity. A broader geographic or experimental term
changes the claim. Prefer the field's full name for a recognizable
representation or comparator in prose, and use its established short name
in compact labels. A code alias belongs in the evidence trace when it
would sound like a different method in the paper. Distinguish scientific and computational views of
the same thing explicitly, then use both consistently. Keep the same
denominator, scope and output when the text picks up a figure's finding.
Avoid packing run classifications or internal vocabulary into the opening
sentence of a paragraph. Say what is measured, added, hidden, or
predicted, and then give the exact qualifier.

Read the main method as a worked example. Each important transition should
have a complete sentence naming the object and the action performed on it.
Explain why a feature or representation needs to be constructed before
listing its contents. Keep this rationale with the feature definitions,
so the definitions do not read like unrelated alternatives. Connect nearby
steps with their shared object or a causal, temporal or conditional link.
Start a new paragraph when the scientific question changes.

In Results, give the comparison design and restrict the finding to its
tested conditions. Keep the main test distinct from an ablation that
changes the eligible data or protocol. Give each secondary comparison a
question and an interpretable finding. When two settings differ only
slightly, give the values at the same resolution and describe the size
plainly. Place run inventories and implementation details in the evidence
note when they are unnecessary to interpret the result.

## Final editing pass

Read the abstract and introductory paragraphs aloud before polishing phrases.
Ask whether the reader learns the scientific context before seeing a dataset,
algorithm setting, or numerical result. Follow one passage from established
concept through new detail to consequence. Then read only the first and final
sentences of successive paragraphs and resolve abrupt topic jumps.

Read Methods once as an unfamiliar reader and once against the trace. Restore
a supported explanatory passage when removing it makes a later choice seem
arbitrary. Put the precise check or result in the paper only where it answers
the paragraph's question. Verify that bold directions, generic claims, and
unexplained internal names have not replaced connected prose. Keep technical
terms established in the study where changing them weakens clarity.

For a full-paper test, record a short paragraph map in the evidence note
before release. Identify where the draft explains the broad problem,
physical or measurement mechanism, deployment design, each representation's
reason and definition, primary empirical comparison, each secondary
experiment, meaning of the target, and limitations. Identify any missing
function and repair the paper where the evidence supports doing so.

Use a stable vocabulary plan before drafting the figures and results.
Name each measured entity, two comparable representations, cohort and
evaluation phase once in ordinary scientific language. Use those same
terms in headings, legends, captions and discussion. Keep one definition
for each term, with short forms introduced at first use. Treat repeated
code identifiers as a sign to replace them with what the quantity or
operation means. Revise sentences that make the measurement the subject
of a classification performed on a person or other scientific entity.
