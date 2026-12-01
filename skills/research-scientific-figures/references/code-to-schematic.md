# Code to publication schematic

Use this style for a method schematic whose source is executable pipeline code or configuration. It supplies the design when the request consists of the code and a short instruction. Use any explicitly requested style instead. For a revision, recover the last approved source diagram first.

## Recover the mechanism before drawing

Find the production entry point and the active configuration. Follow the selected branch through its callers and implementations. A generic class or a default field may support several modes. Use the instantiated mode, its effective settings and its normal executable path. Resolve generic wrapper names from the selected implementation. Give rendering code, diagrams, reports and manuals no role in a code-only trial.

Prepare a short internal trace with the source location, data object, operation, consumer and effect on state. Trace separate inputs to the same operation, fan-out and recombination, the object that returns on a loop, and the actual effect of a decision. Separate persistent state, temporary estimates and committed results. Determine which operations run per object and which repeat. Show the method at its normal entry point and leave scheduler, file and checkpoint plumbing out unless they are the method.

Use the names that a reader can recognize from the active configuration or implementation. Replace internal abbreviations with their scientific role when the source establishes it. Name the method in the lead panel if supplied by the source or request. Use a short task or mechanism name when branding is absent. Derive quantities from code. For an illustration, choose simple legal states that make changes visible and identify them as schematic in the caption. When behavior depends on a boundary, check the actual clipping logic before plotting it.

## White canvas and panel scaffold

Use a white vector canvas with an Arial or equivalent sans serif. A two-column schematic has a default width of 178 mm. For a lead view and two related details, use a 1200 by 745 design grid. Scale everything together to the publication width. Keep that grid when the three views have the roles below. Fit the required relationships within it before adding settings, coordinates or other secondary information.

- Use outer margins of about 2% of the width. The lead view spans the width and takes about 54% of the height. A fine neutral horizontal rule separates it from the two details.
- The detail band starts its headings about 4% of the canvas height below the separator. Divide the width around 54% for a window comparison on the left and a compact decision view on the right. Draw the interior vertical rule only through the detail band. Give it clearance from the headings and lower edge.
- Use bare bold lowercase panel letters. On the 1200-wide grid, use 31 units for letters, 25–27 bold for titles, 23–26 bold for the principal forms, and 22 regular for connector labels, keys and units. This keeps ordinary labels around 9 points at 178 mm. Use short topic phrases and plain labels. Start a second centered line only where it reads naturally. Leave at least 8 grid units between a label and the nearest edge or path.
- Let strong pale forms and open white space carry the hierarchy. Avoid enclosing the panels in cards. At reduced size the principal forms and routes should register first.
- Before labeling, render the filled forms and separators at about 600 pixels wide. Both defining transformations should read as large, separate silhouettes. The lead divider should be visible just below the return. The two details should share one horizontal band, and the paired-output transformation should have a tall clear silhouette. Revise the block plan if a subsidiary operation competes with these forms.

## Placement grid for the three-view profile

Use these slots when the code produces the matching roles. Slot coordinates
are in design units from the upper left. The slots define layout and
whitespace. Choose all labels and relationships from the active code.

| Form or guide | Placement on the design grid |
| --- | --- |
| Lead heading | Letter x=25, title x=62, shared baseline y=37 |
| Lead extent and inlet | Extent lines at x=25 with baselines y=212 and 240. Inlet y=153. Fork x≈143 when there are two destinations. |
| Fixed transformation | Face x=165, y=81, width 180, height 122 |
| Optional auxiliary feeder | Face x=165, y=223, width 180, height 90 |
| Neutral adapter | Face x=385, y=137, width 140, height 103 |
| Main operator and independent read | Main spine y=189 with small combining symbol at x≈550 if needed. Separate upper read route at y≈68. |
| State-dependent transformation | Face x=584, y=102, width 211, height 180 |
| Repeated readouts | Faces x≈852, width 95, height 34. Three representative centres at y≈132, 189 and 252. Put the group name above the upper face. |
| Committed result | Face x=989, y=145, width 186, height 87 |
| History input and return | Receiver x≈370, y≈328, width 200 and height 51. Return down the far right edge and along y≈394. |
| Panel rules | Horizontal y=401 from x=25 to 1175. Vertical x=652 in the detail band from y≈428 to 716. |
| Lower headings and keys | Shared heading baseline y=439. Left letter/title x=25/62, right x≈681/718. Single-row key baseline around y=479. Shared landmarks baseline around y=520. |
| Lower rail field | Rails from x≈143 to 607. Top edges y≈547, 609 and 671. Ordinary row labels at x=25. |
| Decision detail | Banner from x≈681 to 1175 and y≈463 to 508. Centre the small decision diamond near x≈772, y≈594. |
| Paired transformation and results | Transformation face x≈875, y≈540, width 130, height 140. Upper and lower ports about 12% and 88% down the face. Draw both end objects in the last 140 design units. |

