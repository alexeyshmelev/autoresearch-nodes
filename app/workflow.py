"""Bounded research lookup and compact, durable publication receipts."""

import copy
import hashlib
import json

from .contracts import NODE_CONTENT_FIELDS
from .placement import place_node


RATED_FIELDS = {"title", "role", "body", "change_summary", "presentation", "metrics",
                "table", "fields", "links", "paths", "attachments", "image_url",
                "preview_url", "primary_attachment_id"}


def bounded_integer(value, label, default=0, maximum=None):
    from .store import APIError
    if value is None:
        return default
    try:
        if isinstance(value, bool) or isinstance(value, float):
            raise ValueError()
        result = int(value)
        if str(result) != str(value) or result < 0 or (maximum is not None and result > maximum):
            raise ValueError()
        return result
    except (TypeError, ValueError):
        raise APIError(400, "%s must be a nonnegative integer%s" %
                       (label, " at most %s" % maximum if maximum is not None else ""))


def page_limit(value, default=50):
    from .store import APIError
    result = bounded_integer(value, "limit", default, 200)
    if result == 0:
        raise APIError(400, "limit must be between 1 and 200")
    return result


def event_summary(event):
    payload = event.get("payload", {})
    changed = payload.get("changed_fields")
    if changed is None:
        data = payload.get("data", {})
        changed = sorted(key for key in data if key != "id") if isinstance(data, dict) else []
    result = {key: event.get(key) for key in
              ("id", "project_id", "entity_id", "kind", "actor", "created_at", "read_at", "acted_at")}
    result.update(summary=event.get("summary", "")[:1000], node_ids=payload.get("node_ids", []),
                  changed_fields=changed, response=(event.get("response") or "")[:1000])
    return result


def action_receipt(project, event, entity_id=None):
    entity_id = entity_id or (event or {}).get("entity_id")
    entity = next((item for collection in ("nodes", "edges", "groups", "questions", "resources")
                   for item in project[collection] if item["id"] == entity_id), None)
    result = {"project_id": project["id"], "project_revision": project["revision"],
              "entity": ({key: entity[key] for key in ("id", "number", "revision") if key in entity}
                         if entity else None),
              "event_ids": [event["id"]] if event else [],
              "event": event_summary(event) if event else None}
    return result


def mark_node_change(project, node, changed_fields, action, actor, now, base_revision=None, touch_activity=True):
    """Track known edits without inventing timestamps for historical records."""
    changed_fields = set(changed_fields) - {"id", "revision", "created_at", "updated_at", "field_revisions", "field_revision_base"}
    if actor == "agent" and action == "node.update" and changed_fields & RATED_FIELDS and "rating" in node:
        node.pop("rating")
        changed_fields.add("rating")
    if not changed_fields:
        return
    node.setdefault("field_revision_base", base_revision if base_revision is not None else node.get("revision", 1))
    revisions = node.setdefault("field_revisions", {})
    for key in changed_fields:
        revisions[key] = node["revision"]
    visual_fields = {"x", "y", "width", "height", "size", "group_id", "agent_activity", "rating", "dashboard_position"}
    if touch_activity and changed_fields - visual_fields:
        node["updated_at"] = now
        project["latest_research_activity"] = {"node_id": node["id"], "at": now, "action": action, "actor": actor}


