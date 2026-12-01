"""Render a three-band reference graph workflow on a shared publication grid.

Supply an illustrative graph, fitted feature examples and short verified labels.
The code owns the layout and routes. No dataset names, observations, or toy
topologies are built into the template.
"""
from math import hypot

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.font_manager import FontProperties
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch, PathPatch, Rectangle
from matplotlib.path import Path

from print_geometry import PrintGeometry

INK = "#172F47"
MUTED = "#52677D"
EDGE = "#657D94"
RULE = "#D8E1EA"
PAPER = "#F8FAFD"
PALE = "#EFF4F8"
BORDER = "#B0BCC8"
ACCENT = "#D38E08"
PALETTE = ("#2878CB", "#1BA77E", "#F1AE32", "#ED7657", "#8466B6")


class Diagram:
    """Top-down drawing space with orthogonal routes and centered text."""

    def __init__(self):
        self.fig = Figure(figsize=(7.2, 5.63), facecolor="white")
        self.ax = self.fig.add_axes((0, 0, 1, 1), xlim=(0, 1000), ylim=(782, 0))
        self.ax.axis("off")
        self.canvas = FigureCanvasAgg(self.fig)
        self.heading_rows = []

    def text_width(self, value, size, *, bold=False):
        """Measure the widest line in layout units at the exported width."""
        prop = FontProperties(family="DejaVu Sans", size=size, weight="bold" if bold else "normal")
        renderer = self.canvas.get_renderer()
        measured = max(
            renderer.get_text_width_height_descent(line, prop, ismath=False)[0]
            for line in str(value).split("\n")
        )
        return measured * 1000 / self.fig.bbox.width

    def fit_size(self, value, size, width, *, bold=False):
        measured = self.text_width(value, size, bold=bold)
        return size * min(1., width / measured) if measured else size

    def heading_row(self, positions, labels, widths, y, *, size):
        common_size = min(self.fit_size(label, size, room, bold=True)
                          for label, room in zip(labels, widths))
        row = [self.text(x, y, label, size=common_size, bold=True, valign="baseline")
               for x, label in zip(positions, labels)]
        self.heading_rows.append(row)

    def text(self, x, y, value, *, size=6, color=INK, bold=False, anchor="center", z=5, valign="center"):
        return self.ax.text(x, y, str(value), ha=anchor, va=valign, fontsize=size,
                            color=color, weight="bold" if bold else "normal",
                            family="DejaVu Sans", linespacing=1.12, zorder=z)

    def line(self, points, *, color=INK, width=.72, z=1):
        x, y = zip(*points)
        self.ax.plot(x, y, color=color, lw=width, solid_capstyle="round", zorder=z)

    def route(self, points, *, width=.78, color=INK, arrow=True):
        """Draw an orthogonal route with rounded corners and an optional arrowhead."""
        assert len(points) >= 2
        assert all(a[0] == b[0] or a[1] == b[1] for a, b in zip(points, points[1:])), points
        vertices = [points[0]]
        codes = [Path.MOVETO]
        for previous, corner, following in zip(points, points[1:], points[2:]):
            d1 = abs(corner[0] - previous[0]) + abs(corner[1] - previous[1])
            d2 = abs(corner[0] - following[0]) + abs(corner[1] - following[1])
            if d1 == 0 or d2 == 0:
                continue
            radius = min(8., d1 / 2, d2 / 2)
            before = tuple(c + (p - c) * radius / d1 for c, p in zip(corner, previous))
            after = tuple(c + (f - c) * radius / d2 for c, f in zip(corner, following))
            vertices.extend((before, corner, after))
            codes.extend((Path.LINETO, Path.CURVE3, Path.CURVE3))
        end = points[-1]
        style = "-"
        if arrow:
            head_length, head_width = .4, .2
            style = f"-|>,head_length={head_length},head_width={head_width}"
            # FancyArrowPatch retracts the outline by a linewidth-dependent
            # amount. Compensate so the painted tip lands at the declared port.
            transform = self.ax.transData
            prior, tip = transform.transform(points[-2:])
            dx, dy = tip - prior
            stem = hypot(dx, dy)
            correction_pt = width * hypot(1, head_length / head_width) / 2
            scale = self.canvas.get_renderer().points_to_pixels(correction_pt) / stem
            end = tuple(transform.inverted().transform((tip[0] + scale * dx, tip[1] + scale * dy)))
        vertices.append(end)
        codes.append(Path.LINETO)
        path = Path(vertices, codes)
        return self.ax.add_patch(FancyArrowPatch(path=path, arrowstyle=style, mutation_scale=6.4,
                                                color=color, lw=width, zorder=2))

    def box(self, x, y, w, h, *, fill=PAPER, stroke=BORDER, radius=4):
        return self.ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={radius}",
                                                facecolor=fill, edgecolor=stroke, lw=.55, zorder=3))

    def note(self, x, y, value, *, size=5.2, width=None):
        if width is not None:
            size = self.fit_size(value, size, width)
        text = self.text(x, y, value, size=size, color=MUTED, z=7)
        text.set_bbox({"facecolor": "white", "edgecolor": "none", "pad": 1.1})
        return text

    def badge(self, x, y, label, *, color=INK, radius=10.4):
        self.ax.add_patch(Circle((x, y), radius, fc=color, ec="none", zorder=4))
        self.text(x, y, label, size=7.3, bold=True, color="white")

    def node(self, x, y, label, category, *, active=False, radius=6.2):
        color = PALETTE[category] if category is not None else "#B0BCC8"
        edge = ACCENT if active else INK
        self.ax.add_patch(Circle((x, y), radius, fc="white" if active else color,
                                 ec=edge, ls=(0, (2, 1)) if category is None and not active else "-",
                                 lw=.95 if active else .48, zorder=4))
        self.text(x, y, label, size=max(3.0, .80 * radius), bold=active,
                  color=INK if active or category is None or category == 2 else "white")

    def graph(self, spec, box, *, members=None, active=None, query=None, radius=6.4):
        x, y, w, h = box
        allowed = set(members if members is not None else spec["nodes"])
        nodes = spec["nodes"] | ({query["id"]: query["node"]} if query else {})
        if query:
            allowed.add(query["id"])
        pos = {
            key: (x + value[0] * w, y + value[1] * h)
            for key, value in nodes.items() if key in allowed
        }
        for a, b, weight in spec["edges"] + (query["edges"] if query else []):
            if a in pos and b in pos:
                highlight = query and query["id"] in (a, b)
                self.line((pos[a], pos[b]), color=ACCENT if highlight else EDGE,
                          width=.50 + .48 * weight, z=3)
        for key, point in pos.items():
            self.node(*point, key, nodes[key][2], active=key == active, radius=radius)

    def card(self, box, heading, columns, rows, *, accent=None, tags=False, stub=""):
        x, y, w, h = box
        frame = self.box(*box)
        words = [self.text(x + 10, y + 11, heading, size=6.4, bold=True, anchor="left")]
        headers = []
        label_space = .36 * w
        centers = [x + label_space + (k + .5) * (w - label_space - 6) / len(columns)
                   for k in range(len(columns))]
        self.line([(x + 8, y + 36), (x + w - 8, y + 36)], color=BORDER, width=.4, z=4)
        for k, (cx, title) in enumerate(zip(centers, columns)):
            if tags:
                diameter, gap = 5.2, 5.1
                label_width = self.text_width(title, 5.25, bold=True)
                left = cx - (diameter + gap + label_width) / 2
                marker = self.ax.add_patch(Circle((left + diameter / 2, y + 28), diameter / 2,
                                                  fc=PALETTE[k], ec=EDGE, lw=.25, zorder=4))
                word = self.text(left + diameter + gap, y + 28, title, size=5.25, bold=True, anchor="left")
                headers.append((marker, word))
            else:
                word = self.text(cx, y + 28, title, size=5.25, bold=True)
                headers.append((word,))
            words.append(word)
        words.append(self.text(x + 10, y + 28, stub, size=5.25, bold=True, anchor="left"))
        row_h = (h - 42) / len(rows)
        for k, row in enumerate(rows):
            name, values = row
            cy = y + 38 + (k + .5) * row_h
            fill = "#FFF1CD" if name == accent else PALE if k % 2 == 0 else PAPER
            self.ax.add_patch(Rectangle((x + 6, cy - row_h * .42), w - 12, .84 * row_h,
                                        fc=fill, ec="none", zorder=4))
            words.append(self.text(x + 10, cy, name, size=5.2, anchor="left"))
            words.extend(self.text(cx, cy, value, size=5.25, color=MUTED)
                         for cx, value in zip(centers, values))
        return frame, words, headers

    def stack(self, x, y, title, subtitle):
        width, height = 60, 48
        for shift in (10, 5, 0):
            self.box(x + shift, y - shift, width, height, fill="#D9E8FA", stroke="#6290C6", radius=2.5)
        self.text(x + width / 2, y + 16, title,
                  size=self.fit_size(title, 7., width - 12, bold=True), bold=True)
        self.text(x + width / 2, y + 33, subtitle,
                  size=self.fit_size(subtitle, 5., width - 10), color=MUTED)

    def strip(self, x, y, values, marks, *, width=82, height=10):
        stride = width / len(values)
        for i, color_role in enumerate(values):
            fill = ("#F1F5FA", "#A9C9ED", "#7A6CB2", "#6A8C9E")[color_role]
            self.ax.add_patch(Rectangle((x + i * stride, y), stride, height,
                                        fc=fill, ec="#8099B5", lw=.38, zorder=3))
        for start, end, category in marks:
            self.ax.add_patch(Rectangle((x + start * stride, y + 2), (end - start) * stride,
                                        height - 4, fc=("#7564B3", "#577487")[category % 2],
                                        ec="none", zorder=4))

    def series(self, box, classes, scores, winner):
        x, y, w, h = box
        selected = None
        row_h = h / len(classes)
        for k, (label, score) in enumerate(zip(classes, scores)):
            cy = y + (k + .5) * row_h
            self.text(x, cy, label, size=5.4, anchor="left")
            self.ax.add_patch(Rectangle((x + 23, cy - 5), w - 23, 10, fc=PALE, ec="none", zorder=3))
            self.ax.add_patch(Rectangle((x + 23, cy - 5), (w - 23) * score, 10, fc=PALETTE[k],
                                        ec="none", zorder=4))
            if k == winner:
                selected = self.ax.add_patch(Rectangle((x + 20, cy - 7), w - 17, 14, fc="none",
                                                       ec=ACCENT, lw=.72, zorder=4))
        return selected