Keep matched panels on these guides through export. Modest shifts can
accommodate longer legitimate names or an absent role. Shorten the labels
and move secondary information to the caption before changing the occupied
area of the defining forms.

## Role colors and line weights

Use ink #273442 for ordinary text and primary routes, #5E6A75 for quieter text, and #AAB4BC for panel dividers and neutral rails. Most filled shapes have corner radii around 6 grid units, outlines around 1.8 and solid filled arrowheads about 8 units long. Dividers are about 1 unit. Use thin connectors on the secondary routes, with compact filled arrowheads matching their shafts.

| Role | Pale fill | Outline or related path |
| --- | --- | --- |
| Fixed learned representation and its active support | #E1EEDC | #639A75 |
| Auxiliary representation of the raw input and typed emitted result | #E0EEF7 | #5C91B4 |
| State-dependent transformation and its mutable history | #E7E2F2 | #8A78B0 |
| Repeated readout, committed choice and decision influence | #F8E6D8 | #C98B5A |
| Neutral adapter and full support rail | #F2F4F5 | #AAB4BC |

Use role-colored thin paths where the object being carried needs identification. Keep ordinary handoffs dark or neutral. Distinguish an influence from data flow by a fine dashed stroke, a separate entry and the role color. Use solid strokes for actual returned data and for committed choices. Reuse a role's tint and form across views. A connector object should remain identifiable in grayscale by its route, stroke pattern or label.

## Overview of a recurrent pipeline

For an overview with a fixed representation, a state-dependent transformation and multiple readouts, align the ports around a common horizontal spine at roughly a quarter of the total canvas height. Allocate width by role and by actual label bounds.

Set the overview boundary to one ordinary recurrent update when a detail explains a later choice or the completed outputs. Terminate the main route at the committed object that goes into the next update. If producing that object requires a trivial conversion from scores, capture the conversion in the caption. Describe exceptional initial state construction beside the relevant panel in the caption. Put whole-input assembly, search limits, diagnostic tensors and numerical widths in the caption or in a view that specifically explains them.

- Reserve the first 13% of the canvas for a simple inlet line, a two-line input extent annotation in ordinary type, and a visible fork if the input feeds two operations. Draw constituent symbols only when readers need that structure to understand the next step. Put the fixed transformation face near 14% of the width and 11% of the height. Give it a width of 15% and a height of 16–17%. For a repeated or layered transformation, draw three visible sheets behind its main face, shifted up and right about 0.5% of the width per sheet. Put a smaller auxiliary representation beneath it if the code has one. Lead each output separately to its port.
- Put a neutral adapter around 32% of the width, centred on the spine, when code combines representations. Use a face about 12% of the width and 14% of the height. Use one compact ordinary-weight operation label. Keep representation sizes and secondary linear transformations in the caption when the adapter only connects the scientific stages. Centre a small outlined operator diamond on the spine when another state is combined there. Route operands to separate ports. Where the adapted representation also feeds an independent read route, branch it before the operator. Use a thin blue line in an upper lane around 9% of canvas height, with a short muted object label and a separate top entry into the destination.
- Place the second defining transformation around 49% of the width. Centre its face on the spine. Give its face about 18% of the overall width and 24% of the height. Repeat the layered silhouette where warranted by the mechanism. Put only its short recognizable name in the face, on one strong line. Group small readout boxes around 71–79% of the width. Put a compact bold key immediately above the group that names what repeats. Show representative first, second and final members with a vertical ellipsis where needed. Use compact regular labels inside these boxes. Fan short straight neutral connectors from a common node into the siblings. Take their outputs horizontally to a single vertical join rail before continuing along the main spine.
- Place a typed output around 82% of the width, centred on the main spine. Use a face around 16% of the width and 12% of the height. Put its type in bold and a necessary count or bound on the second line in regular weight. Route the committed object from the output's right port along the outer right and lower perimeter, then into the compact history stage. Keep this line thin and violet. Give it one muted annotation beside the long lower run.
- Reserve the lowest fifth of the lead band for this return. The return sits just above the horizontal divider, several units below the receiving stage. Put the history stage about a third of the width from the left, with a height around 7% of the canvas. Use a regular-weight label. Plot the two quiet perimeter lanes early and keep the central route clear.

