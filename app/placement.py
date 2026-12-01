"""Find free card origins with a sweep over occupied canvas rectangles."""

from bisect import bisect_left, bisect_right

from .contracts import CARD_DEFAULT_DIMENSIONS


class Coverage:
    """Range counts and nearest uncovered coordinates in logarithmic time."""

    def __init__(self, length):
        self.length = length
        self.minimum = [0] * (length * 4)
        self.lazy = [0] * (length * 4)

    def add(self, first, last, change, index=1, left=0, right=None):
        right = self.length - 1 if right is None else right
        if first > right or last < left:
            return
        if first <= left and right <= last:
            self.minimum[index] += change
            self.lazy[index] += change
            return
        middle = (left + right) // 2
        self.add(first, last, change, index * 2, left, middle)
        self.add(first, last, change, index * 2 + 1, middle + 1, right)
        self.minimum[index] = self.lazy[index] + min(self.minimum[index * 2], self.minimum[index * 2 + 1])

    def free(self, first, last, reverse=False, index=1, left=0, right=None, inherited=0):
        right = self.length - 1 if right is None else right
        if first > right or last < left or self.minimum[index] + inherited > 0:
            return None
        if left == right:
            return left
        middle = (left + right) // 2
        children = [(index * 2, left, middle), (index * 2 + 1, middle + 1, right)]
        for child, start, end in reversed(children) if reverse else children:
            found = self.free(first, last, reverse, child, start, end, inherited + self.lazy[index])
            if found is not None:
                return found
        return None


def nearest_origin(boxes, width, height, preferred, bounds, margin=24):
    """Return the closest free origin without a quadratic candidate/box loop.

    An obstacle forbids an open rectangle of possible card origins. Its
    boundaries remain usable because touching the requested margin is safe.
    The closest free point lies at a boundary or the preferred coordinate.
    """
    low_x, low_y, high_x, high_y = bounds
    high_x -= width
    high_y -= height
    if high_x < low_x or high_y < low_y:
        return None
    preferred_x = min(high_x, max(low_x, preferred[0]))
    preferred_y = min(high_y, max(low_y, preferred[1]))
    obstacles = [(x - width - margin, y - height - margin, x + w + margin, y + h + margin)
                 for x, y, w, h in boxes]
    x_values = {low_x, high_x, preferred_x}
    for left, top, right, bottom in obstacles:
        if low_x <= left <= high_x:
            x_values.add(left)
        if low_x <= right <= high_x:
            x_values.add(right)
    x_values = sorted(x_values)
    preferred_index = bisect_left(x_values, preferred_x)
    coverage = Coverage(len(x_values))
    starts, ends = {}, {}
    rows = {low_y, high_y, preferred_y}
    for left, top, right, bottom in obstacles:
        first, last = bisect_right(x_values, left), bisect_left(x_values, right) - 1
        if first > last or bottom <= low_y or top >= high_y:
            continue
        if top < low_y:
            coverage.add(first, last, 1)
        else:
            starts.setdefault(top, []).append((first, last))
            rows.add(top)
        if bottom <= high_y:
            ends.setdefault(bottom, []).append((first, last))
            rows.add(bottom)
    best = None
    for y in sorted(rows):
        for first, last in ends.get(y, []):
            coverage.add(first, last, -1)
        for reverse, first, last in ((True, 0, preferred_index), (False, preferred_index, len(x_values) - 1)):
            index = coverage.free(first, last, reverse)
            if index is not None:
                x = x_values[index]
                # Wider arrangements are easier to follow on landscape screens.
                score = abs(x - preferred[0]) + 1.5 * abs(y - preferred[1])
                candidate = (score, abs(y - preferred[1]), abs(x - preferred[0]), x, y)
                if best is None or candidate < best:
                    best = candidate
        for first, last in starts.get(y, []):
            coverage.add(first, last, 1)
    return (best[-2], best[-1]) if best else None


def place_node(project, node, source_ids=()):
    from .store import APIError
    groups = {group["id"]: group for group in project["groups"] if not group.get("archived")}
    selected_group = groups.get(node.get("group_id"))
    boxes, sources = [], []
    for card in project["nodes"]:
        if card.get("archived") or card.get("deleted"):
            continue
        defaults = CARD_DEFAULT_DIMENSIONS.get(card.get("size"), CARD_DEFAULT_DIMENSIONS["medium"])
        box = (card.get("x", 100), card.get("y", 100), card.get("width", defaults["width"]), card.get("height", defaults["height"]))
        group = groups.get(card.get("group_id"))
        if group and group.get("collapsed") and group is not selected_group:
            box = (group.get("x", 0), group.get("y", 0), min(group.get("width", 340), 340), 105)
        else:
            boxes.append(box)
        if card["id"] in source_ids:
            sources.append(box)
    for group in groups.values():
        if group is selected_group:
            continue
        boxes.append((group.get("x", 0), group.get("y", 0),
                      min(group.get("width", 340), 340) if group.get("collapsed") else group.get("width", 600),
                      105 if group.get("collapsed") else group.get("height", 500)))
    bounds = (-10000000, -10000000, 10000000, 10000000)
    preferred = (max((x + w + 80 for x, y, w, h in sources), default=100), min((y for x, y, w, h in sources), default=100))
    if selected_group:
        x, y = selected_group.get("x", 0), selected_group.get("y", 0)
        bounds = (max(-10000000, x + 24), max(-10000000, y + 60),
                  min(10000000, x + selected_group.get("width", 600) - 24),
                  min(10000000, y + selected_group.get("height", 500) - 24))
        if not sources:
            preferred = (bounds[0], bounds[1])
    origin = nearest_origin(boxes, node["width"], node["height"], preferred, bounds)
    if origin is None:
        raise APIError(409, "No free position within the selected canvas or group bounds; enlarge the group or supply explicit coordinates")
    node.update(x=origin[0], y=origin[1])
