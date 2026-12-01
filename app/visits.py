"""Record an explicit card opening independently of execution and layout revisions."""
from .store import APIError, require_text, supported_fields, timestamp


def install(connection):
    connection.execute("CREATE INDEX IF NOT EXISTS events_card_dates ON events(project_id, kind, entity_id, created_at, id)")
    connection.execute("""CREATE TABLE IF NOT EXISTS node_visits (
        project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
        node_id TEXT NOT NULL, visited_at TEXT NOT NULL,
        PRIMARY KEY(project_id, node_id))""")


def overlay_visits(connection, project, nodes=None):
    selected = project["nodes"] if nodes is None else nodes
    if not selected:
        return
    by_id = {node["id"]:node for node in selected}
    query = "SELECT node_id,visited_at FROM node_visits WHERE project_id=?"
    values = [project["id"]]
    if nodes is not None:
        query += " AND node_id IN (" + ",".join("?" for _ in by_id) + ")"
        values.extend(by_id)
    for node_id, visited_at in connection.execute(query,values):
        if node_id in by_id:
            by_id[node_id]["last_visited_at"] = visited_at


def record_visit(store, project_id, data):
    supported_fields(data, {"node_id"}, "card visit")
    node_id = require_text(data.get("node_id"), "node_id", 200)
    # Reuse the graph already opened by the browser. Only concurrent graph writes need a fresh lookup.
    index = store.briefings.get(store, project_id)
    with store.connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute("SELECT revision FROM briefing_catalog WHERE id=?", (project_id,)).fetchone()
        if row is None:
            raise APIError(404, "Project was not found")
        if row[0] == index.project["revision"]:
            node = index.nodes.get(node_id)
        else:
            from .store import find_entity
            node = find_entity(store._load(connection, project_id),"nodes",node_id)
        if node is None or node.get("deleted"):
            raise APIError(404, "Card was not found")
        old = connection.execute("SELECT visited_at FROM node_visits WHERE project_id=? AND node_id=?",
                                 (project_id,node_id)).fetchone()
        now = timestamp()
        connection.execute("""INSERT INTO node_visits VALUES(?,?,?) ON CONFLICT(project_id,node_id)
            DO UPDATE SET visited_at=excluded.visited_at""", (project_id,node_id,now))
        return {"last_visited_at":now, "previous_visited_at":old[0] if old else node.get("last_visited_at")}


def recorded_dates(connection, project, nodes=None):
    """Recover legacy dates only from events that directly identify the affected card."""
    selected = project["nodes"] if nodes is None else nodes
    missing = {n["id"]:n for n in selected if not n.get("created_at") or not n.get("updated_at")}
    if not missing:
        return
    kinds = ("node.create", "run.publish", "node.update", "node.progress", "node.evidence.add", "attachment.added")
    marks = ",".join("?" for _ in kinds)
    query = "SELECT entity_id,kind,created_at FROM events WHERE project_id=? AND kind IN (" + marks + ")"
    # Sequence IDs order the audit even when imported ISO date strings use different offsets.
    created, updated = {}, {}
    ids = list(missing)
    for offset in range(0, len(ids), 200):
        batch = ids[offset:offset + 200]
        scoped = query + " AND entity_id IN (" + ",".join("?" for _ in batch) + ") ORDER BY entity_id, id"
        for entity_id, kind, at in connection.execute(scoped, [project["id"], *kinds, *batch]):
            if kind in ("node.create", "run.publish"):
                created.setdefault(entity_id, at)
            updated[entity_id] = at
    for entity_id,node in missing.items():
        if not node.get("created_at") and entity_id in created:
            node["created_at"] = created[entity_id]
        if not node.get("updated_at") and entity_id in updated:
            node["updated_at"] = updated[entity_id]
