"""Transactional local project records and explicit supervisor acknowledgments."""

import copy
from contextlib import contextmanager
import json
import math
import mimetypes
import os
from pathlib import Path
import shutil
import sqlite3
from datetime import datetime, timezone
from uuid import uuid4
from urllib.parse import urlsplit

from .fields import FIELD_KINDS, PRESENTATIONS


KINDS = {"research", "competition", "application"}
NODE_TYPES = {"card", "overview", "experiment", "note", "data", "reference", "file"}
EDGE_RELATIONS = {"input", "ancestry", "guidance", "evidence"}
ANCHOR_SIDES = {"top", "right", "bottom", "left"}
USER_NODE_FIELDS = {"id", "x", "y", "width", "height", "size", "group_id"}
AGENT_EXECUTION_FIELDS = {"metrics", "progress", "observed_at", "agent_activity", "host_id", "baseline_id", "parent_id", "change_summary"}
MAX_UPLOAD = 32 * 1024 * 1024


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class APIError(Exception):
    def __init__(self, status, message, details=None):
        super().__init__(message)
        self.status = status
        self.message = message
        self.details = details


def require_object(value, label="data"):
    if not isinstance(value, dict):
        raise APIError(400, "%s must be an object" % label)
    return value


def require_text(value, label, maximum=100000):
    if not isinstance(value, str) or len(value) > maximum:
        raise APIError(400, "%s must be text of at most %d characters" % (label, maximum))
    return value


def validate_json(value):
    try:
        json.dumps(value, allow_nan=False)
    except (ValueError, TypeError, RecursionError):
        raise APIError(400, "Values must be finite JSON data")


