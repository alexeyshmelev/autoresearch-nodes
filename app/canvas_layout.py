"""Dashboard-owned placement responses and periodic experiment grouping."""

from datetime import datetime, timedelta, timezone
import sys

from .contracts import CARD_DEFAULT_DIMENSIONS
from .placement import nearest_origin, place_node
from .store import APIError, require_text, supported_fields, validate_geometry
from .workflow import mark_node_change


HISTORY_DELAY = timedelta(minutes=15)
HISTORY_BATCH = 8
LIMIT = 10_000_000
WORKING = {"planned", "ready", "queued", "running", "repairing", "recovering", "held", "blocked"}


def active(item):
    return not (item.get("archived") or item.get("deleted"))


def card_box(node):
    size = CARD_DEFAULT_DIMENSIONS.get(node.get("size"), CARD_DEFAULT_DIMENSIONS["medium"])
    return (node.get("x", 100), node.get("y", 100), node.get("width", size["width"]), node.get("height", size["height"]))


def overlap(first, second):
    x, y, width, height = first
    a, b, w, h = second
    return max(0, min(x + width, a + w) - max(x, a)) * max(0, min(y + height, b + h) - max(y, b))


def displaced_cards(project, view, previous_nodes, owner_placed):
    """Find small local displacements for cards intersected by the drop."""
    if not isinstance(view, list) or len(view) > 2_000:
        raise APIError(400, "The drag view must describe at most 2,000 visible cards")
    nodes = {node["id"]: node for node in project["nodes"] if active(node)}
    groups = {group["id"]: group for group in project["groups"] if active(group)}
    moved = {node["id"]: node for node in previous_nodes}
    boxes = {}
    stale = {}
    seen = set()
    for item in view:
        supported_fields(item, {"id", "x", "y", "expected_revision"}, "drag view card")
        key = require_text(item.get("id"), "drag view card ID", 200)
        revision = item.get("expected_revision")
        if not {"x", "y"} <= item.keys() or type(revision) is not int or revision < 1 or key in seen:
            raise APIError(400, "Each drag view card needs a distinct ID, coordinates and revision")
        seen.add(key)
        validate_geometry(item)
        node = moved.get(key) or nodes.get(key)
        if not node:
            continue
        if node["revision"] != revision:
            if key in moved:
                continue
            stale[key] = card_box(node)
        boxes[key] = (item["x"], item["y"], *card_box(node)[2:])

    before = {key: boxes[key] for key in moved if key in boxes and key in nodes}
    if not before:
        return []
    for key in before:
        boxes[key] = card_box(nodes[key])
    collisions = []
    for key, box in boxes.items():
        node = nodes[key]
        group_id = node.get("group_id")
        if key in moved or key in owner_placed or key in stale or node.get("owner_positioned") or node.get("paused"):
            continue
        for origin_key, origin in before.items():
            if group_id != nodes[origin_key].get("group_id"):
                continue
            area = overlap(box, boxes[origin_key])
            if area > overlap(box, origin):
                collisions.append((-area, key))
                break

    pushed = []
    for _, key in sorted(collisions)[:8]:
        node = nodes[key]
        group_id = node.get("group_id")
        if group_id and (group_id not in groups or groups[group_id].get("collapsed")):
            continue
        x, y, width, height = boxes[key]
        reach = 160
        left, top, right, bottom = max(-LIMIT, x - reach), max(-LIMIT, y - reach), min(LIMIT, x + width + reach), min(LIMIT, y + height + reach)
        if group_id:
            gx, gy, gw, gh = card_box(groups[group_id])
            left, top, right, bottom = max(left, gx + 12), max(top, gy + 36), min(right, gx + gw - 12), min(bottom, gy + gh - 12)
        bounds = (left - 16, top - 16, right - left + 32, bottom - top + 32)
        obstacles = [box for view in (boxes, stale) for other, box in view.items()
                     if other != key and nodes[other].get("group_id") == group_id and overlap(box, bounds)]
        position = nearest_origin(obstacles, width, height, (x, y), (left, top, right, bottom), margin=14)
        if position is None:
            continue
        pushed.append({"id": key, "x": node.get("x"), "y": node.get("y"), "revision": node["revision"]})
        node.update(x=position[0], y=position[1], revision=node["revision"] + 1,
                    dashboard_position=node.get("dashboard_position", 0) + 1)
        boxes[key] = (*position, width, height)
    return pushed


def observed_time(node):
    value = node.get("observed_at") or node.get("created_at") or node.get("updated_at")
    try:
        moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return moment if moment.tzinfo else None
    except (AttributeError, ValueError):
        return None


def working_set(project, nodes):
    working = {key for key, node in nodes.items() if node.get("status") in WORKING or node.get("hold_requested")}
    inputs = {edge["source"] for edge in project["edges"] if active(edge) and not edge.get("proposed")
              and edge["target"] in working and edge.get("relation", "input") in ("input", "ancestry")}
    return working | inputs


