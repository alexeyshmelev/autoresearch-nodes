# Verify the printed geometry

Declare what must line up before placing elements. Name the relationship
as a part of the drawing, such as a panel baseline, a table column, an
interval endpoint, a label-to-mark gap, or a route from one operation to
another. Choose the layout that explains the current scientific question.
A repeated measurement, a curved trajectory, and a split workflow each
need different guides. This acceptance pass applies to all of them.

## Define the intended relationships

- Set the final physical width and export bounds. Use shared positions for
  equivalent edges, headings, centers and baselines. Measure the feature
  that should agree. A text baseline, a text rectangle's top edge, and
  the optical center of a marker are distinct anchors.
- Name the protected ink for every tight grouping, including the measured
  label, its backing, its marker, its card border and the neighboring route.
  Reserve clear space around that ink. Check matching insets on repeated cards
  and separate neighboring text and tick labels. Choose typography at the
  final size before shrinking any annotation.
- Derive each connector from a specific origin and destination. The port
  can be on a card, a chosen row, an interval endpoint or a node. Draw and
  measure the actual tip and keep the stroke clear of unrelated marks. An
  intentional inset, intersection, or landing gap is part of the declared
  design. Check junctions for actual contact. A curved connector or a
  sloping scientific arrow may be appropriate.
- For plots, check shared panel boundaries when the comparison calls for
  them, and inspect tick, legend and annotation clearance in each panel.
  Preserve coordinate scales, units, reported values, uncertainty, and
  identities while changing placement. Verify label and mark association,
  scientific meaning of the connections, and completeness separately from
  the geometry. For plots that must preserve recorded windows, choose ticks
  inside those limits. After setting ticks and layout, read the actual axes
  limits back from the finished figure and compare them with the recorded
  windows. Plotting functions may change visible limits when installing
  ticks. A successful check of tick spacing does not verify that extent.

## Audit alignment across and inside panels

Derive positions from shared guides, frame dimensions and measured ink.
For a row of related panels, register left and right edges, title
baselines, and corresponding insets. Use equal spacing for repeated
rows and equally important groups. Balance mirrored branches around the
trunk and center a shared caption in the actual break in a return line.
If the information itself needs an offset, give the offset a consistent
purpose and keep neighboring shared guides visible.

Check the inscriptions as carefully as the frames. Center a standalone
label or compact multiline label group in its cell or control. Align
equal-role headings, keys and annotations by a deliberate common guide.
Use a consistent left inset for text columns and a common right edge or
decimal anchor for like quantities. Center single symbols on the same
column as their keys. Use separate text fields for identifiers, values,
and units when a run of spaces would shift their columns. Use consistent
row baselines or row centers, and measure any changes caused by bold
or mixed type sizes.

Check text bounds and insets on the finished figure. For tables,
measure the heading, each column of data, category glyphs, and the
highlighted row against their drawn cells and boundaries. For a plot,
measure captions and legends against the intended plot region and
center values and uncertainty labels on their corresponding marks.
In a workflow, measure the input to the whole group separately from
the exit at the selected row. Check any unmatched centering, baseline,
or clearance directly in the rendered result.

## Require a pass on the final export

Use the actual drawing geometry at manuscript width. For a closely set
publication figure, 0.25 points is a useful starting tolerance for shared
guides and exact ports. A visible gap such as 2 points is a separate
minimum for adjacent ink when the intended style is clean separation.
Choose different limits when warranted by the medium, typography or
intentional contact, and specify those limits before testing. Never
make a failed check pass by widening a tolerance without a design reason.
Inspect a PDF or final-size render for optical balance, accidental clipping,
and for issues that the declared checks do not model. Repeat the measured
checks after changing labels, limits, page crop or placement.

For Matplotlib, use [print_geometry.py](../scripts/print_geometry.py).
Construct the audit after the figure's final layout. The module accepts
the figure, its artists and the author's anchors. It measures in print
points, reports every declared check, and raises on a violation. It has no
dependency on the kind of experiment, figure palette or panel topology.
Keep this file alongside renderer scripts that depend on it. For other
renderers use the equivalent vector or measured print geometry. Attach a
short check record when exact alignment is requested.

```python
audit = PrintGeometry(fig, width_inches=6.8)
baseline = [audit.point(t.get_position(), t.get_transform())[1] for t in titles]
audit.align("panel title baselines", baseline, tolerance_pt=0.25)
audit.inset("selector label", audit.bounds(label), audit.bounds(card), minimum_pt=2)
audit.gap("key marker and text", audit.bounds(marker), audit.bounds(key),
          axis="x", minimum_pt=2)
audit.keep_clear("connector and annotation", audit.path(arrow), audit.bounds(note),
                 minimum_pt=1.5, stroke_pt=arrow.get_linewidth() * audit.type_scale)
audit.port("route leaves the originating mark", audit.path(arrow).vertices[0],
           audit.point(origin_xy, axes.transData), tolerance_pt=0.25)
audit.port("output reaches the selected-result port", audit.arrow_tip(arrow, (1, 0)),
           audit.point(port_xy, axes.transData), tolerance_pt=0.25)
audit.tick_labels("results panel", axes, minimum_gap_pt=1.5)
report = audit.finish()
```

A geometry pass covers only the declared checks. The output canvas must keep
its measured bounds during export. When using an intentional crop or another
backend, measure the final crop box and verify the exported ink again. Close
visual spacing, glyph shaping and legibility can vary with font and backend.