def publish_run(store, project_id, data, actor, receipt_only=False, *, dashboard_layout=False):
    from .store import (APIError, find_entity, require_agent, require_object, require_text,
                        supported_fields, timestamp, validate_edge)
    with store.connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        project = store._load(connection, project_id)
        require_agent(actor)
        run_key = require_text(data.get("run_key"), "run_key", 500).strip()
        if not run_key or run_key != data.get("run_key"):
            raise APIError(400, "run_key must be nonempty and have no surrounding whitespace")
        fingerprint = hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()
        recorded = connection.execute("SELECT fingerprint, receipt FROM run_publications WHERE project_id = ? AND run_key = ?",
                                      (project_id, run_key)).fetchone()
        if recorded:
            receipt = json.loads(recorded["receipt"])
            if recorded["fingerprint"] != fingerprint:
                raise APIError(409, "This run_key was already published with different content", {"run_key": run_key, "receipt": receipt})
            if receipt_only:
                return receipt
            event = store._event_dict(connection.execute("SELECT * FROM events WHERE id = ? AND project_id = ?",
                                                        (receipt["event_ids"][0], project_id)).fetchone())
            return {"project": store._with_events(connection, project), "event": event, "receipt": receipt}
        existing = next((node for node in project["nodes"] if node.get("run_key") == run_key), None)
        if existing:
            raise APIError(409, "This run_key already identifies a saved card; inspect it before publishing", {
                "run_key": run_key, "entity_id": existing["id"], "number": existing.get("number"),
                "current_revision": existing.get("revision", 1)})
        title = require_text(data.get("title"), "title", 500).strip()
        folder = require_text(data.get("evidence_folder"), "evidence_folder", 10000).strip()
        if not title or not folder:
            raise APIError(400, "A run needs a title and an evidence_folder")
        sources = data.get("sources", [])
        if not isinstance(sources, list) or len(sources) > 100:
            raise APIError(400, "sources must contain at most 100 source references")
        resolved = []
        seen = set()
        for item in sources:
            supported_fields(item, {"source", "relation", "label", "proposed"}, "run source")
            source = find_entity(project, "nodes", item.get("source"))
            if source.get("paused") or source.get("deleted"):
                raise APIError(409, "A paused or deleted card is unavailable as a new run input", {"entity_id": source["id"]})
            edge = {**item, "source": source["id"], "relation": item.get("relation", "input"), "label": item.get("label", "uses")}
            validate_edge(edge, strict=True)
            identity = (source["id"], edge["relation"])
            if identity in seen:
                raise APIError(400, "Duplicate source relationship in publication")
            seen.add(identity)
            resolved.append(edge)
        node_data = copy.deepcopy(require_object(data.get("node", {}), "node"))
        supported_fields(node_data, NODE_CONTENT_FIELDS - {"id", "title"}, "publication node")
        if dashboard_layout:
            for field in ("x", "y", "group_id"):
                node_data.pop(field, None)
        node_data = store._resolve_node_references(project, "node.create", node_data)
        node_data.update(title=title)
        node_data.setdefault("role", "Experiment")
        paths = node_data.get("paths", [])
        if isinstance(paths, dict):
            paths = [{"label": key, "path": value} for key, value in paths.items()]
        if not isinstance(paths, list):
            raise APIError(400, "paths must be an array or a label-to-path object")
        folder_entry = {"label": "Evidence folder", "path": folder}
        if not any(path_value(item) == folder for item in paths):
            paths.append(folder_entry)
        node_data["paths"] = paths
        if "x" not in node_data and "y" not in node_data:
            placement = {"width": node_data.get("width", 340), "height": node_data.get("height", 280),
                         "group_id": node_data.get("group_id")}
            from .store import validate_geometry
            validate_geometry(placement)
            place_node(project, placement, [edge["source"] for edge in resolved])
            node_data.update(x=placement["x"], y=placement["y"])
        entity_id, _, _ = store._node_create(project, node_data, actor, None)
        node = find_entity(project, "nodes", entity_id)
        node["run_key"] = run_key
        edge_ids = []
        for edge in resolved:
            edge_id, _, _ = store._edge_create(project, {**edge, "target": entity_id}, actor, None)
            edge_ids.append(edge_id)
        now = timestamp()
        mark_node_change(project, node, node_data.keys() | {"run_key"}, "run.publish", actor, now, 1)
        event = store._event(connection, project_id, entity_id, "run.publish", actor, "Published " + title,
                             {"data": data, "node_ids": list(dict.fromkeys([entity_id] + [item["source"] for item in resolved])),
                              "edge_ids": edge_ids, "changed_fields": sorted(node_data.keys() | {"run_key"}), "entity_revision": 1})
        project["last_agent_update"] = now
        store._save(connection, project)
        receipt = action_receipt(project, event, entity_id)
        receipt.update(run_key=run_key, edge_ids=edge_ids)
        connection.execute("INSERT INTO run_publications VALUES (?, ?, ?, ?)",
                           (project_id, run_key, fingerprint, json.dumps(receipt)))
        if receipt_only:
            return receipt
        return {"project": store._with_events(connection, project), "event": event, "receipt": receipt}


def path_value(item):
    return item if isinstance(item, str) else item.get("path", item.get("value", "")) if isinstance(item, dict) else ""