def idle_experiments(nodes, needed, now):
    finished = []
    for key, node in nodes.items():
        if node.get("status") != "completed" or not (node.get("type") == "experiment"
                                                      or (node.get("role") or "").casefold() == "experiment"):
            continue
        observed = observed_time(node)
        if observed:
            finished.append((observed, key, node))
    finished.sort(reverse=True)
    return [node for observed, key, node in reversed(finished[3:])
            if observed <= now - HISTORY_DELAY and key not in needed and not node.get("group_id")
            and not node.get("owner_positioned") and not node.get("paused") and "canvas:history" not in node.get("tags", [])]


def move_card(project, card, now, **layout):
    old = {key: card.get(key) for key in ("id", "x", "y", "group_id", "revision")}
    card.update(layout, revision=card["revision"] + 1)
    mark_node_change(project, card, set(layout), "canvas.organize", "dashboard", now.isoformat(), old["revision"], touch_activity=False)
    return old


def organize_project(store, project_id, now=None):
    now = now or datetime.now(timezone.utc)
    with store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        project = store._load(db, project_id)
        if project.get("demo") or any(node.get("role") == "Project" and node.get("status") == "held" for node in project["nodes"]):
            return 0
        owner = store._owner_layout_positions(db, project)
        nodes = {node["id"]: node for node in project["nodes"] if active(node)}
        if not nodes:
            return 0
        recent = {row[0] for row in db.execute("SELECT node_id FROM node_visits WHERE project_id = ? AND visited_at >= ?",
                                              (project_id, (now - HISTORY_DELAY).isoformat()))}
        pending = {row[0] for row in db.execute("""SELECT DISTINCT node.value FROM events, json_each(events.payload, '$.node_ids') AS node
                     WHERE project_id = ? AND actor = 'user' AND acted_at IS NULL
                     AND kind IN ('comment.add', 'question.answer', 'node.rate', 'hold.request', 'attachment.preview_request')""", (project_id,))}
        working = working_set(project, nodes)
        questions = {q.get("node_id") for q in project["questions"] if q.get("status") == "open" and not q.get("answer")}
        cards = idle_experiments(nodes, owner["nodes"] | recent | pending | working | questions, now)[:HISTORY_BATCH]
        groups = project["groups"]
        managed = {group["id"]: group for group in groups if active(group) and group.get("dashboard_managed")
                   and group.get("collapsed") and not group.get("owner_positioned") and group["id"] not in owner["groups"]}
        returned = []
        for key in sorted(working & nodes.keys()):
            card = nodes[key]
            if card.get("group_id") not in managed or card.get("paused") or len(returned) >= HISTORY_BATCH:
                continue
            placement = {"width": card_box(card)[2], "height": card_box(card)[3]}
            place_node(project, placement)
            returned.append(move_card(project, card, now, x=placement["x"], y=placement["y"], group_id=None))
        if returned:
            store._event(db, project_id, project_id, "canvas.organize", "dashboard", "Returned experiments to current work",
                         {"previous": returned, "node_ids": [card["id"] for card in returned]})
        packed = pack_experiments(store, db, project, cards, managed, now) if cards else 0
        if returned or packed:
            store._save(db, project)
        return len(returned) + packed


def pack_experiments(store, db, project, cards, managed, now):
    groups = project["groups"]
    folder = next(reversed(managed.values()), None)
    members = [node for node in project["nodes"] if folder and active(node) and node.get("group_id") == folder["id"]]
    if not folder or len(members) >= HISTORY_BATCH:
        occupied = {group["id"] for group in groups}
        number = 1 + sum(bool(group.get("dashboard_managed")) for group in groups)
        while f"dashboard-history-{number}" in occupied:
            number += 1
        bottom = max((y + height for _, y, _, height in map(card_box, filter(active, project["nodes"] + groups))), default=100)
        if bottom + 160 + sum(card_box(card)[3] + 24 for card in cards) > LIMIT:
            return 0
        folder = dict(id=f"dashboard-history-{number}", title=f"Earlier experiments · {number}", x=100, y=int(bottom + 80),
                      width=340, height=100, collapsed=True, revision=0, dashboard_managed=True)
        groups.append(folder)
        members = []
    cards = cards[:HISTORY_BATCH - len(members)]
    y = max((card_box(node)[1] + card_box(node)[3] + 24 for node in members), default=folder["y"] + 60)
    if y + sum(card_box(card)[3] + 24 for card in cards) > LIMIT:
        return 0
    previous = []
    for card in cards:
        previous.append(move_card(project, card, now, x=folder["x"] + 24, y=y, group_id=folder["id"]))
        width, height = card_box(card)[2:]
        folder["width"] = max(folder["width"], width + 48)
        y += height + 24
    folder["height"] = max(folder["height"], y - folder["y"])
    folder["revision"] += 1
    store._event(db, project["id"], folder["id"], "canvas.organize", "dashboard", "Grouped completed experiments",
                 {"previous": previous, "node_ids": [card["id"] for card in cards]})
    return len(cards)


def maintain_canvases(store, stop):
    while not stop.wait(60):
        for project in store.list_projects():
            if stop.is_set():
                return
            if project["demo"]:
                continue
            try:
                organize_project(store, project["id"])
            except Exception as error:
                print(f"Canvas maintenance for {project['id']}: {error}", file=sys.stderr, flush=True)