Use fewer slots when roles are absent and expand crowded ones without changing their hierarchy. Stack marks depict meaningful repetition. A wide fill is a stage, a schematic object or its support, with short labels attached where they help follow the route.

## Aligned state comparison

Use shared neutral rails to show a fixed support alongside the moving selections. Put a short single-row key with equal-sized small square swatches above the states. Put one set of three coordinate landmarks above the rails when beginning, midpoint and end establish the scale. Leave the shared rail field clear of grid lines unless exact coordinate reading is required. Put one plain coordinate label on each row in the left gutter. Lay out three rows when the code supports an initial state, an interior state and an end condition. Pick readable legal interior positions near 60% and 92% of the support when those positions demonstrate the changes. Round the positions to a simple unit and verify that the observed state stays the same. If specific boundaries carry the explanation, choose positions at those boundaries.

- Use level rails around 40% of the overall canvas width and 20 design units high. Separate rows by about 62 design units on the default canvas. Show the active fixed-memory slice as a pale green rectangle on the neutral rail, using the code to place its ends. Directly below it put a shallow lilac strip, about half the rail height, for preceding mutable history. Omit the strip at a state where the history is empty.
- Give the current coordinate a fine vertical dashed tick. Use a small peach extent at that coordinate on the history lane to show what commits next. When the physical length is too narrow, use a narrow glyph of about 6 design units and identify the enlargement in the caption. Put a short violet arrow on the history centreline after the glyph. Shorten the arrow as it approaches the rail boundary. Keep the arrow in the panel.
- Use muted regular numerals and a few shared landmarks. The rails and pale intervals should read ahead of the labels, ticks and arrows. Do not add a separate scale to each row.

## Compact decision and paired outputs

When a detail explains a committed split, allocate the centre of the view to the object that enters, the choice, the shared transformation and the distinct results. Use a broad low peach banner above them for an upstream decision criterion if the source implements one. Make the banner about 6% of the canvas height and use one bold line naming the criterion by classifier family or evidence type and role. Run a short, fine vertical dashed drop from its lower edge into a small diamond. A single decision symbol in the diamond is enough when its meaning is defined in the caption. Put classifier stages, settings, temporary estimates and their internal arrows in the caption or a dedicated view. If prior data are retained, draw only that portion approaching the diamond.

Draw a small structured input fragment visibly entering the decision. Route both choices directly from the diamond's right vertex through a shared turn into upper and lower lines. Use short mnemonic labels for the choices if the input classes have names. Use one prominent role-colored enclosure with separate entry and exit ports when shared parameters transform each choice independently. Give it roughly a quarter of the detail panel width and 19% of the overall canvas height. Centre its name on one line. End the peach choice arrows at the entry edges. Start matching violet arrows at the exit ports. Keep input, diamond, transformation and result labels terse, moving policies and exact internal behavior to the caption.

Use compact, recognizable structured results. For one-dimensional retained segments, use solid blue rectangular marks about 14 grid units high on a fine neutral connector. Align both output rows on a common horizontal scale. Use two common outer segments and add one internal segment on one row when that is a legal minimal example. Use the same segment glyph in the input. If the transformation starts after the committed choice, keep the retained portion recognizable in each product and state where the new work starts in the caption. Give the final objects visible clearance from the right edge. Let structured endpoints stand alone when their roles are established by the qualitative example and caption.

## Export at publication width

Produce editable vector or code source and a vector PDF. Rasterize that same PDF to a PNG for review. Verify that the dominant silhouettes, whitespace, panel allocations and role colors read at equal small sizes. Check every port, junction, position glyph, line crossing and label at full placement width. If the source supports several operating modes, identify the drawn mode in the caption or notes. Check scientific trace and resemblance separately during a reference-based review.
