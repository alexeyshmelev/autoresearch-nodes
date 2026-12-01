"""Maintain live discussion and notification receipts using the workspace audit."""

import json

from .store import APIError, supported_fields, timestamp


DEFAULT_ANSWERS = ["Yes", "No", "Not sure"]
MAX_MESSAGE_LENGTH = 4000
MAX_OPEN_QUESTIONS = 64
RECENT_MESSAGES = 200
RECENT_QUESTIONS = 60
INBOX_PAGE = 30


def install(connection):
    connection.executescript("""
        CREATE INDEX IF NOT EXISTS events_agent_inbox ON events(project_id, id)
            WHERE actor = 'agent' AND kind IN ('comment.add', 'question.create') AND read_at IS NULL;
        CREATE INDEX IF NOT EXISTS events_question_resolution ON events(project_id, entity_id, id)
            WHERE kind IN ('question.answer', 'question.close');
    """)


def require_project(connection, project_id):
    if not connection.execute("SELECT 1 FROM projects WHERE id = ?", (project_id,)).fetchone():
        raise APIError(404, "Project was not found")


def inbox(store, project_id):
    where = """
        item.project_id = ? AND item.actor = 'agent'
        AND item.kind IN ('comment.add', 'question.create') AND item.read_at IS NULL
        AND (item.kind = 'comment.add' OR NOT EXISTS (
            SELECT 1 FROM events AS resolution WHERE resolution.project_id = item.project_id
            AND resolution.entity_id = item.entity_id AND resolution.id > item.id
            AND resolution.kind IN ('question.answer', 'question.close')
        ))
    """
    with store.connect() as db:
        db.execute("BEGIN")
        require_project(db, project_id)
        count = db.execute("SELECT count(*) FROM events AS item WHERE " + where, (project_id,)).fetchone()[0]
        rows = db.execute(
            "SELECT id, entity_id, kind, created_at, summary, payload FROM events AS item WHERE "
            + where + " ORDER BY id DESC LIMIT ?", (project_id, INBOX_PAGE),
        ).fetchall()
    items = []
    for row in rows:
        payload = json.loads(row["payload"])
        data = payload.get("data")
        if not isinstance(data, dict):
            data = payload
        question = row["kind"] == "question.create"
        items.append({
            "id": row["id"], "created_at": row["created_at"],
            "node_id": data.get("node_id") if question else row["entity_id"],
            "question_id": row["entity_id"] if question else None,
            "text": str(data.get("prompt" if question else "body") or row["summary"])[:MAX_MESSAGE_LENGTH],
        })
    return {"unread_count": count, "items": items}


def mark_inbox_read(store, project_id, data):
    supported_fields(data, {"ids"}, "inbox receipt")
    ids = data.get("ids")
    if not isinstance(ids, list) or not 1 <= len(ids) <= INBOX_PAGE or any(
        type(item) is not int or not 1 <= item <= 2**63 - 1 for item in ids
    ):
        raise APIError(400, "Supply up to 30 message or question event IDs")
    ids = set(ids)
    with store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        require_project(db, project_id)
        placeholders = ",".join("?" for _ in ids)
        condition = ("project_id = ? AND actor = 'agent' AND kind IN ('comment.add', 'question.create') "
                     "AND id IN (" + placeholders + ")")
        parameters = [project_id, *ids]
        rows = db.execute("SELECT id, entity_id, kind, read_at FROM events WHERE " + condition, parameters).fetchall()
        if len(rows) != len(ids):
            raise APIError(400, "Choose agent messages from this project")
        if any(row["read_at"] is None for row in rows):
            now = timestamp()
            db.execute("UPDATE events SET read_at = ? WHERE read_at IS NULL AND " + condition, [now, *parameters])
            if any(row["kind"] == "comment.add" and row["read_at"] is None for row in rows):
                project = store._load(db, project_id)
                for node in project["nodes"]:
                    for comment in node.get("comments", []):
                        if comment.get("event_id") in ids and comment.get("author") == "agent":
                            comment["read_at"] = comment.get("read_at") or now
                compact_discussion(project)
                store._save(db, project)
    return inbox(store, project_id)


def compact_discussion(project):
    """Keep a bounded working copy of settled exchanges whose text is in the audit."""
    settled = sorted(
        comment["event_id"] for node in project["nodes"] for comment in node.get("comments", [])
        if comment.get("in_history") and type(comment.get("event_id")) is int
        and (comment.get("read_at") if comment.get("author") == "agent" else comment.get("acted_at"))
    )
    discard = set(settled[:-RECENT_MESSAGES])
    if discard:
        for node in project["nodes"]:
            comments = node.get("comments", [])
            kept = [comment for comment in comments if comment.get("event_id") not in discard]
            if len(kept) != len(comments):
                node["comments"] = kept
                node["revision"] += 1
    resolved = sorted(
        (question["created_event_id"], question["id"]) for question in project["questions"]
        if type(question.get("created_event_id")) is int
        and (question.get("closed_event_id") or (question.get("answer_receipt") or {}).get("acted_at"))
    )
    discard = {question_id for _, question_id in resolved[:-RECENT_QUESTIONS]}
    if discard:
        project["questions"] = [question for question in project["questions"] if question["id"] not in discard]