def add_evidence(store, project, data, actor, expected):
    from .store import APIError, check_revision, find_entity, require_agent, validate_node
    require_agent(actor)
    if expected is None:
        raise APIError(400, "Evidence merges require expected_revision")
    node = find_entity(project, "nodes", data.get("id"))
    check_revision(node, expected)
    additions = {key: data[key] for key in ("paths", "links") if key in data}
    if not additions:
        raise APIError(400, "Supply paths or links to add")
    validate_node(additions, strict=True)
    merged = {"id": node["id"]}
    for key, values in additions.items():
        existing = copy.deepcopy(node.get(key, []))
        if isinstance(existing, dict):
            existing = [{"label": label, "path": value} for label, value in existing.items()]
        if isinstance(values, dict):
            values = [{"label": label, "path": value} for label, value in values.items()]
        identity = path_value if key == "paths" else lambda item: item.get("url", "")
        known = {identity(item) for item in existing}
        for item in values:
            if identity(item) not in known:
                existing.append(copy.deepcopy(item))
                known.add(identity(item))
        merged[key] = existing
    if "change_summary" in data:
        merged["change_summary"] = data["change_summary"]
    # Existing legacy extensions remain unchanged. Validate new entries above,
    # then apply the union without revalidating old extension fields as new writes.
    previous = copy.deepcopy(node)
    node.update(merged)
    node["revision"] += 1
    return node["id"], "Added evidence to " + node["title"], previous


def search_nodes(store, project_id, q="", run_key=None, status=None, source=None, evidence_path=None,
                 after=0, limit=50, include_archived=False):
    from .store import find_entity, require_text
    after, limit = bounded_integer(after, "after"), page_limit(limit)
    for label, value in (("q", q), ("run_key", run_key), ("status", status), ("source", source), ("evidence_path", evidence_path)):
        if value is not None:
            require_text(value, label, 1000)
    with store.connect() as connection:
        project = store._load(connection, project_id)
    source_targets = None
    if source:
        source_id = find_entity(project, "nodes", source, include_archived=True)["id"]
        source_targets = {edge["target"] for edge in project["edges"] if edge["source"] == source_id and not edge.get("archived")}
    groups_by_id = {group["id"]: group for group in project["groups"]}
    matches = []
    needle = q.casefold()
    for node in sorted(project["nodes"], key=lambda item: item["number"]):
        if node["number"] <= after or (not include_archived and (node.get("archived") or node.get("deleted"))):
            continue
        if run_key is not None and node.get("run_key") != run_key:
            continue
        if status is not None and node.get("status") != status:
            continue
        if source_targets is not None and node["id"] not in source_targets:
            continue
        candidates = [("title", node.get("title", "")), ("run_key", node.get("run_key", "")),
                      ("body", node.get("body", "")), ("change_summary", node.get("change_summary", ""))]
        paths = node.get("paths", [])
        paths = list(paths.values()) if isinstance(paths, dict) else [path_value(item) for item in paths]
        if evidence_path is not None and not any(evidence_path.casefold() in path.casefold() for path in paths):
            continue
        candidates += [("paths", value) for value in paths]
        candidates += [("tags", str(value)) for value in node.get("tags", [])]
        for key in ("metrics", "fields"):
            candidates += [(key, "%s %s" % (item.get("label", ""), item.get("value", ""))) for item in node.get(key, [])]
        group = groups_by_id.get(node.get("group_id"))
        if group:
            candidates.append(("group", group.get("title", "")))
        match = next(((field, str(value)) for field, value in candidates if needle in str(value).casefold()), None)
        if needle == "#" + str(node["number"]):
            match = ("number", "#" + str(node["number"]))
        elif needle == node["id"].casefold():
            match = ("id", node["id"])
        if needle and not match:
            continue
        if evidence_path is not None and not needle:
            match = ("paths", next(path for path in paths if evidence_path.casefold() in path.casefold()))
        field, value = match or ("title", node.get("title", ""))
        position = value.casefold().find(needle or (evidence_path or "").casefold())
        start = max(0, position - 80)
        item = {key: node.get(key) for key in ("id", "number", "title", "status", "revision", "run_key", "group_id", "created_at", "updated_at")}
        item["title"], item["status"] = str(item["title"] or "")[:500], str(item["status"] or "")[:100]
        item.update(archived=bool(node.get("archived")), match={"field": field, "text": value[start:start + 240]})
        matches.append(item)
        if len(matches) > limit:
            break
    return {"nodes": matches[:limit], "has_more": len(matches) > limit,
            "next_cursor": matches[min(len(matches), limit) - 1]["number"] if matches else after,
            "project_revision": project["revision"]}


