"""Check declared geometry on a drawn Matplotlib figure at its final width."""

from math import atan2, degrees, hypot, isfinite

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.path import Path
from matplotlib.transforms import Affine2D, Bbox
from numpy import asarray


class GeometryError(ValueError):
    """A declared visual relationship failed at publication size."""


class PrintGeometry:
    """Measure actual artists and connector paths in physical print points.

    The caller declares the meaningful alignments and separations. Intentional
    contacts can be checked as ports instead of being counted as collisions.
    Construct after final layout and before saving with the same canvas bounds.
    """

    def __init__(self, figure, *, width_inches=None):
        self.canvas = FigureCanvasAgg(figure)
        self.canvas.draw()
        self.renderer = self.canvas.get_renderer()
        width = figure.get_figwidth() if width_inches is None else width_inches
        if not isfinite(width) or width <= 0:
            raise ValueError("Final printed width must be positive.")
        self.type_scale = width / figure.get_figwidth()
        self.to_points = Affine2D().scale(72 * width / figure.bbox.width)
        self.canvas_bounds = self.to_points.transform_bbox(figure.bbox)
        self.results = []

    def point(self, xy, transform):
        """Map a declared semantic port or anchor into print points."""
        return self.to_points.transform(transform.transform(xy))

    def bounds(self, *artists):
        """Measure the combined bounds, including strokes and text backing."""
        boxes = []
        for artist in artists:
            bbox = artist.get_window_extent(self.renderer)
            backing = artist.get_bbox_patch() if hasattr(artist, "get_bbox_patch") else None
            if backing is not None:
                bbox = Bbox.union([bbox, backing.get_window_extent(self.renderer)])
            stroke = artist.get_linewidth() if hasattr(artist, "get_linewidth") else 0
            stroke = max(asarray(stroke, dtype=float).flat, default=0.)
            if stroke:
                bbox = bbox.padded(self.renderer.points_to_pixels(stroke) / 2)
            boxes.append(self.to_points.transform_bbox(bbox))
        if not boxes:
            raise ValueError("Measure at least one artist.")
        union = Bbox.union(boxes)
        if not all(isfinite(value) for value in union.extents):
            raise ValueError("Artist bounds are nonfinite. Check the figure transforms.")
        return union

    def envelope_port(self, envelope, side, *, along_pt=None, gap_pt=0):
        """Find a port on an unpainted ink envelope, in print points.

        The envelope comes from bounds(), without adding an artist. Choose
        the reading rail along the indicated side and an intentional gap.
        """
        if not isfinite(gap_pt) or gap_pt < 0:
            raise ValueError("Use a finite and nonnegative gap.")
        if side in ("left", "right"):
            low, high = envelope.y0, envelope.y1
            fixed = envelope.x0 - gap_pt if side == "left" else envelope.x1 + gap_pt
            x_fixed = True
        elif side in ("bottom", "top"):
            low, high = envelope.x0, envelope.x1
            fixed = envelope.y0 - gap_pt if side == "bottom" else envelope.y1 + gap_pt
            x_fixed = False
        else:
            raise ValueError("The side must be left, right, bottom or top.")
        along = (low + high) / 2 if along_pt is None else along_pt
        if not low <= along <= high:
            raise ValueError("The reading rail must cross the relevant edge of the envelope.")
        return (fixed, along) if x_fixed else (along, fixed)

    def path(self, artist):
        """Return the drawn path including any arrowhead in print points."""
        display = artist.get_path().transformed(artist.get_transform())
        return display.transformed(self.to_points)

    def _record(self, name, actual, limit, *, minimum=False, quantity="distance", unit="pt"):
        if not isfinite(actual) or not isfinite(limit) or limit < 0:
            raise ValueError("Provide a finite measurement and nonnegative finite tolerance.")
        passed = actual >= limit - 1e-6 if minimum else actual <= limit + 1e-6
        self.results.append({
            "name": name, "quantity": quantity, f"actual_{unit}": round(float(actual), 4),
            f"limit_{unit}": float(limit), "criterion": "minimum" if minimum else "maximum",
            "passed": bool(passed),
        })

    def type_size(self, name, text, *, minimum_pt):
        """Check label type after accounting for the figure's final scaling."""
        self._record(name, text.get_fontsize() * self.type_scale, minimum_pt,
                     minimum=True, quantity="printed type size")

    def tick_labels(self, name, axes, *, minimum_gap_pt, canvas_inset_pt=0.):
        """Check visible tick-label strips on a standard Cartesian axes."""
        for direction, values, get_limits in (
            ("x", axes.get_xticklabels(), axes.get_xlim),
            ("y", axes.get_yticklabels(), axes.get_ylim),
        ):
            low, high = sorted(get_limits())
            boxes = [
                self.bounds(label) for label in values
                if label.get_visible() and label.get_text()
                and low - 1e-9 <= label.get_position()[0 if direction == "x" else 1] <= high + 1e-9
            ]
            boxes.sort(key=lambda bbox: bbox.x0 if direction == "x" else bbox.y0)
            for index, box in enumerate(boxes):
                self.inset(f"{name} {direction} tick {index + 1}", box,
                           self.canvas_bounds, minimum_pt=canvas_inset_pt)
            for index, (before, after) in enumerate(zip(boxes, boxes[1:])):
                self.gap(f"{name} {direction} ticks {index + 1} and {index + 2}",
                         before, after, axis=direction, minimum_pt=minimum_gap_pt)

    def align(self, name, values, *, tolerance_pt):
        """Check the spread of baselines, centers, guides, or other anchors."""
        values = tuple(values)
        if len(values) < 2:
            raise ValueError("An alignment needs at least two positions.")
        self._record(name, max(values) - min(values), tolerance_pt, quantity="guide spread")

    def inset(self, name, content, container, *, minimum_pt):
        """Check all four inner margins, or clearance from the page edge."""
        margins = (content.x0 - container.x0, container.x1 - content.x1,
                   content.y0 - container.y0, container.y1 - content.y1)
        self._record(name, min(margins), minimum_pt, minimum=True, quantity="smallest inset")

    def gap(self, name, before, after, *, axis, minimum_pt):
        """Check an ordered horizontal or vertical gap between painted boxes."""
        if axis == "x":
            actual = after.x0 - before.x1
        elif axis == "y":
            actual = after.y0 - before.y1
        else:
            raise ValueError("Gap axis must be x or y.")
        self._record(name, actual, minimum_pt, minimum=True, quantity="painted gap")

    def clear(self, name, first, second, *, minimum_pt):
        """Check two rectangular ink envelopes without requiring an orientation."""
        dx = max(first.x0 - second.x1, second.x0 - first.x1, 0)
        dy = max(first.y0 - second.y1, second.y0 - first.y1, 0)
        distance = hypot(dx, dy)
        if dx == 0 and dy == 0:
            distance = -min(first.x1 - second.x0, second.x1 - first.x0,
                            first.y1 - second.y0, second.y1 - first.y0)
        self._record(name, distance, minimum_pt, minimum=True, quantity="box clearance")

    def keep_clear(self, name, route, obstacle, *, minimum_pt, stroke_pt=0.):
        """Reject a painted connector approaching a protected ink envelope."""
        region = obstacle.padded(minimum_pt + stroke_pt / 2)
        # Open shafts must stay open. Only a closed subpath has a fill.
        starts = [0] if route.codes is None else [
            i for i, code in enumerate(route.codes) if code == Path.MOVETO
        ]
        for start, end in zip(starts, starts[1:] + [len(route.vertices)]):
            codes = route.codes[start:end] if route.codes is not None else None
            filled = codes is not None and codes[-1] == Path.CLOSEPOLY
            vertices = route.vertices[start:end]
            if filled:
                # The dummy CLOSEPOLY coordinate may be outside the head.
                vertices = vertices.copy()
                vertices[-1] = vertices[0]
            subpath = Path(vertices, codes)
            if subpath.intersects_bbox(region, filled=filled):
                self.results.append({"name": name, "quantity": "route clearance",
                                     "limit_pt": float(minimum_pt), "passed": False})
                return
        self.results.append({"name": name, "quantity": "route clearance",
                             "limit_pt": float(minimum_pt), "passed": True})

    def port(self, name, actual, expected, *, tolerance_pt):
        """Check a specific endpoint or junction against its declared anchor."""
        self._record(name, hypot(actual[0] - expected[0], actual[1] - expected[1]),
                     tolerance_pt, quantity="endpoint error")

    def tangent_join(self, name, incoming, outgoing, *, gap_pt=.25, turn_deg=.5):
        """Verify contact and direction across two drawn open shaft paths."""
        first, second = incoming.vertices, outgoing.vertices
        self.port(name + " contact", first[-1], second[0], tolerance_pt=gap_pt)
        a = next((first[-1] - point for point in first[-2::-1]
                  if hypot(*(first[-1] - point)) > 1e-9), None)
        b = next((point - second[0] for point in second[1:]
                  if hypot(*(point - second[0])) > 1e-9), None)
        if a is None or b is None:
            raise ValueError("A tangent join needs a nonzero incoming and outgoing shaft.")
        cross, dot = a[0] * b[1] - a[1] * b[0], a[0] * b[0] + a[1] * b[1]
        turn = degrees(atan2(abs(cross), dot))
        self._record(name, turn, turn_deg, quantity="turn at join", unit="deg")

    def motif_alignment(self, name, first, repeat, *, tolerance_pt):
        """Check matching drawn centers under a uniform positive scale and shift.

        Supply two dictionaries from stable IDs to measured print-point centers.
        Use the retained marks for states that add, hide or remove objects.
        Rotation and independent scaling of the two axes are excluded.
        """
        if first.keys() != repeat.keys() or len(first) < 2:
            raise ValueError("Provide the same stable identities and at least two locations.")
        a = asarray([first[key] for key in first], dtype=float)
        b = asarray([repeat[key] for key in first], dtype=float)
        if a.shape != (len(first), 2) or b.shape != a.shape:
            raise ValueError("Each motif center must be a two-dimensional point.")
        a = a - a.mean(axis=0)
        b = b - b.mean(axis=0)
        spread = float((a * a).sum())
        if spread <= 1e-12:
            raise ValueError("The stable motif needs distinct positions.")
        scale = float((a * b).sum() / spread)
        if not isfinite(scale) or scale <= 0:
            raise ValueError("The repeated motif must preserve orientation with positive scale.")
        for key, residual in zip(first, b - scale * a):
            self._record(f"{name}: {key}", hypot(*residual), tolerance_pt,
                         quantity="motif location error")

    def arrow_tip(self, artist, direction):
        """Find the outward tip of a drawn FancyArrowPatch in print points.

        Use for an arrow with one conventional forward head and a declared
        direction in display coordinates. Inspect other arrow constructions
        using the actual endpoint of their appropriate subpath.
        """
        path = self.path(artist)
        if path.codes is None:
            raise ValueError("The drawn arrow has no separate head path.")
        starts = [i for i, code in enumerate(path.codes) if code == Path.MOVETO]
        if len(starts) < 2:
            raise ValueError("The drawn arrow has no separate head path.")
        points = [p for p, code in zip(path.vertices[starts[-1]:], path.codes[starts[-1]:])
                  if code != Path.CLOSEPOLY]
        if not points or not any(direction):
            raise ValueError("Provide a head path and a nonzero direction.")
        return max(points, key=lambda p: p[0] * direction[0] + p[1] * direction[1])

    def finish(self):
        """Fail before export on a breached contract and retain named findings."""
        if not self.results:
            raise ValueError("Declare visual relationships before verifying the figure.")
        failures = []
        for item in self.results:
            if item["passed"]:
                continue
            unit = "deg" if "actual_deg" in item else "pt"
            actual = item.get(f"actual_{unit}")
            if actual is None:
                detail = f"route enters the protected {item['limit_pt']:g} pt margin"
            else:
                detail = (f"{actual:g} {unit} versus {item['criterion']} "
                          f"{item[f'limit_{unit}']:g} {unit}")
            failures.append(f"{item['name']}: {item['quantity']} {detail}")
        if failures:
            raise GeometryError("\n".join(failures))
        return tuple(self.results)
