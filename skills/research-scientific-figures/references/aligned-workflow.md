# A registered workflow layout

For a graph preparation, fitting, and independent-query workflow, use
`scripts/aligned_workflow.py` in this skill. This profile supplies the geometry,
spatial alignment, visual hierarchy, and connectors. Populate its specification
from the verified method and an internally consistent synthetic example. The
specification contains facts and sample values. The renderer contains neither.

## Construct the specification

Call `aligned_workflow(spec, print_width_inches=...)` with the actual width in the paper and save the returned Matplotlib figure as PDF and
editable SVG. Use `pdf.fonttype=42` and `svg.fonttype=none`. Keep the physical
figure dimensions and page bounds. The three bands share margins and badge
positions, and the two feature cards share exact edges and column centers.

This template applies when the following operations appear in the evidence.
Confirm them explicitly before supplying the example or displaying the figure.

- Trace preparation upstream from the first model-ready file. Read the cohort
  selection, relation construction, filtering, and class-assignment branches.
  Draw them in data-flow order. Put verified cutoffs beside the corresponding
  operation. Name the source of the labels. Distinguish held-out data from
  data retained as unlabeled support.
- Populate both feature cards with values from one synthetic graph. Check that
  the masked target's class is absent when required and that each class's
  neighborhood counts, weights and other statistics follow from the depicted
  edges. List the model predictions separately from the selected case and its
  true class. The loss applies only to the selected case where supported.
- Reuse the same node layout, class colors, and labels across every graph.
  Add the query with only the correct connections, and show the output and
  return for the next query. Use mnemonic class codes in the narrow table
  cells and legend. Define the codes in the caption or nearby prose as needed.

## Data contract

Provide these keys. Omit an optional decorative glyph when the study cannot
justify it. Avoid substituting extra prose for the scientific object.

| Key | Shape and meaning |
|---|---|
| `titles` | Three short action-oriented headings, one per band |
| `classes` | At most five short illustrative class codes, ordered consistently |
| `graph` | `nodes` maps an illustrative identifier to `(x, y, category)`, with x and y normalized inside the glyph and category a zero-based class index or `None`. `edges` is a list of `(left, right, weight)` with weight a 0–1 stroke strength |
| `active` | Identifier of the current known case whose label is hidden |
| `query` | Dictionary with `id`, `node` and `edges` like the graph, for the one attached case |
| `preparation` | `headings` with three short labels for the raw strips, shared signal and class-assigned graph; `tracks` as four parallel lists of row labels, raw 0–3 strip tokens, shared 0–3 strip tokens and shared spans; a span is `(start_cell, end_cell, color_role)`. Optional `sharing` has tuples `(first_row, second_row, normalized_start, normalized_end, color_role)`. Also provide `cohort_graph` with the same structure as `graph` but with additional held-out nodes, `pair_exclusion` for an upstream pair filtering operation separate from edge eligibility (short label and cutoff or an empty string if unsupported), `retained_pairs` for the graph's edge inclusion rule only. Cohort eligibility belongs in the accompanying prose. Also give `split_heading`, `repetitions`, three `splits` as pairs of labels and percentages, and `reference_title` and `evaluation_title` |
| `unknown`, `target`, `legend_title` | Short labels for the legend and the target |
| `select`, `mask`, `choice` | Short descriptions of selecting a fit target, hiding its label, and the feature fork. Use one short word at the fork. Use explicit line breaks in a multi-line box |
| `feature_titles`, `feature_rows` | Two feature headings and two sequences of `(row_label, values_by_class)`. Use one row per known example and a visibly neutral row for masked or unavailable values. Use the units for the statistics in their row labels |
| `feature_stubs` | Short left-column headers for each of the two feature cards |
| `model`, `fit`, `frozen` | A short model name and brief qualifiers for the two stages |
| `predictions`, `predictions_title`, `loss`, `next_fit` | Predictions are `(node_id, illustrated_class_index)`, including the active case. Provide a short loss label and a plain-language return action |
| `inference_headings` | Four short labels for the queue, graph, scores and final output |
| `queue`, `scores`, `next_query` | Three illustrative case identifiers with the active query at the center port and the next case to its right, a score per class summing to one, and a short detach-and-attach action |

The template owns the placement. Use the code's existing ports if a verified
operation needs a different name. Keep labels short or break them at a natural
word boundary. Do not shrink the entire figure or use a different layout to
make a long word fit.

## Acceptance test at manuscript width

Export at the intended physical width, rasterize the complete PDF from the
white canvas edge and inspect the output. Verify the scientific trace and
the geometric trace separately. Follow each route from its actual object to
the next. Confirm that it reaches the correct port with visible air before
the arrowhead, and that routes share x or y guides instead of near-matches.
Check that joint routes meet at one vertex. Headings, number badges, feature
cards, table headers, paired cells and object centers should line up on the
specified guides. Verify the loss arrow leaves the selected row at its
vertical midpoint. Keep the two return routes in their own clear lanes.
Enlarge the image to check small glyphs and text collisions. Resolve
collisions by editing the local label or widening its slot within the grid
before exporting the final version.

## Keep the composition quiet

Use measured visual columns to position headings, and keep their type size
consistent within a row. A threshold belongs to its own connector corridor,
with enough margin that its text and background clear every neighboring
node and strip. Apply the same interior margins to model and loss cards.
The score-to-output arrow belongs to the chosen row rather than the middle
of the entire score group. At print scale, verify the selected case and the
next case by following the connectors before reading the notes.

Use whitespace to separate scientific acts. Preserve the three bands and the
branch rhythm while shortening overfull labels or widening their slots.
Keep data-bearing diagrams, cutoff labels and model distinctions. Avoid
adding visual marks or copy to fill a gap. The rhythmic, repeatable structure
comes from equal ports, shared baselines, and controlled emphasis.

For a row of colored markers and class codes, measure each code, reserve a
fixed gap between its marker and first glyph, and center the combined pair
over its column. Fit the target-selector label inside its card with the same
inset as the other labels. Depict paired spans at their actual marks. A
training-loss port shows the selected model scores and the known target
class, even when the nearby display summarizes the predicted classes.


This profile checks the printed heading guides, card insets, header-mark
gaps, fork clearance, branch arrivals, selected-result tip and next-case
return before returning the figure. Keep `print_geometry.py` with the
renderer. Save `figure.print_geometry_report` with the tested figure when
precision is part of the assignment. Check the exported appearance and the
scientific trace in addition to those measured constraints.
