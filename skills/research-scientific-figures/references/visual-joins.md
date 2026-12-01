# Make objects and connections read as a single composition

Start from the scientific operations and choose what has an explicit port:
for example, an input card, the end of a measured interval, a highlighted
result row, a decision or an output. Lay out the acts and the object
envelopes before assigning the connector lanes. A tidy raster is the
acceptance surface. A list of passing coordinates still calls for scrutiny
of the paths, glyphs and labels between those coordinates.

## Precision routing gate

When precision and smooth connection are requested, apply these as
acceptance conditions before export.

- Verify the location of each arrow on its actual source and destination
  marks. For a repeated rectangular card, compute the anchor from the
  drawn card and measure where the path meets it. A matching pair of
  coordinates taken from the line itself is not an independent check.
  Use border contact for repeated cards unless the composition needs a
  deliberate, consistent gap. Freestanding glyphs can use an invisible
  measured envelope with a deliberate stand-off. If the brief asks for a
  light composition, preserve the freestanding object and avoid adding a
  container merely to create a connector port.
- Use tangent fillets for orthogonal turns in a continuous scientific
  workflow. Leave straight room before the head, and overlap the filled
  head and shaft when they are separate artists. Use the supplied smooth
  route primitives or implement and check an equivalent. A sharp turn is
  appropriate when it denotes a real decision mark or necessary semantic
  distinction. An ordinary routing elbow should read as continuous.
- In a fork or merge, draw one common stem and let every branch meet the
  same junction. For a continuous fork or merge also match the branch
  tangent to the shared stem at that point. A square T can still feel abrupt
  even if both strokes touch and external elbows are rounded. Use
  `draw_tangent_route` or an equivalent when the layout supports fan-shaped
  branches. Use consistent radii elsewhere and leave measured ink clearance
  near the fork label. Give that label its own slot rather than putting a
  backing across a structural branch.
  For a precision figure, call `PrintGeometry.tangent_join` on each
  shared-stem join using the actual shaft paths. Check both contact and
  the angle. Use the same test before declaring an optical join complete.

- Inspect the last connector on each route at enlarged size. Follow a
  selected row to the actual output and a return to the next case or
  state. Derive a successor port from the stated ordering or transition
  rule and verify its identity independently from the arrow drawing.
  Where a return advances through a queue, identify both the current
  item and the intended successor. If a route carries an entire selected
  result row or region, give that result a visible envelope or selected
  mark. Start the connector on that visible boundary, with no unexplained
  stretch through an inactive part of the scale. For an operation with independent
  operands, show each meaningful inlet. In a fitted classifier, keep a
  decoded display label off the path that sends model scores to the
  loss, and show where the known class enters.

## Specify the path before drawing it

Record the source object, real exit port, semantic destination, real
entry port, centerline, and any legitimate join. Provide this sketch
before tuning arrow appearance. For paths that repeat, use one family
of port offsets and spacing. The orientation of the case, interval,
row or operation determines the entry. Equal arrow spacing by itself
does not establish a correct handoff.

| Path type | Shape and visible endpoint |
| --- | --- |
| Direct progression | Straight and centered on the two optical ports. Use one short filled head at the receiving end. Keep labels off the centerline unless the line deliberately breaks for a note. |
| Single displaced handoff | Use an orthogonal elbow with a tangent fillet, or a smooth cubic approach with short level entry and exit. Move height near the object whose position requires it. Keep both ends aligned to their defined ports. |
| Fork | Draw one common incoming stem. Split at one clean point into branches with the same initial tangent. Mark exclusive alternatives with a compact cue near the stem. Put the cue in its own pocket so no branch is interrupted. |
| Merge | Use one common outgoing stem. Bring compatible branches to the same point with the same terminal tangent. Use no duplicated center segments. A branch leading elsewhere remains on its own lane. |
| Distinct inputs to one calculation | Enter at separately legible ports. Use separate lane or face when role would otherwise be ambiguous. Draw the required object or value on each path. |
| Reuse or independent support | Draw a separate, quieter lane into the operation that uses the object. Put its meaning close to that lane. Keep it visually distinct from a split that merely divides cases. |
| Return | Depart from the actual result. Use rounded perimeter turns and a long quiet run. Leave a centered break for the short return annotation. End at the next item's established port or at the actual selector. |
| Independent crossing | First move to separate lanes. If crossing remains necessary, use a clear break or bridge so the intersection cannot be read as a join. Do not add a junction dot. |
| True junction | Show one continuous incidence at a common point. Use a small junction mark only if it clarifies the semantics. Keep it distinct from object markers and arrowheads. |

