"""Small drawing primitives for continuous connectors at publication size.

Authors provide their own figure topology, objects, ports and labels. The
primitives own none of those decisions. Coordinates and radii are physical
points on the final figure, with y increasing upward.
"""

from dataclasses import dataclass
from math import hypot

from matplotlib.artist import Artist
from matplotlib.path import Path
from matplotlib.patches import PathPatch, Polygon


@dataclass(frozen=True)
class Route:
    shaft: Artist
    head: Artist | None


def _direction(a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = hypot(dx, dy)
    if not length:
        raise ValueError("A route cannot contain consecutive duplicate points.")
    return dx / length, dy / length, length


def _shift(point, tangent, length):
    return point[0] + tangent[0] * length, point[1] + tangent[1] * length


def rounded_path(points, *, radius_pt):
    """Build straight runs with tangent, quarter-turn cubic fillets.

    Reduce the radius locally when a run is short. Remove redundant straight
    vertices and reject diagonal corners, reversals and zero-length runs.
    A single sloped segment is valid.
    """
    points = tuple(tuple(map(float, p)) for p in points)
    if len(points) < 2 or radius_pt < 0:
        raise ValueError("Provide at least two points and a nonnegative corner radius.")
    vertices, codes = [points[0]], [Path.MOVETO]
    kappa = 0.5522847498307936  # cubic approximation to a quarter circle
    for a, corner, b in zip(points, points[1:], points[2:]):
        incoming, outgoing = _direction(a, corner), _direction(corner, b)
        dot = incoming[0] * outgoing[0] + incoming[1] * outgoing[1]
        if abs(dot - 1.) < 1e-9:
            continue
        if abs(dot) > 1e-9:
            raise ValueError("Rounded corners must turn 90 degrees.")
        radius = min(radius_pt, .5 * incoming[2], .5 * outgoing[2])
        if radius == 0:
            vertices.append(corner)
            codes.append(Path.LINETO)
            continue
        start = _shift(corner, incoming, -radius)
        stop = _shift(corner, outgoing, radius)
        vertices.extend((start, _shift(start, incoming, kappa * radius),
                         _shift(stop, outgoing, -kappa * radius), stop))
        codes.extend((Path.LINETO, Path.CURVE4, Path.CURVE4, Path.CURVE4))
    _direction(*points[-2:])
    vertices.append(points[-1])
    codes.append(Path.LINETO)
    return Path(vertices, codes)


def draw_route(ax, points, *, radius_pt=3.5, ink="#172F47", stroke_pt=.8,
               arrow=True, head_length_pt=3.5, head_halfwidth_pt=1.45, zorder=2):
    """Draw one route on a point-coordinate axes.

    The shaft extends into the filled head. The exact requested endpoint
    is the first vertex of the head. The axes must map one coordinate
    unit to one physical point to preserve dimensions.
    """
    points = tuple(tuple(map(float, p)) for p in points)
    if len(points) < 2 or stroke_pt <= 0:
        raise ValueError("A route needs at least two points and a positive stroke.")
    head = None
    shaft_points = points
    if arrow:
        dx, dy, length = _direction(*points[-2:])
        if length <= head_length_pt or head_length_pt <= 0 or head_halfwidth_pt <= stroke_pt:
            raise ValueError("Reserve a longer final straight run and room for the arrowhead.")
        tip = points[-1]
        base = _shift(tip, (dx, dy), -head_length_pt)
        left = _shift(base, (-dy, dx), head_halfwidth_pt)
        right = _shift(base, (dy, -dx), head_halfwidth_pt)
        shaft_end = _shift(base, (dx, dy), .30 * head_length_pt)
        shaft_points = points[:-1] + (shaft_end,)
        head = Polygon([tip, left, right], closed=True, facecolor=ink,
                       edgecolor="none", zorder=zorder + .1)
    shaft = PathPatch(rounded_path(shaft_points, radius_pt=radius_pt), fill=False,
                      linewidth=stroke_pt, edgecolor=ink, capstyle="round",
                      joinstyle="round", zorder=zorder)
    ax.add_patch(shaft)
    if head is not None:
        ax.add_patch(head)
    return Route(shaft, head)


def box_port(bounds, side, *, fraction=.5):
    """Return an anchor on the requested side of a rectangular region.

    Bounds are (left, bottom, width, height). The fractional position
    increases to the right on horizontal edges and up on vertical edges.
    Use a true shape endpoint for curves, circles or nonrectangular marks.
    """
    x, y, width, height = bounds
    if not 0 <= fraction <= 1 or width <= 0 or height <= 0:
        raise ValueError("Use a positive box and a fractional port position.")
    sides = {"left": (x, y + fraction * height),
             "right": (x + width, y + fraction * height),
             "bottom": (x + fraction * width, y),
             "top": (x + fraction * width, y + height)}
    try:
        return sides[side]
    except KeyError as exc:
        raise ValueError("The side must be left, right, bottom or top.") from exc


def draw_tangent_route(ax, start, stop, *, start_direction, end_direction,
                       ink="#172F47", stroke_pt=.8, arrow=True,
                       head_length_pt=3.5, head_halfwidth_pt=1.45, zorder=2):
    """Draw a cubic connector meeting both ports with the specified tangents.

    Use a shared stem and make its direction the start direction of every
    fork branch, or the end direction of every incoming merge branch. The
    shaft and triangle use the same terminal tangent. This does not choose
    branch destinations or a layout.
    """
    start, stop = tuple(start), tuple(stop)
    d0 = _direction((0, 0), start_direction)
    d1 = _direction((0, 0), end_direction)
    delta = (stop[0] - start[0], stop[1] - start[1])
    run0 = delta[0] * d0[0] + delta[1] * d0[1]
    run1 = delta[0] * d1[0] + delta[1] * d1[1]
    if stroke_pt <= 0 or min(run0, run1) <= 0:
        raise ValueError("Choose forward-facing tangents and room for both handles.")
    if arrow and (run1 <= head_length_pt or head_length_pt <= 0 or head_halfwidth_pt <= stroke_pt):
        raise ValueError("Reserve room for the arrowhead on the receiving side.")
    head = None
    end = stop
    if arrow:
        base = _shift(stop, d1, -head_length_pt)
        side = (-d1[1], d1[0])
        head = Polygon([stop, _shift(base, side, head_halfwidth_pt),
                        _shift(base, side, -head_halfwidth_pt)], closed=True,
                       facecolor=ink, edgecolor="none", zorder=zorder + .1)
        end = _shift(base, d1, .30 * head_length_pt)
        run1 -= .70 * head_length_pt
    vertices = [start, _shift(start, d0, .42 * run0),
                _shift(end, d1, -.42 * run1), end]
    shaft = PathPatch(Path(vertices, [Path.MOVETO] + [Path.CURVE4] * 3),
                      fill=False, linewidth=stroke_pt, edgecolor=ink,
                      capstyle="round", joinstyle="round", zorder=zorder)
    ax.add_patch(shaft)
    if head is not None:
        ax.add_patch(head)
    return Route(shaft, head)