def validate_geometry(data):
    for key in ("x", "y", "width", "height", "zoom"):
        if key not in data:
            continue
        value = data[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise APIError(400, "%s must be a finite number" % key)
        if key in {"width", "height", "zoom"} and value <= 0:
            raise APIError(400, "%s must be positive" % key)
        if abs(value) > 10000000:
            raise APIError(400, "%s is outside the supported canvas range" % key)


def require_agent(actor):
    if actor != "agent":
        raise APIError(403, "This update requires an explicit agent action")


def validate_timestamp(value, label="observed_at"):
    require_text(value, label, 100)
    try:
        observed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if observed.tzinfo is None:
            raise ValueError("Timezone required")
    except ValueError:
        raise APIError(400, "%s must be an ISO timestamp with a timezone" % label)


def validate_url(value):
    require_text(value, "url", 10000)
    if value.startswith("/") and not value.startswith("//"):
        return
    try:
        parsed = urlsplit(value)
        valid = parsed.scheme in {"http", "https"} and bool(parsed.hostname)
    except ValueError:
        valid = False
    if not valid:
        raise APIError(400, "URLs must use HTTP, HTTPS or an application-relative path")


def validate_node(data):
    validate_geometry(data)
    for key in ("title", "body", "status", "size", "role", "change_summary"):
        if key in data:
            require_text(data[key], key)
    for key in ("group_id", "host_id", "baseline_id", "parent_id"):
        if key in data and data[key] is not None:
            require_text(data[key], key, 300)
    if "presentation" in data and data["presentation"] not in tuple(PRESENTATIONS):
        raise APIError(400, "Presentation must be metrics, table, image or summary")
    if data.get("primary_attachment_id") is not None:
        require_text(data["primary_attachment_id"], "primary_attachment_id", 200)
    if "paused" in data and not isinstance(data["paused"], bool):
        raise APIError(400, "paused must be a boolean")
    if "table" in data and data["table"] is not None:
        validate_table(data["table"])
    if data.get("replay") is not None:
        replay = require_object(data["replay"], "replay")
        if replay.get("kind") != "recorded":
            raise APIError(400, "Replay must identify recorded evidence")
        frames = replay.get("frames")
        if not isinstance(frames, list) or not 1 <= len(frames) <= 10000:
            raise APIError(400, "Recorded replay needs between 1 and 10000 frames")
        for frame in frames:
            require_object(frame, "replay frame")
            validate_timestamp(frame.get("recorded_at"), "recorded_at")
            require_text(frame.get("run_id", ""), "run_id", 500)
            require_text(frame.get("phase", ""), "phase", 100)
            validate_node({key: frame[key] for key in ("metrics", "progress") if key in frame})
        cursor = replay.get("cursor", 0)
        if isinstance(cursor, bool) or not isinstance(cursor, int) or not 0 <= cursor < len(frames):
            raise APIError(400, "Replay cursor must identify a recorded frame")
        if "playing" in replay and not isinstance(replay["playing"], bool):
            raise APIError(400, "Replay playing must be a boolean")
    if "url" in data and data["url"]:
        validate_url(data["url"])
    if data.get("observed_at") is not None:
        validate_timestamp(data["observed_at"])
    if data.get("agent_activity") is not None:
        activity = require_object(data["agent_activity"], "agent_activity")
        if activity.get("state") not in ("responding", "idle"):
            raise APIError(400, "Agent activity state must be responding or idle")
        validate_timestamp(activity.get("observed_at"), "agent_activity observed_at")
    for key in ("metrics", "fields", "tags", "attachments", "comments", "links"):
        if key not in data:
            continue
        if not isinstance(data[key], list):
            raise APIError(400, "%s must be an array" % key)
        for item in data[key]:
            if key == "tags":
                require_text(item, "tag", 500)
                continue
            require_object(item, key + " item")
            if key in {"metrics", "fields"}:
                require_text(item.get("label", ""), "label", 500)
                if isinstance(item.get("value"), (dict, list)):
                    raise APIError(400, "Metric and field values must be scalar values")
                if key == "fields" and "kind" in item:
                    require_text(item["kind"], "field kind", 100)
            if key == "metrics":
                trend = item.get("trend", [])
                if not isinstance(trend, list) or any(isinstance(point, bool) or not isinstance(point, (int, float))
                                                       or not math.isfinite(point) for point in trend):
                    raise APIError(400, "Metric trends must be arrays of finite numbers")
                require_text(item.get("unit", ""), "unit", 200)
                if "baseline_value" in item:
                    value = item["baseline_value"]
                    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                        raise APIError(400, "Metric baseline_value must be a finite number")
                if "baseline_label" in item:
                    require_text(item["baseline_label"], "baseline_label", 500)
            if key == "attachments":
                require_text(item.get("name"), "attachment name", 500)
                require_text(item.get("mime", "application/octet-stream"), "attachment mime", 200)
                validate_url(item.get("url"))
            if key == "comments":
                require_text(item.get("body"), "comment body")
                require_text(item.get("author", "agent"), "comment author", 200)
            if key == "links":
                require_text(item.get("label", ""), "link label", 500)
                validate_url(item.get("url"))
    if "progress" in data and data["progress"] is not None:
        progress = require_object(data["progress"], "progress")
        for key in ("current", "total"):
            value = progress.get(key)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
                raise APIError(400, "Progress current and total must be nonnegative finite numbers")
        require_text(progress.get("label", ""), "progress label", 500)


def validate_table(value):
    table = require_object(value, "table")
    columns, rows = table.get("columns"), table.get("rows")
    if not isinstance(columns, list) or not 1 <= len(columns) <= 100:
        raise APIError(400, "A table needs between 1 and 100 columns")
    if not isinstance(rows, list) or len(rows) > 10000:
        raise APIError(400, "Table rows must be an array of at most 10000 records")
    keys = set()
    for column in columns:
        require_object(column, "column")
        key = require_text(column.get("key"), "column key", 100)
        if not key or key in keys or key in {"__proto__", "constructor", "prototype"}:
            raise APIError(400, "Table column keys must be unique, nonempty data keys")
        keys.add(key)
        require_text(column.get("label", key), "column label", 500)
        if "kind" in column and column["kind"] not in ("text", "number", "boolean", "link", "image", "markdown"):
            raise APIError(400, "Unknown table column kind")
    for row in rows:
        require_object(row, "table row")
        if set(row) - keys:
            raise APIError(400, "Table rows must use declared column keys")
        for cell in row.values():
            if isinstance(cell, (list, dict)):
                raise APIError(400, "Table cells must be text, numbers, booleans or null")
            if isinstance(cell, str):
                require_text(cell, "table cell", 100000)


def assign_node_numbers(project):
    """Assign missing legacy numbers in stored order while keeping the high-water mark."""
    used = set()
    missing = []
    for node in project.get("nodes", []):
        number = node.get("number")
        if isinstance(number, int) and not isinstance(number, bool) and number > 0 and number not in used:
            used.add(number)
        else:
            missing.append(node)
    recorded_next = project.get("next_node_number", 1)
    if isinstance(recorded_next, bool) or not isinstance(recorded_next, int) or recorded_next < 1:
        recorded_next = 1
    next_number = max(recorded_next, max(used, default=0) + 1)
    changed = bool(missing) or project.get("next_node_number") != next_number
    for node in missing:
        node["number"] = next_number
        next_number += 1
    project["next_node_number"] = next_number
    return changed


def validate_question(data):
    require_text(data.get("prompt"), "prompt")
    if data.get("node_id") is not None:
        require_text(data["node_id"], "node_id", 200)
    for key in ("options", "examples"):
        values = data.get(key, [])
        if not isinstance(values, list):
            raise APIError(400, "%s must be an array" % key)
        for item in values:
            if isinstance(item, str):
                continue
            require_object(item, key + " item")
            for field in ("label", "text", "body"):
                if field in item:
                    require_text(item[field], field)


def validate_resource(data):
    for key in ("id", "name", "kind", "connection", "location", "address", "observed_at", "allocation"):
        if key in data:
            require_text(data[key], key, 10000)
    if "observed_at" in data:
        validate_timestamp(data["observed_at"])
    for key in ("cpu_percent", "memory_used_gb", "memory_total_gb"):
        if key in data:
            value = data[key]
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
                raise APIError(400, "%s must be a nonnegative finite number" % key)
    if "gpu" in data:
        gpu = require_object(data["gpu"], "gpu")
        require_text(gpu.get("name", ""), "gpu name", 500)
        for key in ("free", "total"):
            value = gpu.get(key)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise APIError(400, "GPU free and total counts must be nonnegative integers")
        if gpu["free"] > gpu["total"]:
            raise APIError(400, "Free GPUs cannot exceed the reported total")


def validate_edge(data):
    if "relation" in data and data["relation"] not in tuple(EDGE_RELATIONS):
        raise APIError(400, "Unknown edge relation")
    for key in ("source_anchor", "target_anchor"):
        if key not in data or data[key] is None:
            continue
        anchor = require_object(data[key], key)
        if anchor.get("side") not in tuple(ANCHOR_SIDES):
            raise APIError(400, "Anchor side must be top, right, bottom or left")
        offset = anchor.get("offset")
        if isinstance(offset, bool) or not isinstance(offset, (int, float)) or not math.isfinite(offset) or not 0 <= offset <= 1:
            raise APIError(400, "Anchor offset must be a finite number between zero and one")


def find_entity(project, collection, entity_id, include_archived=False):
    if collection == "nodes" and isinstance(entity_id, str) and entity_id.startswith("#"):
        try:
            number = int(entity_id[1:])
        except ValueError:
            raise APIError(400, "A numbered card reference uses # followed by its positive number")
        entity_id = next((node["id"] for node in project["nodes"] if node.get("number") == number), None)
    for entity in project[collection]:
        if entity["id"] == entity_id and (include_archived or not entity.get("archived")):
            return entity
    raise APIError(404, "%s item was not found" % collection)


def check_revision(entity, expected):
    if expected is None:
        return
    if isinstance(expected, bool) or not isinstance(expected, int):
        raise APIError(400, "expected_revision must be an integer")
    if entity.get("revision", 1) != expected:
        raise APIError(409, "This item changed while you were editing it", {
            "entity_id": entity["id"], "current_revision": entity.get("revision", 1)
        })


class Store:
    def __init__(self, runtime_dir):
        self.runtime_dir = Path(runtime_dir).resolve()
        self.runtime_dir.mkdir(parents=True, exist_ok=True)
        self.attachments_dir = self.runtime_dir / "attachments"
        self.attachments_dir.mkdir(exist_ok=True)
        self.database_path = self.runtime_dir / "autoresearch.sqlite3"
        with self.connect() as connection:
            connection.executescript("""
                PRAGMA journal_mode = WAL;
                CREATE TABLE IF NOT EXISTS projects (
                    id TEXT PRIMARY KEY,
                    document TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id TEXT NOT NULL REFERENCES projects(id),
                    entity_id TEXT,
                    kind TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    read_at TEXT,
                    acted_at TEXT,
                    response TEXT
                );
                CREATE INDEX IF NOT EXISTS events_project ON events(project_id, id);
                CREATE TABLE IF NOT EXISTS attachments (
                    id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL REFERENCES projects(id),
                    name TEXT NOT NULL,
                    mime TEXT NOT NULL,
                    size INTEGER NOT NULL,
                    storage_name TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
            """)
            connection.execute("BEGIN IMMEDIATE")
            for row in connection.execute("SELECT id, document FROM projects").fetchall():
                project = json.loads(row["document"])
                if assign_node_numbers(project):
                    self._save(connection, project)

    @contextmanager
    def connect(self):
        connection = sqlite3.connect(str(self.database_path), timeout=15)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 15000")
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def _load(self, connection, project_id):
        row = connection.execute("SELECT document FROM projects WHERE id = ?", (project_id,)).fetchone()
        if row is None:
            raise APIError(404, "Project was not found")
        return json.loads(row["document"])

    def _save(self, connection, project):
        project["revision"] += 1
        project["updated_at"] = timestamp()
        connection.execute("UPDATE projects SET document = ?, updated_at = ? WHERE id = ?", (
            json.dumps(project, ensure_ascii=False, allow_nan=False), project["updated_at"], project["id"]
        ))

    def _event(self, connection, project_id, entity_id, kind, actor, summary, payload=None, **receipts):
        payload = copy.deepcopy(payload or {})
        payload.setdefault("node_ids", [])
        cursor = connection.execute("""
            INSERT INTO events (project_id, entity_id, kind, actor, summary, payload,
                                created_at, read_at, acted_at, response)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (project_id, entity_id, kind, actor, summary, json.dumps(payload, ensure_ascii=False),
              receipts.get("created_at") or timestamp(), receipts.get("read_at"),
              receipts.get("acted_at"), receipts.get("response")))
        return self._event_dict(connection.execute("SELECT * FROM events WHERE id = ?", (cursor.lastrowid,)).fetchone())

    @staticmethod
    def _event_dict(row):
        result = dict(row)
        result["payload"] = json.loads(result["payload"])
        return result

    def _with_events(self, connection, project):
        rows = connection.execute("""
            SELECT * FROM events WHERE project_id = ? AND
              ((actor = 'user' AND acted_at IS NULL) OR id IN
                (SELECT id FROM events WHERE project_id = ? ORDER BY id DESC LIMIT 100))
            ORDER BY id DESC
        """, (project["id"], project["id"])).fetchall()
        project["events"] = [self._event_dict(row) for row in rows]
        project["pending_count"] = sum(event["actor"] == "user" and event["read_at"] is None
                                       for event in project["events"])
        project["unresolved_count"] = sum(event["actor"] == "user" and event["acted_at"] is None
                                          for event in project["events"])
        return project

    def list_projects(self):
        with self.connect() as connection:
            projects = [json.loads(row["document"]) for row in connection.execute("SELECT document FROM projects ORDER BY rowid")]
        keys = ("id", "name", "kind", "description", "demo", "updated_at", "revision")
        projects.sort(key=lambda project: not (project.get("evidence_demo") or project.get("demo_revision") == 3))
        return [{key: project.get(key) for key in keys} for project in projects]

    def get_project(self, project_id):
        with self.connect() as connection:
            connection.execute("BEGIN")
            return self._with_events(connection, self._load(connection, project_id))

    def get_node(self, project_id, reference):
        with self.connect() as connection:
            return copy.deepcopy(find_entity(self._load(connection, project_id), "nodes", reference, include_archived=True))

    def events(self, project_id, pending=False, unresolved=False):
        with self.connect() as connection:
            self._load(connection, project_id)
            query = "SELECT * FROM events WHERE project_id = ?"
            if pending:
                query += " AND actor = 'user' AND read_at IS NULL"
            elif unresolved:
                query += " AND actor = 'user' AND acted_at IS NULL"
            rows = connection.execute(query + " ORDER BY id DESC", (project_id,)).fetchall()
            return [self._event_dict(row) for row in rows]

    @staticmethod
    def _normalize_project(project):
        project = copy.deepcopy(project)
        project.setdefault("id", uuid4().hex)
        project.setdefault("kind", "research")
        project.setdefault("description", "")
        project.setdefault("demo", False)
        project.setdefault("settings", {"language": "English", "reduce_motion": False})
        project.setdefault("viewport", {"x": 60, "y": 80, "zoom": 0.85})
        project.setdefault("revision", 1)
        project.setdefault("updated_at", timestamp())
        for collection in ("nodes", "edges", "groups", "resources", "questions"):
            project.setdefault(collection, [])
            for entity in project[collection]:
                entity.setdefault("id", uuid4().hex)
                entity.setdefault("revision", 1)
        for node in project["nodes"]:
            node.setdefault("attachments", [])
            node.setdefault("comments", [])
        assign_node_numbers(project)
        return project

    def create_project(self, name, kind="research", description=""):
        name = require_text(name, "name", 300).strip()
        if not name:
            raise APIError(400, "Give the project a name")
        if not isinstance(kind, str) or kind not in KINDS:
            raise APIError(400, "Unknown project kind")
        require_text(description, "description")
        project = self._normalize_project({
            "name": name, "kind": kind, "description": description,
            "nodes": [{"id": uuid4().hex, "type": "card", "role": "Project", "title": name,
                       "body": description or "Add your objective, then connect the work that will answer it.",
                       "x": 100, "y": 100, "width": 360, "height": 280, "size": "medium",
                       "status": "planned", "metrics": [], "fields": [], "tags": []}],
            "questions": [{"id": uuid4().hex, "prompt": "What outcome would make this project successful?",
                           "options": [], "status": "open", "topic": "Objective"}]
        })
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute("INSERT INTO projects VALUES (?, ?, ?, ?)", (
                project["id"], json.dumps(project), timestamp(), project["updated_at"]
            ))
            self._event(connection, project["id"], project["id"], "project.created", "user", "Created project " + name,
                        {"node_ids": [project["nodes"][0]["id"]]})
        return self.get_project(project["id"])

    def ensure_demo_projects(self):
        from .demo import build_projects
        for source in build_projects():
            source = copy.deepcopy(source)
            initial_events = source.pop("initial_events", [])
            project = self._normalize_project(source)
            project["demo"] = True
            with self.connect() as connection:
                connection.execute("BEGIN IMMEDIATE")
                existing = connection.execute("SELECT 1 FROM projects WHERE id = ?", (project["id"],)).fetchone()
                if existing:
                    continue
                connection.execute("INSERT INTO projects VALUES (?, ?, ?, ?)", (
                    project["id"], json.dumps(project), timestamp(), project["updated_at"]
                ))
                self._seed_events(connection, project, initial_events)
                connection.execute("UPDATE projects SET document = ? WHERE id = ?", (json.dumps(project), project["id"]))

    def _seed_events(self, connection, project, initial_events):
        for source in initial_events:
            payload = copy.deepcopy(source.get("payload", {}))
            payload["node_ids"] = self._event_node_ids(project, {"entity_id": source.get("entity_id"), "payload": payload})
            event = self._event(connection, project["id"], source.get("entity_id"), source.get("kind", "note.created"),
                                source.get("actor", "user"), source.get("summary", "Sample feedback"), payload,
                                created_at=source.get("created_at"), read_at=source.get("read_at"),
                                acted_at=source.get("acted_at"), response=source.get("response"))
            if payload.get("comment_id"):
                for node in project["nodes"]:
                    for comment in node.get("comments", []):
                        if comment["id"] == payload["comment_id"]:
                            comment["event_id"] = event["id"]
                            comment["read_at"] = event["read_at"]
                            comment["acted_at"] = event["acted_at"]

    @staticmethod
    def _event_node_ids(project, event):
        payload = event["payload"]
        if isinstance(payload, str):
            payload = json.loads(payload)
        known_ids = {node["id"] for node in project["nodes"]}
        node_ids = [node_id for node_id in payload.get("node_ids", []) if node_id in known_ids]
        if event["entity_id"] in known_ids:
            node_ids.append(event["entity_id"])
        question = next((item for item in project["questions"] if item["id"] == event["entity_id"]), None)
        if question and question.get("node_id") in known_ids:
            node_ids.append(question["node_id"])
        return list(dict.fromkeys(node_ids))

    def apply_action(self, project_id, action, data=None, actor="user", expected_revision=None):
        require_text(action, "action", 100)
        data = require_object(data if data is not None else {})
        validate_json(data)
        if actor not in {"user", "agent"}:
            raise APIError(400, "actor must be user or agent")
        handlers = {
            "node.create": self._node_create, "node.update": self._node_update,
            "node.archive": self._node_archive, "edge.create": self._edge_create,
            "node.set_paused": self._node_set_paused,
            "edge.delete": self._edge_delete, "group.create": self._group_create,
            "group.update": self._group_update, "group.delete": self._group_delete,
            "project.update": self._project_update, "comment.add": self._comment_add,
            "hold.request": self._hold_request, "question.answer": self._question_answer,
            "question.create": self._question_create, "resource.upsert": self._resource_upsert,
            "layout.update": self._layout_update,
            "attachment.remove": self._attachment_remove,
            "attachment.preview_request": self._attachment_preview_request,
            "attachment.preview_ready": self._attachment_preview_ready,
        }
        if action != "event.ack" and action not in handlers:
            raise APIError(400, "Unknown action")
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            project = self._load(connection, project_id)
            data = self._resolve_node_references(project, action, data)
            if action == "event.ack":
                event = self._acknowledge(connection, project, data, actor)
                if event is None:
                    return {"project": self._with_events(connection, project), "event": None}
            else:
                entity_id, summary, previous = handlers[action](project, data, actor, expected_revision)
                event = None
                if action != "project.update" or set(data) != {"viewport"}:
                    event = self._event(connection, project_id, entity_id, action, actor, summary,
                                        {"data": data, "previous": previous,
                                         "node_ids": self._action_node_ids(project, action, data, entity_id, previous)})
                if action == "comment.add":
                    node = find_entity(project, "nodes", entity_id)
                    node["comments"][-1]["event_id"] = event["id"]
                if action == "attachment.preview_request":
                    node = find_entity(project, "nodes", entity_id)
                    attachment = next(item for item in node["attachments"] if item["id"] == data["attachment_id"])
                    attachment["preview_event_id"] = event["id"]
                if action == "question.answer":
                    question = find_entity(project, "questions", entity_id)
                    if question.get("node_id"):
                        node = find_entity(project, "nodes", question["node_id"], include_archived=True)
                        node["comments"][-1]["event_id"] = event["id"]
            if actor == "agent":
                project["last_agent_update"] = timestamp()
            self._save(connection, project)
            result = {"project": self._with_events(connection, project), "event": event}
        return result

    @staticmethod
    def _action_node_ids(project, action, data, entity_id, previous):
        if action.startswith(("node.", "attachment.")) or action in {"comment.add", "hold.request"}:
            return [entity_id]
        if action.startswith("edge."):
            edge = previous if action == "edge.delete" else data
            return list(dict.fromkeys([edge["source"], edge["target"]]))
        if action.startswith("group."):
            node_ids = [node["id"] for node in project["nodes"] if node.get("group_id") == entity_id]
            return list(dict.fromkeys(node_ids + (previous or {}).get("node_ids", [])))
        if action == "layout.update":
            node_ids = [node["id"] for node in data.get("nodes", [])]
            group_ids = {group["id"] for group in data.get("groups", [])}
            node_ids.extend(node["id"] for node in project["nodes"] if node.get("group_id") in group_ids)
            return list(dict.fromkeys(node_ids))
        if action.startswith("question."):
            question = find_entity(project, "questions", entity_id)
            return [question["node_id"]] if question.get("node_id") else []
        if action == "resource.upsert":
            return [node["id"] for node in project["nodes"] if node.get("host_id") == entity_id]
        return []

    @staticmethod
    def _resolve_node_references(project, action, data):
        data = copy.deepcopy(data)
        keys = {"node_id", "baseline_id", "parent_id", "source", "target"}
        if (action.startswith("node.") and action != "node.create") or action in {"hold.request", "comment.add"}:
            keys.add("id")
        def resolve(value):
            if isinstance(value, str) and value.startswith("#"):
                return find_entity(project, "nodes", value, include_archived=True)["id"]
            return value
        for key in keys & data.keys():
            data[key] = resolve(data[key])
        for key in ("nodes", "members"):
            if isinstance(data.get(key), list):
                for item in data[key]:
                    if isinstance(item, dict) and "id" in item:
                        item["id"] = resolve(item["id"])
        return data

    def _node_create(self, project, data, actor, expected):
        if set(data) & {"number", "paused", "paused_at", "paused_by"}:
            raise APIError(400, "Card numbers and planning pauses use server-managed fields")
        if actor == "user" and set(data) & AGENT_EXECUTION_FIELDS:
            raise APIError(403, "The agent records measurements, execution state and ancestry")
        node = copy.deepcopy(data)
        node["id"] = node.get("id") or uuid4().hex
        require_text(node["id"], "id", 200)
        if any(item["id"] == node["id"] for item in project["nodes"]):
            raise APIError(409, "A node with this ID already exists")
        node.setdefault("type", "card")
        if not isinstance(node["type"], str) or node["type"] not in NODE_TYPES:
            raise APIError(400, "Unknown node type")
        node["title"] = require_text(node.get("title", "Untitled " + node["type"]), "title", 500)
        require_text(node.get("body", ""), "body")
        if actor == "user" and node.get("status", "planned") != "planned":
            require_agent(actor)
        node.setdefault("status", "planned")
        node.setdefault("body", "")
        node.setdefault("x", 100)
        node.setdefault("y", 100)
        node.setdefault("width", 340)
        node.setdefault("height", 280)
        node.setdefault("size", "medium")
        node.setdefault("metrics", [])
        node.setdefault("fields", [])
        node.setdefault("tags", [])
        if actor == "user" and (node.get("comments") or node.get("attachments")):
            raise APIError(400, "Use comment and upload actions to add contributions")
        node.setdefault("comments", [])
        node.setdefault("attachments", [])
        node["revision"] = 1
        node.pop("hold_requested", None)
        node.pop("archived", None)
        validate_node(node)
        self._validate_group(project, node.get("group_id"))
        self._validate_node_references(project, node)
        self._check_paused_inputs(project, node, actor)
        node["number"] = project["next_node_number"]
        project["next_node_number"] += 1
        project["nodes"].append(node)
        return node["id"], "Added " + node["title"], None

    @staticmethod
    def _validate_group(project, group_id):
        if group_id:
            find_entity(project, "groups", group_id)

    @staticmethod
    def _validate_node_references(project, node):
        for key in ("baseline_id", "parent_id"):
            reference_id = node.get(key)
            if not reference_id:
                continue
            if reference_id == node["id"]:
                raise APIError(400, "A card cannot be its own baseline or parent")
            find_entity(project, "nodes", reference_id, include_archived=True)
        ancestor_id = node.get("parent_id")
        visited = {node["id"]}
        while ancestor_id:
            require_text(ancestor_id, "parent_id", 300)
            if ancestor_id in visited:
                raise APIError(400, "Parent lineage must be cycle-free")
            visited.add(ancestor_id)
            ancestor = find_entity(project, "nodes", ancestor_id, include_archived=True)
            ancestor_id = ancestor.get("parent_id")

    def _node_update(self, project, data, actor, expected):
        node = find_entity(project, "nodes", data.get("id"))
        check_revision(node, expected)
        if actor == "user" and set(data) - USER_NODE_FIELDS:
            raise APIError(403, "The agent maintains card content. Add a comment to guide changes.")
        if any(key in data for key in ("revision", "comments", "archived", "number", "paused", "paused_at", "paused_by")):
            raise APIError(400, "Use the dedicated action to update protected node fields")
        if "attachments" in data:
            require_agent(actor)
            if not isinstance(data["attachments"], list):
                raise APIError(400, "attachments must be a list")
        if "hold_requested" in data:
            require_agent(actor)
        if "type" in data and (not isinstance(data["type"], str) or data["type"] not in NODE_TYPES):
            raise APIError(400, "Unknown node type")
        for field in ("title", "body"):
            if field in data:
                require_text(data[field], field)
        validate_node(data)
        self._validate_group(project, data.get("group_id"))
        if set(data) & {"baseline_id", "parent_id"}:
            self._validate_node_references(project, {**node, **data})
            changed_inputs = {key: value for key, value in data.items()
                              if key in {"baseline_id", "parent_id"} and value != node.get(key)}
            self._check_paused_inputs(project, changed_inputs, actor)
        previous = copy.deepcopy(node)
        node.update(copy.deepcopy(data))
        node["revision"] += 1
        details = []
        if data.get("change_summary"):
            details.append(data["change_summary"])
        else:
            if "status" in data and data["status"] != previous.get("status"):
                details.append(data["status"].replace("_", " "))
            if data.get("progress"):
                progress = data["progress"]
                details.append("%s / %s %s" % (progress["current"], progress["total"], progress.get("label", "steps")))
            if "metrics" in data:
                details.extend("%s %s%s" % (metric.get("label", "Metric"), metric.get("value", ""), metric.get("unit", ""))
                               for metric in data["metrics"][:2])
            if data.get("agent_activity"):
                details.append("agent " + data["agent_activity"]["state"])
        summary = (node["title"] + " · " + " · ".join(details))[:500] if details else "Updated " + node["title"]
        return node["id"], summary, previous

    @staticmethod
    def _check_paused_inputs(project, data, actor):
        if actor != "agent":
            return
        for key in ("baseline_id", "parent_id"):
            if data.get(key) and find_entity(project, "nodes", data[key], include_archived=True).get("paused"):
                raise APIError(409, "A paused card is unavailable as a new planning input")

    def _node_set_paused(self, project, data, actor, expected):
        if not isinstance(data.get("paused"), bool):
            raise APIError(400, "paused must be a boolean")
        node = find_entity(project, "nodes", data.get("id"))
        check_revision(node, expected)
        previous = {"paused": node.get("paused", False), "paused_at": node.get("paused_at"),
                    "paused_by": node.get("paused_by")}
        node.update(paused=data["paused"], paused_at=timestamp(), paused_by=actor)
        node["revision"] += 1
        summary = "Paused planning from " if node["paused"] else "Resumed planning from "
        return node["id"], summary + node["title"], previous

    def _node_archive(self, project, data, actor, expected):
        node = find_entity(project, "nodes", data.get("id"))
        check_revision(node, expected)
        previous = copy.deepcopy(node)
        node["archived"] = True
        node["revision"] += 1
        for edge in project["edges"]:
            if node["id"] in {edge["source"], edge["target"]}:
                edge["archived"] = True
                edge["revision"] = edge.get("revision", 1) + 1
        return node["id"], "Archived " + node["title"], previous

    def _edge_create(self, project, data, actor, expected):
        source = find_entity(project, "nodes", data.get("source"))
        target = find_entity(project, "nodes", data.get("target"))
        if source["id"] == target["id"]:
            raise APIError(400, "Connect two different nodes")
        edge = copy.deepcopy(data)
        edge["id"] = uuid4().hex
        edge["revision"] = 1
        edge.pop("archived", None)
        edge.setdefault("label", "informs")
        edge.setdefault("relation", "input")
        if actor == "agent" and source.get("paused"):
            raise APIError(409, "A paused card is unavailable as a new planning input")
        require_text(edge["label"], "label", 500)
        validate_edge(edge)
        project["edges"].append(edge)
        return edge["id"], "Connected %s to %s" % (source["title"], target["title"]), None

    def _edge_delete(self, project, data, actor, expected):
        edge = find_entity(project, "edges", data.get("id"))
        check_revision(edge, expected)
        previous = copy.deepcopy(edge)
        edge["archived"] = True
        edge["revision"] = edge.get("revision", 1) + 1
        return edge["id"], "Removed a connection", previous

    def _group_create(self, project, data, actor, expected):
        check_revision(project, expected)
        group = copy.deepcopy(data)
        members = group.pop("members", [])
        if not isinstance(members, list):
            raise APIError(400, "Group members must be an array")
        group["id"] = group.get("id") or uuid4().hex
        require_text(group["id"], "id", 200)
        if any(item["id"] == group["id"] for item in project["groups"]):
            raise APIError(409, "A group with this ID already exists")
        group.setdefault("title", "Research direction")
        require_text(group["title"], "title", 500)
        group.setdefault("x", 0)
        group.setdefault("y", 0)
        group.setdefault("width", 800)
        group.setdefault("height", 600)
        group.setdefault("collapsed", False)
        group["revision"] = 1
        group.pop("archived", None)
        validate_geometry(group)
        targets = []
        previous_members = []
        seen = set()
        for member in members:
            require_object(member, "group member")
            if set(member) - {"id", "expected_revision"}:
                raise APIError(400, "Group members contain an ID and optional expected revision")
            member_id = require_text(member.get("id"), "member ID", 200)
            if member_id in seen:
                raise APIError(400, "Each card can occur once in a group")
            seen.add(member_id)
            node = find_entity(project, "nodes", member_id)
            check_revision(node, member.get("expected_revision"))
            previous_members.append({"id": member_id, "group_id": node.get("group_id"), "revision": node["revision"]})
            targets.append(node)
        project["groups"].append(group)
        for node in targets:
            node["group_id"] = group["id"]
            node["revision"] += 1
        previous = {"members": previous_members} if previous_members else None
        return group["id"], "Added group " + group["title"], previous

    def _group_update(self, project, data, actor, expected):
        group = find_entity(project, "groups", data.get("id"))
        check_revision(group, expected)
        if "revision" in data or "archived" in data:
            raise APIError(400, "Group metadata is managed by the server")
        validate_geometry(data)
        if "title" in data:
            require_text(data["title"], "title", 500)
        previous = copy.deepcopy(group)
        group.update(copy.deepcopy(data))
        group["revision"] += 1
        return group["id"], "Updated group " + group["title"], previous

    def _group_delete(self, project, data, actor, expected):
        group = find_entity(project, "groups", data.get("id"))
        check_revision(group, expected)
        previous = copy.deepcopy(group)
        group["archived"] = True
        previous["node_ids"] = [node["id"] for node in project["nodes"] if node.get("group_id") == group["id"]]
        for node in project["nodes"]:
            if node.get("group_id") == group["id"]:
                node["group_id"] = None
                node["revision"] += 1
        return group["id"], "Ungrouped " + group["title"], previous

    def _project_update(self, project, data, actor, expected):
        check_revision(project, expected)
        if set(data) - {"name", "kind", "description", "settings", "viewport"}:
            raise APIError(400, "Use entity actions to change project content")
        previous = {key: copy.deepcopy(project.get(key)) for key in data}
        if "kind" in data:
            if not isinstance(data["kind"], str) or data["kind"] not in KINDS:
                raise APIError(400, "Unknown project kind")
            project["kind"] = data["kind"]
        for key in ("name", "description"):
            if key in data:
                project[key] = require_text(data[key], key)
        for key in ("settings", "viewport"):
            if key in data:
                patch = require_object(data[key], key)
                if key == "viewport":
                    validate_geometry(patch)
                if key == "settings" and "language" in patch:
                    require_text(patch["language"], "language", 200)
                if key == "settings" and "field_visibility" in patch:
                    visibility = require_object(patch["field_visibility"], "field_visibility")
                    if set(visibility) - FIELD_KINDS or any(not isinstance(value, bool) for value in visibility.values()):
                        raise APIError(400, "Field visibility maps catalog kinds to boolean values")
                    patch = {**patch, "field_visibility": {**project[key].get("field_visibility", {}), **visibility}}
                project[key].update(copy.deepcopy(patch))
        summary = "Updated project preferences" if "settings" in data else "Updated project overview"
        if "kind" in data:
            summary = "Changed project type to " + project["kind"]
        return project["id"], summary, previous

    def _layout_update(self, project, data, actor, expected):
        check_revision(project, expected)
        if set(data) - {"nodes", "groups"}:
            raise APIError(400, "Layout changes contain node and group patches")
        previous = {"nodes": [], "groups": []}
        targets = []
        for collection in ("nodes", "groups"):
            patches = data.get(collection, [])
            if not isinstance(patches, list):
                raise APIError(400, "Layout patches must be arrays")
            seen = set()
            for patch in patches:
                require_object(patch, "layout patch")
                entity_id = require_text(patch.get("id"), "layout item ID", 200)
                if entity_id in seen:
                    raise APIError(400, "Each item can occur once in a layout change")
                seen.add(entity_id)
                allowed = {"id", "x", "y", "width", "height", "expected_revision"}
                if collection == "nodes":
                    allowed.add("group_id")
                if set(patch) - allowed:
                    raise APIError(400, "Use content actions to update non-layout fields")
                entity = find_entity(project, collection, entity_id)
                check_revision(entity, patch.get("expected_revision"))
                validate_geometry(patch)
                if "group_id" in patch:
                    self._validate_group(project, patch["group_id"])
                changes = {key: value for key, value in patch.items() if key not in {"id", "expected_revision"}}
                previous[collection].append(copy.deepcopy(entity))
                targets.append((entity, changes))
        if not targets:
            raise APIError(400, "Provide at least one layout change")
        for entity, changes in targets:
            entity.update(changes)
            entity["revision"] = entity.get("revision", 1) + 1
        node_count, group_count = len(previous["nodes"]), len(previous["groups"])
        summary = "Updated layout of %d card%s and %d group%s" % (
            node_count, "" if node_count == 1 else "s", group_count, "" if group_count == 1 else "s")
        return targets[0][0]["id"], summary, previous

    def _comment_add(self, project, data, actor, expected):
        node = find_entity(project, "nodes", data.get("node_id") or data.get("id"))
        body = require_text(data.get("body"), "body").strip()
        if not body:
            raise APIError(400, "Write a comment before saving")
        comment = {"id": uuid4().hex, "body": body, "author": actor, "created_at": timestamp()}
        node.setdefault("comments", []).append(comment)
        node["revision"] += 1
        return node["id"], "Commented on " + node["title"], None

    def _hold_request(self, project, data, actor, expected):
        node = find_entity(project, "nodes", data.get("id") or data.get("node_id"))
        previous = {"hold_requested": node.get("hold_requested", False), "status": node.get("status")}
        node["hold_requested"] = bool(data.get("requested", True))
        node["hold_requested_at"] = timestamp()
        node["revision"] += 1
        summary = "Requested a hold on " if node["hold_requested"] else "Withdrew hold request for "
        return node["id"], summary + node["title"], previous

    @staticmethod
    def _node_attachment(project, data, expected):
        node = find_entity(project, "nodes", data.get("node_id"))
        check_revision(node, expected)
        attachment = next((item for item in node.get("attachments", [])
                           if item.get("id") == data.get("attachment_id")), None)
        if attachment is None:
            raise APIError(404, "This attachment is unavailable on the card")
        return node, attachment

    def _attachment_remove(self, project, data, actor, expected):
        node, attachment = self._node_attachment(project, data, expected)
        previous = copy.deepcopy(attachment)
        node["attachments"].remove(attachment)
        if node.get("primary_attachment_id") == attachment["id"]:
            node["primary_attachment_id"] = None
        node["revision"] += 1
        return node["id"], "Removed attachment " + attachment["name"], previous

    def _attachment_preview_request(self, project, data, actor, expected):
        node, attachment = self._node_attachment(project, data, expected)
        previous = copy.deepcopy(attachment)
        attachment["preview_status"] = "pending"
        attachment["preview_requested_at"] = timestamp()
        node["revision"] += 1
        return node["id"], "Requested a preview of " + attachment["name"], previous

    def _attachment_preview_ready(self, project, data, actor, expected):
        require_agent(actor)
        node, attachment = self._node_attachment(project, data, expected)
        preview = next((item for item in node.get("attachments", [])
                        if item.get("id") == data.get("preview_attachment_id")), None)
        if preview is None or preview.get("mime") not in {"image/png", "image/jpeg", "image/webp", "image/gif"}:
            raise APIError(400, "Use a raster image attachment from this card as its preview")
        previous = copy.deepcopy(attachment)
        attachment.update(preview_status="ready", preview_url=preview["url"], preview_mime=preview["mime"],
                          preview_attachment_id=preview["id"], preview_observed_at=timestamp())
        node["revision"] += 1
        return node["id"], "Added a preview of " + attachment["name"], previous

    def _question_answer(self, project, data, actor, expected):
        question = find_entity(project, "questions", data.get("id"))
        check_revision(question, expected)
        previous = copy.deepcopy(question)
        question["answer"] = require_text(data.get("answer"), "answer")
        question["status"] = "answered"
        question["answered_at"] = timestamp()
        question["revision"] = question.get("revision", 1) + 1
        if question.get("node_id"):
            node = find_entity(project, "nodes", question["node_id"], include_archived=True)
            node.setdefault("comments", []).append({"id": uuid4().hex, "body": question["answer"],
                                                     "author": actor, "question_id": question["id"],
                                                     "created_at": question["answered_at"]})
            node["revision"] += 1
        return question["id"], "Answered " + question["prompt"], previous

    def _question_create(self, project, data, actor, expected):
        require_agent(actor)
        validate_question(data)
        if data.get("node_id"):
            find_entity(project, "nodes", data["node_id"])
        question = copy.deepcopy(data)
        question["id"] = uuid4().hex
        question["prompt"] = require_text(question.get("prompt"), "prompt")
        question.setdefault("options", [])
        question["status"] = "open"
        question["revision"] = 1
        project["questions"].append(question)
        return question["id"], "Asked " + question["prompt"], None

    def _resource_upsert(self, project, data, actor, expected):
        require_agent(actor)
        validate_resource(data)
        resource_id = data.get("id") or uuid4().hex
        resource = next((item for item in project["resources"] if item["id"] == resource_id), None)
        previous = copy.deepcopy(resource)
        if resource is None:
            resource = {"id": resource_id, "revision": 0}
            project["resources"].append(resource)
        else:
            check_revision(resource, expected)
        resource.update(copy.deepcopy(data))
        resource["observed_at"] = data.get("observed_at") or timestamp()
        resource["revision"] = (previous or {}).get("revision", 0) + 1
        return resource_id, "Updated resource " + resource.get("name", resource_id), previous

    def _acknowledge(self, connection, project, data, actor):
        require_agent(actor)
        event_ids = data.get("ids")
        if not isinstance(event_ids, list) or not event_ids or len(event_ids) > 1000:
            raise APIError(400, "ids must contain between 1 and 1000 event IDs")
        if any(isinstance(value, bool) or not isinstance(value, int) for value in event_ids):
            raise APIError(400, "Event IDs must be integers")
        receipt = data.get("status", "read")
        if receipt not in {"read", "acted"}:
            raise APIError(400, "Acknowledgment status must be read or acted")
        response = data.get("response")
        if response is not None:
            require_text(response, "response")
        placeholders = ",".join("?" for _ in event_ids)
        rows = connection.execute("SELECT * FROM events WHERE project_id = ? AND id IN (" + placeholders + ")",
                                  [project["id"]] + event_ids).fetchall()
        if len(rows) != len(set(event_ids)) or any(row["actor"] != "user" for row in rows):
            raise APIError(400, "Acknowledge existing supervisor events from this project")
        now = timestamp()
        changed = False
        affected_node_ids = []
        for row in rows:
            node_ids = self._event_node_ids(project, row)
            affected_node_ids.extend(node_ids)
            read_at = row["read_at"] or now
            acted_at = row["acted_at"] or (now if receipt == "acted" else None)
            new_response = response if response is not None else row["response"]
            if (read_at, acted_at, new_response) != (row["read_at"], row["acted_at"], row["response"]):
                changed = True
                connection.execute("UPDATE events SET read_at = ?, acted_at = ?, response = ? WHERE id = ?",
                                   (read_at, acted_at, new_response, row["id"]))
                for node in project["nodes"]:
                    if node["id"] not in node_ids:
                        continue
                    for comment in node.get("comments", []):
                        if comment.get("event_id") == row["id"]:
                            comment["read_at"] = read_at
                            comment["acted_at"] = acted_at
                            node["revision"] += 1
                    for attachment in node.get("attachments", []):
                        if attachment.get("preview_event_id") == row["id"]:
                            attachment["preview_read_at"] = read_at
                            attachment["preview_acted_at"] = acted_at
                            node["revision"] += 1
        if not changed:
            return None
        payload = {**data, "node_ids": list(dict.fromkeys(affected_node_ids))}
        return self._event(connection, project["id"], rows[0]["entity_id"], "event.ack", "agent",
                           "Acknowledged %d supervisor change%s" % (len(rows), "" if len(rows) == 1 else "s"), payload)

    def add_attachment(self, project_id, filename, content, mime=None, node_id=None, x=100, y=100, actor="user"):
        if actor not in {"user", "agent"}:
            raise APIError(400, "actor must be user or agent")
        filename = Path(require_text(filename, "filename", 500).replace("\\", "/")).name
        if not filename or filename in {".", ".."}:
            raise APIError(400, "Choose a named file")
        if len(content) > MAX_UPLOAD:
            raise APIError(413, "Files may be at most 32 MB")
        validate_geometry({"x": x, "y": y})
        attachment_id = uuid4().hex
        storage_name = attachment_id + ".blob"
        file_path = self.attachments_dir / storage_name
        mime = (mime or mimetypes.guess_type(filename)[0] or "application/octet-stream").split(";", 1)[0].strip()
        allowed_mimes = {"image/png", "image/jpeg", "image/gif", "image/webp", "application/pdf", "text/plain", "text/csv"}
        if mime not in allowed_mimes:
            mime = "application/octet-stream"
        attachment = {"id": attachment_id, "name": filename, "mime": mime, "size": len(content),
                      "url": "/files/%s/%s" % (project_id, attachment_id), "created_at": timestamp()}
        try:
            with self.connect() as connection:
                connection.execute("BEGIN IMMEDIATE")
                project = self._load(connection, project_id)
                if node_id:
                    node = find_entity(project, "nodes", node_id)
                else:
                    created_id, _, _ = self._node_create(project, {
                        "type": "file", "title": filename, "x": x, "y": y
                    }, actor, None)
                    node = find_entity(project, "nodes", created_id)
                node.setdefault("attachments", []).append(attachment)
                node["revision"] += 1
                with file_path.open("xb") as output:
                    output.write(content)
                    output.flush()
                    os.fsync(output.fileno())
                connection.execute("INSERT INTO attachments VALUES (?, ?, ?, ?, ?, ?, ?)", (
                    attachment_id, project_id, filename, mime, len(content), storage_name, attachment["created_at"]
                ))
                event = self._event(connection, project_id, node["id"], "attachment.added", actor,
                                    "Added " + filename, {"attachment": attachment, "node_id": node["id"], "node_ids": [node["id"]]})
                if actor == "agent":
                    project["last_agent_update"] = timestamp()
                self._save(connection, project)
                result = {"project": self._with_events(connection, project), "attachment": attachment, "event": event}
        except Exception:
            if file_path.exists():
                file_path.unlink()
            raise
        return result

    def attachment(self, project_id, attachment_id):
        with self.connect() as connection:
            row = connection.execute("SELECT * FROM attachments WHERE project_id = ? AND id = ?",
                                     (project_id, attachment_id)).fetchone()
        if row is None:
            raise APIError(404, "Attachment was not found")
        result = dict(row)
        result["path"] = self.attachments_dir / result["storage_name"]
        if not result["path"].is_file():
            raise APIError(404, "Attachment file is missing")
        return result

    def demo_step(self, project_id):
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            project = self._load(connection, project_id)
            if not project.get("demo"):
                raise APIError(403, "Simulation is available in demo projects")
            now = timestamp()
            affected_node_ids = []
            for resource in project["resources"]:
                resource["observed_at"] = now
                resource["simulated"] = True
            for node in project["nodes"]:
                if node.get("archived"):
                    continue
                if node.get("hold_requested"):
                    node["status"] = "held"
                    node["hold_requested"] = False
                    node["revision"] += 1
                    node["observed_at"] = now
                    node["agent_activity"] = {"state": "idle", "observed_at": now}
                    affected_node_ids.append(node["id"])
                elif node.get("status") in {"running", "repairing"} and (
                    node.get("type") == "experiment" or node.get("role", "").lower() == "experiment" or node.get("progress")
                ):
                    progress = node.setdefault("progress", {"current": 0, "total": 100, "label": "steps"})
                    total = max(1, progress.get("total", 100))
                    progress["current"] = min(total, progress.get("current", 0) + max(1, round(total * .08)))
                    if progress["current"] >= total:
                        node["status"] = "complete"
                    for metric in node.get("metrics", []):
                        trend = metric.get("trend", [])
                        if trend and isinstance(trend[-1], (float, int)):
                            direction = -1 if metric.get("direction") in {"min", "lower", "down"} else 1
                            value = round(trend[-1] + direction * max(abs(trend[-1]) * .002, .001), 4)
                            metric["trend"] = (trend + [value])[-60:]
                            metric["value"] = value
                    node["revision"] += 1
                    node["observed_at"] = now
                    node["agent_activity"] = {"state": "idle", "observed_at": now}
                    affected_node_ids.append(node["id"])
            pending = connection.execute("""
                SELECT * FROM events WHERE project_id = ? AND actor = 'user' AND acted_at IS NULL
                ORDER BY CASE WHEN kind = 'hold.request' THEN 0 ELSE 1 END, id LIMIT 1
            """, (project_id,)).fetchone()
            if pending:
                response = "Demo agent reviewed this contribution. This acknowledgment is simulated."
                connection.execute("UPDATE events SET read_at = COALESCE(read_at, ?), acted_at = ?, response = ? WHERE id = ?",
                                   (now, now, response, pending["id"]))
                pending_node_ids = self._event_node_ids(project, pending)
                affected_node_ids.extend(pending_node_ids)
                for associated_node in project["nodes"]:
                    if associated_node["id"] not in pending_node_ids:
                        continue
                    for comment in associated_node.get("comments", []):
                        if comment.get("event_id") == pending["id"]:
                            comment["read_at"] = pending["read_at"] or now
                            comment["acted_at"] = now
                node = next((item for item in project["nodes"] if item["id"] in pending_node_ids and not item.get("archived")), None)
                if node:
                    node.setdefault("comments", []).append({"id": uuid4().hex, "author": "agent",
                                                             "body": response, "created_at": now, "simulated": True})
                    node["revision"] += 1
                    node["agent_activity"] = {"state": "idle", "observed_at": now}
            project["demo_step"] = project.get("demo_step", 0) + 1
            project["last_agent_update"] = now
            event = self._event(connection, project_id, project_id, "demo.step", "agent",
                                "Advanced the demo simulation", {"simulated": True, "step": project["demo_step"],
                                                                 "node_ids": list(dict.fromkeys(affected_node_ids))})
            self._save(connection, project)
            result = {"project": self._with_events(connection, project), "event": event}
        return result

    def reset_demo(self, project_id):
        from .demo import build_projects
        source = next((item for item in build_projects() if item["id"] == project_id), None)
        if source is None:
            raise APIError(404, "Demo template was not found")
        source = copy.deepcopy(source)
        initial_events = source.pop("initial_events", [])
        attachment_paths = []
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            previous = self._load(connection, project_id)
            if not previous.get("demo"):
                raise APIError(403, "Only demo projects can be reset")
            project = self._normalize_project(source)
            previous_numbers = {node["id"]: node["number"] for node in previous["nodes"]}
            for node in project["nodes"]:
                node.pop("number", None)
                if node["id"] in previous_numbers:
                    node["number"] = previous_numbers[node["id"]]
            project["next_node_number"] = previous["next_node_number"]
            assign_node_numbers(project)
            project["revision"] = previous["revision"]
            project["demo"] = True
            attachments = [dict(row) for row in connection.execute("SELECT * FROM attachments WHERE project_id = ?", (project_id,))]
            attachment_paths = [self.attachments_dir / item["storage_name"] for item in attachments]
            history_directory = self.runtime_dir / "demo-history" / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "-" + uuid4().hex[:8])
            history_directory.mkdir(parents=True)
            history = {"project": previous, "attachments": attachments,
                       "events": [self._event_dict(row) for row in connection.execute(
                           "SELECT * FROM events WHERE project_id = ? ORDER BY id", (project_id,))]}
            for path in attachment_paths:
                if path.is_file():
                    shutil.copy2(str(path), str(history_directory / path.name))
            (history_directory / "workspace.json").write_text(json.dumps(history, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            connection.execute("DELETE FROM attachments WHERE project_id = ?", (project_id,))
            connection.execute("DELETE FROM events WHERE project_id = ?", (project_id,))
            self._seed_events(connection, project, initial_events)
            self._save(connection, project)
            result = {"project": self._with_events(connection, project), "history_path": str(history_directory)}
        for path in attachment_paths:
            path.unlink(missing_ok=True)
        return result
