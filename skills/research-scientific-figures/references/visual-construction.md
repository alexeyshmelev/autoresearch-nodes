# Layers, frames and visual construction

Apply this specification to the publication style. The scientific
evidence determines which visual structures are needed. The set of
surfaces, marks and relations must be interpretable in the finished
figure without knowing how the renderer was written.

## Order the layers from back to front

Use separate drawing layers so the hierarchy survives PDF and SVG export.

1. Put the white page, pale plot fields and faint section guides at the back.
2. Draw intentional table fills, banded uncertainty and score tracks
   behind their data. Draw model back surfaces before their front face.
3. Draw edges, connectors and data strokes. Give ordinary workflow routes
   more contrast than a secondary scientific edge or alignment rule.
   Route through designed gaps around unrelated surfaces.
4. Draw the scientific marks and their states above lines that terminate
   at them. Use a clearly visible edge where an open object forms a port.
   A connection that ends under a mark should meet its intended center or
   perimeter in the mathematical geometry. Hide only the part the
   mark naturally occludes.
5. Draw values, headings and local annotations above their own data.
   Where a return label lies in a deliberate gap, leave real air around
   the text. If using a narrow opaque backing, use the underlying color
   and keep the backing clear of other marks.
6. Keep selection outlines visible around their selected marks. Place the
   fill below the data or use a transparent outline. Check layering in
   the finished export so a winning bar, selected value or connector tip
   remains fully visible.

Avoid drop shadows, gradients and dimensional perspective for analytic
objects. Use depth only when an ordered set, reused operation or deliberate
stack needs a visual cue. At thumbnail size the layers should read as one
identified unit, and at normal size their edges should remain discernible.

## Construct a compact layered operation

Use one front face and one or two quiet backing sheets when repeated
views or a shared learned operation need a visible family resemblance.
Keep the sheets parallel and use small, equal offsets in one diagonal
direction. An offset of about 2–3 pt gives visible depth without making
an extra object. Match the corner radius and proportions. Use progressively
paler blue fills and lower-contrast borders on the backing sheets. Use the
strongest outline on the front face and a comfortable interior inset.

Put the short operation name on the front face. Place an optional state
cue just below the name or inside the same face. Use a small color accent,
icon or short state label only when it distinguishes scientifically
different use. Repeat the front silhouette and offset direction when the
same computation appears again. Attach entry and exit arrows to the
logical front face on the process centerline. Do not let a backing sheet
become the apparent destination of an arrow. Reserve enough space for
the full stack and its common ink bounds.

## Use the lightest effective frame

| Structure | Treatment |
| --- | --- |
| Complete workflow band | A shared title rail and faint divider define the band. Keep the sides open. |
| Sequential labels and freestanding objects | Use alignment and a short local note. Give a connector an invisible envelope port if needed. |
| Repeated control rows | Use a shallow rectangle per control, with matching size, padding and radius. Use one common entry guide and align any numbers to a common right edge. |
| Two substantive representations | Use shallow, lightly tinted equal-width envelopes. Align their outer edges, related columns, row identifiers and arrow ports. Separate them by a deliberate strip of white space. |
| Comparison or compound join | Use a very light inset only if it shows what belongs to the same operation. Keep its boundaries well inside adjacent ports. |
| Selected result | Use an understated line or a translucent tint close to the selected row or mark. Avoid a second frame when the active mark already supplies a visible boundary. |
| Objective or distinct computation | Use a compact, restrained color that distinguishes the function. Keep the enclosing fill lighter than its heading. |

Give like surfaces the same corner radius, inset, outline weight and fill
unless they have a visibly different scientific role. Scale the radius
with the size of a tiny control. Use a single border between adjacent
rows. Remove redundant nested frames around headings, controls or
charts. When grouping needs emphasis, prefer proximity and alignment
before increasing stroke weight or adding a global border.

## Detail the scientific objects

- **Tracks and linked spans.** Align repeated baselines and endpoints
  across compact input tracks. Give each its own modest vertical
  separation. Use fine neutral keylines or fine cell separators. Color
  the actual matched interval, and use a translucent shared span or
  narrow connecting ribbon behind the colored pieces when correspondence
  matters. Add the relationship label near that span or the arrow to its
  consumer. Keep this explanatory glyph distinct from the large
  downstream data object.
- **Networks.** Draw edges beneath the node marks. Use a stable topology
  and keep relative angles. Let edge thickness encode meaningful weight
  when appropriate. Use a thin colored edge, ring or different fill to
  identify the changing state. Center any text within a disk by optical
  bounds. Give similar nodes similar diameter. Check the printed glyph
  for contrast against the actual fill. Give individual identifiers and
  group identifiers distinct labels when both recur. Put external edge
  or state notes in clear pockets with a visible association. If the
  drawing teaches a worked calculation, make the contributing quantity
  visible on its edge or next to its originating measurement.
- **Small tables.** Put the title and the scientific state over the
  rows they describe. Align category dots and their names on the same
  header baseline. Keep labels left aligned and values centered or
  decimal aligned on regular columns. Use a light rule under the header.
  Separate unlike row groups with one fine rule or a little extra
  space. Use muted zeros and consistent precision. Highlight computed
  entries or exceptional states sparingly with a small tint. Leave
  room for the values before fitting the label. Keep both the table
  contents and the surrounding route visible at final size.
- **Queues and outcomes.** Use a consistent family of simple marks to
  identify the current and waiting items. Highlight only the item that
  is selected. Give the departure arrow a real source. Arrive at the
  port that explains the addition, and preserve the case identity in
  the output. Return to the next visible entry or its selector. Show
  future items with fine neutral outlines or other quiet marks.
- **Selection and objective.** Make the values used by the calculation
  visible. A label naming the winner can accompany the scores. It
  cannot stand in for scores consumed by the objective. Give the
  selected scores and the independently known target their own readable
  arrivals. Use one consistently sized cue for the selected row.

## Shape clean routes

The route between two adjacent stages normally runs straight along
a shared guide. Place the arrowhead before the destination's visible
ink with intentional clearance, or let it meet a drawn port. Use
short arrowheads that stay proportional to the line and keep the tip
well separated from nearby type. Use one color for main information
flow. Give secondary input paths a distinct lane and clarify differences
through position, a short label or a quieter stroke.

At a split or join, put the junction where readers can see which
paths share a stem. Use a tangent curve or a rounded orthogonal branch.
Avoid switching direction twice in a short gap. Define the meaning
of any crossing visually. A crossover uses an explicit gap or other
clear convention. When two lines are unrelated and can enjoy their
own lanes, place them there. Put a route's label closer to its own
line or port than to any adjacent object.

Route an iteration around the meaningful groups of the band. Give
it a quiet lower lane and round its changes of direction. Break it
for a single brief annotation when that improves readability. Keep
enough space between the return and the bottom of the objects above.
Where the loop lands at a selector, use a small mark or envelope as
its port. The arrowhead must not touch the selector's letters.

## Inspect like a compositor

Check the silhouette of the plain figure before adding explanatory
annotations. At normal size, compare title, data and border contrast.
Open enlarged views of thin rules, model stacks, table cells, glyph
labels, partially overlapping marks, the chosen probability row, and
every nontrivial split and return. Check the PDF's actual fonts, z-order,
stroke weights, true selected bar lengths and label ownership. Resolve
any ambiguity with positioning and hierarchy before adding a new box
or a stronger accent. Recheck the normal-size layout after every
material change.