def aligned_workflow(spec, *, print_width_inches=None):
    """Return a publication figure for an inductive reference-graph classifier.

    Required spec fields are documented in references/aligned-workflow.md.
    Slots, routes, title baselines and table geometry are set here. Pass only
    verified display wording and a small, self-consistent illustrative graph.
    """
    d = Diagram()
    graph = spec["graph"]
    classes = spec["classes"]
    active, query = spec["active"], spec["query"]
    titles = spec["titles"]
    assert len(classes) == len(spec["scores"]) <= len(PALETTE)
    assert sum(spec["scores"]) > .999 and sum(spec["scores"]) < 1.001
    assert active in graph["nodes"] and graph["nodes"][active][2] is not None
    assert all(len(values) == len(classes) for rows in spec["feature_rows"] for _, values in rows)
    for k, y in enumerate((20, 239, 592), 1):
        d.badge(29, y, k)
        d.text(48, y, titles[k - 1], size=9.1, bold=True, anchor="left")
    for y in (222, 574):
        d.line([(20, y), (980, y)], color=RULE, width=.52)

    # Preparation. Each main transition has the same y coordinate.
    prep = spec["preparation"]
    d.heading_row((85.5, 212.5, 406.5), prep["headings"], (106, 126, 144), 80, size=6.9)
    for k, (label, raw, shared, spans) in enumerate(zip(*prep["tracks"])):
        y = 112 + k * 16
        d.text(33, y + 5, label, size=5.0)
        d.strip(44, y, raw, [], width=83)
        d.text(163, y + 5, label, size=5.0)
        d.strip(173, y, shared, spans, width=79)
    for first, second, start, end, role in prep.get("sharing", []):
        x1, x2 = 173 + start * 79, 173 + end * 79
        y1, y2 = 122 + first * 16, 112 + second * 16
        vertices = [(x1,y1),(x2,y1),(x2,y2),(x1,y2),(x1,y1)]
        d.ax.add_patch(PathPatch(Path(vertices, [Path.MOVETO] + [Path.LINETO]*3 + [Path.CLOSEPOLY]),
                                 fc=("#7564B3", "#577487")[role % 2], ec="none", alpha=.33, zorder=2))
    center = 117 + 8 * (len(prep["tracks"][0]) - 1)
    for left, right in ((133, 157), (271, 329), (486, 524)):
        d.route([(left, center), (right, center)])
    if prep["pair_exclusion"]:
        d.note(291, center + 19, prep["pair_exclusion"], size=4.9, width=62)
    d.graph(prep["cohort_graph"], (337, center - 34.5, 139, 69), radius=5.4)
    d.note(407, center + 44, prep["retained_pairs"], size=5.1)
    d.text(586, 51, prep["split_heading"], size=7.0, bold=True)
    d.note(586, 67, prep["repetitions"], size=5.0)
    for k, (label, share) in enumerate(prep["splits"]):
        center = (96, 143, 173)[k]
        d.box(530, center - 11, 113, 22, fill=PALE, stroke=RULE, radius=3.5)
        d.text(538, center, label, size=5.75, anchor="left", bold=True)
        d.text(635, center, share, size=5.4, anchor="right", color=MUTED)
    d.route([(529, 96), (525, 96), (525, 173), (529, 173)], width=.5, color=EDGE, arrow=False)
    d.route([(648, 96), (832, 96)])
    d.route([(648, 143), (662, 143), (662, 158), (684, 158)])
    d.route([(648, 173), (662, 173), (662, 158)], arrow=False)
    d.box(689, 135, 106, 46, fill="white", stroke=BORDER, radius=3)
    d.graph(graph, (697, 140, 61, 34), radius=3.0)
    d.text(765, 158, "+", size=7, bold=True)
    d.node(783, 158, query["id"], None, active=True, radius=5.8)
    d.route([(799, 158), (830, 158)])
    d.text(887, 55, prep["reference_title"], size=6.0, bold=True)
    d.graph(graph, (839, 69.5, 96, 53), radius=4.8)
    d.graph(graph, (839, 131.5, 96, 53), active=query["id"], query=query, radius=4.8)
    d.text(887, 195, prep["evaluation_title"], size=6.0, bold=True)
    legend = [(label, k, False) for k, label in enumerate(classes)] + [
        (spec["unknown"], None, False), (spec["target"], None, True)]
    d.text(31, 203, spec["legend_title"], anchor="left", size=5.3, bold=True)
    for k, (label, category, focus) in enumerate(legend):
        x = 112 + k * 69
        d.node(x, 203, "", category, active=focus, radius=4.1)
        d.text(x + 8, 203, label, size=5.1, anchor="left")

    # Training. Both feature cards share edges and headers; the center line
    # runs through the merge, model, selected row and loss.
    selector = d.box(38, 258, 157, 35, fill=PALE)
    selector_text = d.text(116.5, 275.5, spec["select"],
                           size=d.fit_size(spec["select"], 5.95, 141, bold=True), bold=True)
    output_y = 396
    feature_boxes = ((236, 254, 342, 135), (236, 400, 342, 137))
    top_y, bottom_y = (y + h / 2 for _, y, _, h in feature_boxes)
    d.route([(116.5, 296), (116.5, output_y - 61)])
    d.graph(graph, (44, output_y - 52, 145, 104), active=active, radius=6.6)
    d.note(116.5, output_y + 66, spec["mask"], size=5.65)
    branch_arrows = (
        d.route([(194, output_y), (216, output_y), (216, top_y), (232, top_y)]),
        d.route([(216, output_y), (216, bottom_y), (232, bottom_y)]),
    )
    # The annotation sits between the graph markers and the left table rail.
    # Replace a descriptive clause by the equivalent short branch label
    # when shrinking it to the lane would make it hard to read.
    choice = spec["choice"]
    if "\n" in choice or d.fit_size(choice, 5., 27) < 4.6:
        choice = "or"
    fork_note = d.note(214, output_y + 13, choice, size=5.0, width=27)
    cards = [
        d.card(box, spec["feature_titles"][k], classes, spec["feature_rows"][k],
               accent=active if k == 0 else None, tags=True, stub=spec["feature_stubs"][k])
        for k, box in enumerate(feature_boxes)
    ]
    for port in (top_y, bottom_y):
        d.route([(583, port), (601, port), (601, output_y), (610, output_y)], arrow=False)
    d.route([(610, output_y), (622, output_y)])
    d.stack(626, output_y - 24, spec["model"], spec["fit"])
    d.route([(701, output_y), (727, output_y)])
    predictions = list(spec["predictions"])
    active_row = next(i for i, item in enumerate(predictions) if item[0] == active)
    list_y = output_y - (active_row + .5) * 13
    d.box(730, list_y, 72, 13 * len(predictions), fill=PAPER, stroke=RULE, radius=3)
    d.text(766, list_y - 12, spec["predictions_title"],
           size=d.fit_size(spec["predictions_title"], 5.9, 74, bold=True), bold=True)
    for k, (node, category) in enumerate(predictions):
        cy = list_y + (k + .5) * 13
        if node == active:
            d.ax.add_patch(Rectangle((733, cy - 5.5), 66, 11, fc="#FFF1CD",
                                     ec=ACCENT, lw=.65, zorder=4))
        d.node(741, cy, node, graph["nodes"][node][2], radius=4.9)
        d.text(757, cy, classes[category], size=5.1, anchor="left")
    d.route([(805, output_y), (826, output_y)])
    d.node(842, output_y, active, None, active=True, radius=8.2)
    d.text(842, output_y - 18, spec["target"],
           size=d.fit_size(spec["target"], 5.3, 49, bold=True), bold=True)
    true_label = "True " + classes[graph["nodes"][active][2]]
    true_size = d.fit_size(true_label, 5., 42)
    known_label = d.text(842, output_y + 16, true_label, size=true_size)
    true_port = 848 + d.text_width(true_label, true_size) / 2
    d.route([(855, output_y), (877, output_y)])
    d.text(866, output_y - 32, "Scores", size=4.65, color=MUTED)
    d.line([(866, output_y - 25), (866, output_y - 14)], color=MUTED, width=.40)
    known_route = d.route([(true_port, output_y + 16), (872, output_y + 16),
                           (872, output_y + 11), (878, output_y + 11)], width=.58)
    d.box(881, output_y - 21, 78, 42, fill="#FFF5DF", stroke="#DFB75D")
    d.text(920, output_y, spec["loss"],
           size=d.fit_size(spec["loss"], 6.25, 67, bold=True), bold=True)
    d.route([(920, output_y + 25), (920, 553), (25, 553), (25, 276), (35, 276)])
    d.note(708, 553, spec["next_fit"], size=5.1)

    # Inference. The score, model and external routes use the same centerline.
    score_y = 692
    d.heading_row((89, 298.5, 729, 931), spec["inference_headings"],
                  (118, 212, 180, 101), 620, size=6.5)
    queue = spec["queue"]
    target_index = queue.index(query["id"])
    assert target_index < len(queue) - 1, "Show the next individual in the queue"
    for k, item in enumerate(queue):
        d.node(62 + k * 27, score_y, item, None, active=item == query["id"], radius=7.0)
    next_port = 62 + (target_index + 1) * 27
    d.route([(132, score_y), (172, score_y)])
    d.graph(graph, (189, score_y - 52, 219, 104), query=query, active=query["id"], radius=7.2)
    d.route([(425, score_y), (492, score_y)])
    d.stack(496, score_y - 24, spec["model"], spec["frozen"])
    d.route([(570, score_y), (626, score_y)])
    winner = max(range(len(classes)), key=lambda k: spec["scores"][k])
    selected_row = d.series((637, score_y - 35, 184, 70), classes, spec["scores"], winner)
    winning_y = score_y - 35 + (winner + .5) * 70 / len(classes)
    winning_route = d.route([(828, winning_y), (913, winning_y)])
    d.node(931, winning_y, query["id"], winner, radius=10.0)
    d.text(931, winning_y + 19, classes[winner], size=5.45)
    return_route = d.route([(931, winning_y + 31), (931, 765),
                             (next_port, 765), (next_port, score_y + 12)])
    d.note(505, 765, spec["next_query"], size=5.15)
    audit = PrintGeometry(d.fig, width_inches=print_width_inches)
    point = lambda x, y: audit.point((x, y), d.ax.transData)
    for index, row in enumerate(d.heading_rows, 1):
        positions = [audit.point(word.get_position(), word.get_transform())[1] for word in row]
        audit.align(f"heading row {index} baselines", positions, tolerance_pt=.25)
        for left, right in zip(row, row[1:]):
            audit.gap(f"heading row {index} neighboring labels", audit.bounds(left),
                      audit.bounds(right), axis="x", minimum_pt=2.)
    audit.inset("training selector text", audit.bounds(selector_text),
                audit.bounds(selector), minimum_pt=2.)
    for index, (frame, words, headers) in enumerate(cards, 1):
        box = audit.bounds(frame)
        audit.inset(f"feature card {index} text", audit.bounds(*words), box, minimum_pt=1.25)
        audit.clear(f"fork label and feature card {index}", audit.bounds(fork_note),
                    box, minimum_pt=1.5)
        for column, (marker, label) in enumerate(headers, 1):
            audit.gap(f"card {index} column {column} marker and label", audit.bounds(marker),
                      audit.bounds(label), axis="x", minimum_pt=2.)
    for column, (top, bottom) in enumerate(zip(cards[0][2], cards[1][2]), 1):
        centers = [(box.x0 + box.x1) / 2 for box in (audit.bounds(*top), audit.bounds(*bottom))]
        audit.align(f"feature column {column} shared guide", centers, tolerance_pt=.25)
    for index, (route, card, origin) in enumerate(zip(branch_arrows, cards, (194, 216)), 1):
        audit.port(f"feature branch {index} origin", audit.path(route).vertices[0],
                   point(origin, output_y), tolerance_pt=.25)
        frame = audit.bounds(card[0])
        midline = (frame.y0 + frame.y1) / 2
        audit.port(f"feature card {index} input", audit.arrow_tip(route, (1, 0)),
                   (point(232, 0)[0], midline), tolerance_pt=.25)
    audit.keep_clear("known-class label and loss connector", audit.path(known_route),
                     audit.bounds(known_label), minimum_pt=1.5,
                     stroke_pt=known_route.get_linewidth() * audit.type_scale)
    row = audit.bounds(selected_row)
    audit.port("selected score route origin", audit.path(winning_route).vertices[0],
               (point(828, 0)[0], (row.y0 + row.y1) / 2), tolerance_pt=.25)
    audit.port("selected score to prediction", audit.arrow_tip(winning_route, (1, 0)),
               point(913, winning_y), tolerance_pt=.25)
    audit.port("return departure from current output", audit.path(return_route).vertices[0],
               point(931, winning_y + 31), tolerance_pt=.25)
    audit.port("return to next case", audit.arrow_tip(return_route, (0, 1)),
               point(next_port, score_y + 12), tolerance_pt=.25)
    d.fig.print_geometry_report = audit.finish()
    return d.fig