At about 7.2 inches wide, use roughly 0.75–0.9 pt for normal arrows in
the navy ink family, 0.45–0.65 pt for secondary links, and 0.5–0.75 pt
for returns. Use a roughly 3–4 pt filled triangle with a blunt base
about 2–3 pt wide as a starting arrowhead. Match head and shaft fill
color exactly. Round caps on open free ends. Use tangent fillets near
3–4 pt for close internal corners and about 5–7 pt for roomy long-return
corners. Reduce a radius uniformly within a repeated group if the
available run would otherwise create a kink or clipped corner. Preserve
straight stroke before the head and after a curve when space allows.
Scale all dimensions consistently when the inclusion width changes.

Place card ports at the middle of the appropriate face or an explicitly
aligned row. Measure the printed border thickness when aiming the
painted tip. Place circular ports on the perimeter in the direction of
approach. For open groups, measure their visible envelope and use a
short, regular stand-off clear of text. A freestanding label is not
itself a port. Give it a small state mark or an invisible envelope where
a route needs to arrive. Leave a small optical space between the tip
and glyphs.

A route carrying a whole table, score vector, or distribution enters a
group-level port. Land at the middle of the table's ensemble boundary, at
a bracket spanning its rows, or in an unambiguous dedicated entry lane.
A deliberate open-group stand-off should be short and consistent.
A route carrying one row starts or lands at that row instead. In
particular, keep the model output into the score group distinct from the
winner's outgoing arrow. Inspect both paths at normal size.

Check actual exported head-to-shaft overlap, tip-to-port error, branch
tangent, radius consistency and protected text clearances. Never
transfer an arrow from a score list to a guessed center if the actual
origin is a selected row. Audit all intended joins and all near-crossings.
Check the source and destination labels as part of this audit. It is
possible for a curve to be smooth and correctly drawn while the
scientific route remains wrong.

## Build connected rails

- Use actual object edges and meaningful rows as ports. Derive their
  positions from the placed mark, card or measured ink. Indicate why one
  lane is horizontal or vertical before adding bends. Equal direct
  transitions should have the same gap treatment. A port may touch the
  border or have a short deliberate stand-off. Choose that convention
  for a family of equivalent objects and verify it consistently.
- Give a fork or merge one common joint. Place a shared trunk once. Feed
  separate branches into nearby sides or rails, then meet the common point
  with matching radii and no interruption. Check the branch start, both
  turns and the merge up close. Check that a stem, head, junction and its
  departing stroke are visibly continuous. When a route is interrupted
  for a label, reserve the break on the straight run. Keep the wording
  clear of the actual join.
- Fit the arrowhead and shaft as one ink shape. Use positive overlap of
  the shaft and filled head where the renderer draws them separately.
  Avoid a visible seam and keep the tip at the declared port. Route
  returning or secondary connections on dedicated rails and trace them
  back to their specific purpose. A loss, scoring or decision input
  should have the correct scientific operand. A class preview and the
  full set of scores need distinct meaning when they lead to different uses.
- For a comparison, trace every displayed alternative to an actual input,
  observed outcome, or analysis branch. Give an already supplied baseline
  or summary its own visible source when the process that produced it is
  unspecified. Draw only the recorded value as entering the comparison.
  The placement should leave no impression that another branch generated
  it.

- Repeated cards share visible outer edges, label insets and type
  hierarchy. Center headings over the combined ink of the area they
  describe. Put labels in a consistent relationship to marks and ports.
  Measure the whole unit, including a backing fill, outline or colored
  key. Use a small indentation or length change only when it carries
  meaning. Avoid a detached card with no readable upstream role.

## Inspect the actual output and iterate

Render the final crop at its intended placement width. First inspect the
whole figure for balance and reading order. Then enlarge the exported
regions that contain every dense join, title group, key, annotation and
terminal. Inspect the departure, bend, shaft-to-head transition and target.
Follow every secondary branch without relying on the caption. If a path
looks detached, a connector looks like an unrelated stroke, a word crowds
a mark or a title sits off-center, revise the drawing and render it again.
Measure the corrected relationship on that export and inspect the neighboring
ink for regressions. Preserve the evidence trace and all plotted measures
throughout the visual pass.

Use the [printed geometry check](print-geometry.md) for measured anchors,
clearance and alignment. For Matplotlib, the small [smooth route
primitives](../scripts/smooth_routes.py) implement tangent corners and
overlapped shaft/head shapes on a point-coordinate axes. They supply no
study data or diagram layout. Authors drawing a new figure choose and
implement their own layout, collect its scientific inputs from the brief,
and write its figure source. Use a full precomposed profile only when the
assignment calls for that layout.

To create a point-coordinate drawing area for a 6.8-inch figure, use a
full-width axes with an x range of 0–489.6 and set its y range according
to the physical figure height. Measure both directions and the included
width. Use `box_port` for repeated rectangular cards and the actual
vector anchor for other objects. `draw_route` returns the shaft and head
artists. The first vertex of the head is the painted tip. Check the
start and end against the independently declared object ports, then
inspect the final connector at scale.