def node_inputs(store, project_id, reference, after=0, limit=50):
    from .store import find_entity
    after, limit = bounded_integer(after, "after"), page_limit(limit)
    with store.connect() as connection:
        project = store._load(connection, project_id)
    node = find_entity(project, "nodes", reference, include_archived=True)
    by_id = {item["id"]: item for item in project["nodes"]}
    edges = [edge for edge in project["edges"] if edge["target"] == node["id"] and not edge.get("archived")]
    inputs = []
    for edge in edges[after:after + limit]:
        source = by_id.get(edge["source"])
        reason = "missing" if not source else "archived" if source.get("archived") else "deleted" if source.get("deleted") else "paused" if source.get("paused") else None
        inputs.append({"edge": {key: edge.get(key) for key in ("id", "revision", "relation", "label", "proposed")},
                       "source": ({key: source.get(key) for key in ("id", "number", "title", "status", "revision", "run_key")} if source else {"id": edge["source"]}),
                       "eligible": reason is None, "ineligible_reason": reason})
        if source:
            inputs[-1]["source"]["title"] = str(source.get("title", ""))[:500]
            inputs[-1]["source"]["status"] = str(source.get("status", ""))[:100]
    card = {key: copy.deepcopy(node.get(key)) for key in
            ("id", "number", "title", "status", "revision", "run_key", "created_at", "updated_at", "observed_at")}
    card["title"], card["status"] = str(card["title"] or "")[:500], str(card["status"] or "")[:100]
    paths = node.get("paths", [])
    paths = [{"label": key, "path": value} for key, value in paths.items()] if isinstance(paths, dict) else paths
    card.update(paths=copy.deepcopy(paths[:50]), links=copy.deepcopy(node.get("links", [])[:50]))
    return {"node": card, "evidence_truncated": len(paths) > 50 or len(node.get("links", [])) > 50,
            "inputs": inputs, "next_cursor": after + len(inputs),
            "has_more": after + len(inputs) < len(edges), "project_revision": project["revision"]}


def event_page(store, project_id, after=0, limit=100, through=None, actor=None, node=None,
               pending=False, unresolved=False, summary=True):
    from .store import APIError, find_entity
    after, limit = bounded_integer(after, "after"), page_limit(limit, 100)
    if actor is not None and actor not in ("user", "agent", "dashboard"):
        raise APIError(400, "actor must be user, agent or dashboard")
    if pending and unresolved:
        raise APIError(400, "Use pending or unresolved, not both")
    with store.connect() as connection:
        connection.execute("BEGIN")
        if not connection.execute("SELECT 1 FROM projects WHERE id = ?", (project_id,)).fetchone():
            raise APIError(404, "Project was not found")
        maximum = connection.execute("SELECT COALESCE(MAX(id), 0) FROM events WHERE project_id = ?", (project_id,)).fetchone()[0]
        through = bounded_integer(through, "through", maximum)
        if through > maximum or after > through:
            raise APIError(400, "Event cursor is outside the current project history")
        where = ["project_id = ?", "id > ?", "id <= ?"]
        params = [project_id, after, through]
        if pending or unresolved:
            where += ["actor = 'user'", "read_at IS NULL" if pending else "acted_at IS NULL"]
        if actor:
            where.append("actor = ?")
            params.append(actor)
        if node:
            node_id = find_entity(store._load(connection, project_id), "nodes", node, include_archived=True)["id"]
            where.append("(entity_id = ? OR EXISTS (SELECT 1 FROM json_each(events.payload, '$.node_ids') WHERE value = ?))")
            params.extend([node_id, node_id])
        columns = "*"
        if summary:
            columns = """id, project_id, entity_id, kind, actor, substr(summary, 1, 1000) AS summary,
                created_at, read_at, acted_at, substr(response, 1, 1000) AS response,
                json_object('node_ids', json(COALESCE(json_extract(payload, '$.node_ids'), '[]')),
                  'changed_fields', json(COALESCE(json_extract(payload, '$.changed_fields'),
                    (SELECT json_group_array(key) FROM json_each(events.payload, '$.data') WHERE key != 'id')))) AS payload"""
        rows = connection.execute("SELECT " + columns + " FROM events WHERE " + " AND ".join(where) + " ORDER BY id LIMIT ?",
                                  params + [limit + 1]).fetchall()
        events = [store._event_dict(row) for row in rows[:limit]]
        if summary:
            events = [event_summary(event) for event in events]
        has_more = len(rows) > limit
        return {"events": events, "has_more": has_more, "through": through,
                "next_cursor": events[-1]["id"] if has_more else through}


def get_event(store, project_id, event_id):
    from .store import APIError
    event_id = bounded_integer(event_id, "event_id")
    with store.connect() as connection:
        row = connection.execute("SELECT * FROM events WHERE project_id = ? AND id = ?", (project_id, event_id)).fetchone()
        if row is None:
            raise APIError(404, "Event was not found")
        return store._event_dict(row)
