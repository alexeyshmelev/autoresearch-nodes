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
from .contracts import ACTION_FIELDS, CARD_DEFAULT_DIMENSIONS, NESTED_FIELDS, SETTINGS_FIELDS, VIEWPORT_FIELDS
from .workflow import action_receipt, add_evidence, mark_node_change, place_node, publish_run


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


def supported_fields(value, allowed, label):
    require_object(value, label)
    unknown = set(value) - allowed
    if unknown:
        raise APIError(400, "%s contains unsupported fields: %s. Read /api/contract." % (label, ", ".join(sorted(unknown))))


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


def validate_node(data, strict=False):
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
    for key in ("paused", "hold_requested"):
        if key in data and not isinstance(data[key], bool):
            raise APIError(400, "%s must be a boolean" % key)
    if strict and "size" in data and data["size"] not in ("compact", "medium", "large"):
        raise APIError(400, "Card size must be compact, medium or large")
    if "table" in data and data["table"] is not None:
        validate_table(data["table"], strict=strict)
    if data.get("replay") is not None:
        replay = require_object(data["replay"], "replay")
        if strict:
            supported_fields(replay, NESTED_FIELDS["replay"], "replay")
        if replay.get("kind") != "recorded":
            raise APIError(400, "Replay must identify recorded evidence")
        frames = replay.get("frames")
        if not isinstance(frames, list) or not 1 <= len(frames) <= 10000:
            raise APIError(400, "Recorded replay needs between 1 and 10000 frames")
        for frame in frames:
            require_object(frame, "replay frame")
            if strict:
                supported_fields(frame, NESTED_FIELDS["replay_frame"], "replay frame")
            validate_timestamp(frame.get("recorded_at"), "recorded_at")
            require_text(frame.get("run_id", ""), "run_id", 500)
            require_text(frame.get("phase", ""), "phase", 100)
            validate_node({key: frame[key] for key in ("metrics", "progress") if key in frame}, strict=strict)
        cursor = replay.get("cursor", 0)
        if isinstance(cursor, bool) or not isinstance(cursor, int) or not 0 <= cursor < len(frames):
            raise APIError(400, "Replay cursor must identify a recorded frame")
        for key in ("playing", "loop"):
            if key in replay and not isinstance(replay[key], bool):
                raise APIError(400, "Replay %s must be a boolean" % key)
        if "source_url" in replay:
            validate_url(replay["source_url"])
        if "source_path" in replay:
            require_text(replay["source_path"], "replay source path", 10000)
    for key in ("url", "preview_url", "image_url"):
        if key in data and data[key]:
            validate_url(data[key])
    if data.get("observed_at") is not None:
        validate_timestamp(data["observed_at"])
    if data.get("agent_activity") is not None:
        activity = require_object(data["agent_activity"], "agent_activity")
        if strict:
            supported_fields(activity, NESTED_FIELDS["agent_activity"], "agent_activity")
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
            if strict:
                supported_fields(item, NESTED_FIELDS[key], key + " item")
            if key in {"metrics", "fields"}:
                require_text(item.get("label", ""), "label", 500)
                if isinstance(item.get("value"), (dict, list)):
                    raise APIError(400, "Metric and field values must be scalar values")
                if key == "fields" and "kind" in item:
                    require_text(item["kind"], "field kind", 100)
                if strict and key == "fields" and item.get("kind") not in tuple(FIELD_KINDS):
                    raise APIError(400, "New field entries require a supported field-catalog kind")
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
        if strict:
            supported_fields(progress, NESTED_FIELDS["progress"], "progress")
        for key in ("current", "total"):
            value = progress.get(key)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
                raise APIError(400, "Progress current and total must be nonnegative finite numbers")
        require_text(progress.get("label", ""), "progress label", 500)
    if "paths" in data:
        paths = data["paths"]
        if isinstance(paths, dict):
            for label, value in paths.items():
                require_text(label, "path label", 500)
                require_text(value, "path", 10000)
        elif isinstance(paths, list):
            for item in paths:
                if isinstance(item, str):
                    require_text(item, "path", 10000)
                    continue
                require_object(item, "path item")
                if strict:
                    supported_fields(item, NESTED_FIELDS["path"], "path item")
                for key, value in item.items():
                    if key in NESTED_FIELDS["path"]:
                        require_text(value, key, 10000)
        else:
            raise APIError(400, "Paths must be an array or a label-to-path object")


def validate_table(value, strict=False):
    table = require_object(value, "table")
    if strict:
        supported_fields(table, NESTED_FIELDS["table"], "table")
    if table.get("source_url"):
        validate_url(table["source_url"])
    if "source_path" in table:
        require_text(table["source_path"], "table source path", 10000)
    columns, rows = table.get("columns"), table.get("rows")
    if not isinstance(columns, list) or not 1 <= len(columns) <= 100:
        raise APIError(400, "A table needs between 1 and 100 columns")
    if not isinstance(rows, list) or len(rows) > 10000:
        raise APIError(400, "Table rows must be an array of at most 10000 records")
    keys = set()
    for column in columns:
        require_object(column, "column")
        if strict:
            supported_fields(column, NESTED_FIELDS["table_column"], "table column")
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
        for column in columns:
            cell = row.get(column["key"])
            if cell is None:
                continue
            if column.get("kind") == "number" and (isinstance(cell, bool) or not isinstance(cell, (int, float))):
                raise APIError(400, "Number columns need numeric cells or null")
            if column.get("kind") in {"link", "image"}:
                validate_url(cell)
            if column.get("kind") == "boolean" and not isinstance(cell, bool):
                raise APIError(400, "Boolean columns need boolean cells or null")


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


def initialize_adoption(project, source="legacy-migration", reset_optimization=False):
    """Introduce the policy without changing existing graph content or execution."""
    before_settings = copy.deepcopy(project.get("settings", {}))
    before_adoption = copy.deepcopy(project.get("adoption"))
    settings = project.setdefault("settings", {})
    settings.setdefault("codebase_optimization_enabled", False)
    if reset_optimization:
        settings["codebase_optimization_enabled"] = False
    adoption = project.setdefault("adoption", {})
    if "initial_graph_ready" not in adoption:
        ready = len(project.get("nodes", [])) > 1 and source != "new"
        adoption["initial_graph_ready"] = ready
        if ready:
            adoption["ready_by"] = source
            adoption["ready_at"] = timestamp()
    return before_settings != settings or before_adoption != adoption


def validate_question(data, strict=False):
    require_text(data.get("prompt"), "prompt")
    if "topic" in data:
        require_text(data["topic"], "topic", 500)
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
            if strict:
                supported_fields(item, NESTED_FIELDS["question_choice"], key + " item")
            for field in ("label", "text", "body"):
                if field in item:
                    require_text(item[field], field)


def validate_resource(data, strict=False):
    for key in ("id", "name", "kind", "connection", "location", "address", "observed_at", "allocation", "observation_scope"):
        if key in data:
            require_text(data[key], key, 10000)
    if "observed_at" in data:
        validate_timestamp(data["observed_at"])
    if data.get("source_url"):
        validate_url(data["source_url"])
    if "simulated" in data and not isinstance(data["simulated"], bool):
        raise APIError(400, "simulated must be a boolean")
    for key in ("disk", "repository"):
        if key in data:
            validate_storage_observation(data[key], key, strict)
    if "cpu_logical" in data:
        value = data["cpu_logical"]
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise APIError(400, "cpu_logical must be a positive integer")
    for key in ("cpu_percent", "memory_used_gb", "memory_total_gb"):
        if key in data:
            value = data[key]
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
                raise APIError(400, "%s must be a nonnegative finite number" % key)
    if "gpu" in data:
        gpu = require_object(data["gpu"], "gpu")
        if strict:
            supported_fields(gpu, NESTED_FIELDS["gpu"], "gpu")
        require_text(gpu.get("name", ""), "gpu name", 500)
        if "free" in gpu or "total" in gpu:
            for key in ("free", "total"):
                value = gpu.get(key)
                if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                    raise APIError(400, "GPU free and total counts must be nonnegative integers")
            if gpu["free"] > gpu["total"]:
                raise APIError(400, "Free GPUs cannot exceed the reported total")
        for key in ("utilization_percent", "memory_used_gb", "memory_total_gb"):
            if key in gpu:
                value = gpu[key]
                if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
                    raise APIError(400, "GPU %s must be a nonnegative finite number" % key)
                if key == "utilization_percent" and value > 100:
                    raise APIError(400, "GPU utilization_percent must be between zero and 100")


def validate_storage_observation(value, kind, strict=False):
    observation = require_object(value, kind)
    if strict:
        supported_fields(observation, NESTED_FIELDS[kind], kind)
        if not {"path", "scope", "observed_at"} <= observation.keys():
            raise APIError(400, "%s observations require path, scope and observed_at" % kind)
    for key in ("path", "scope"):
        if key in observation:
            require_text(observation[key], kind + " " + key, 10000)
            if strict and not observation[key].strip():
                raise APIError(400, "%s %s must be nonempty" % (kind, key))
    byte_fields = ("total_bytes", "used_bytes", "free_bytes") if kind == "disk" else ("allocated_bytes", "logical_bytes")
    for key in byte_fields:
        value = observation.get(key)
        if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value < 0):
            raise APIError(400, "%s must be a nonnegative integer or null" % key)
    if observation.get("observed_at") is not None:
        validate_timestamp(observation["observed_at"])
    elif strict and any(observation.get(key) is not None for key in byte_fields):
        raise APIError(400, "Measured byte counts require an observed_at timestamp")
    if kind == "disk" and observation.get("total_bytes") is not None:
        for key in ("used_bytes", "free_bytes"):
            if observation.get(key) is not None and observation[key] > observation["total_bytes"]:
                raise APIError(400, "%s cannot exceed total_bytes" % key)
    if "status" in observation and observation["status"] not in ("scanning", "ready", "partial", "unavailable"):
        raise APIError(400, "Unknown repository measurement status")
    if "scan_in_progress" in observation and not isinstance(observation["scan_in_progress"], bool):
        raise APIError(400, "scan_in_progress must be a boolean")
    for key in ("scanned_entries", "excluded_count"):
        if key in observation and (isinstance(observation[key], bool) or not isinstance(observation[key], int) or observation[key] < 0):
            raise APIError(400, "%s must be a nonnegative integer" % key)
    if "scan_duration_seconds" in observation:
        value = observation["scan_duration_seconds"]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
            raise APIError(400, "scan_duration_seconds must be a nonnegative finite number")
    for key in ("limitations", "excluded_paths"):
        if key in observation:
            if not isinstance(observation[key], list):
                raise APIError(400, "%s must be an array" % key)
            for item in observation[key]:
                require_text(item, key + " item", 10000)


def validate_edge(data, strict=False):
    if "label" in data:
        require_text(data["label"], "label", 500)
    if "proposed" in data and not isinstance(data["proposed"], bool):
        raise APIError(400, "proposed must be a boolean")
    if "relation" in data and data["relation"] not in tuple(EDGE_RELATIONS):
        raise APIError(400, "Unknown edge relation")
    for key in ("source_anchor", "target_anchor"):
        if key not in data or data[key] is None:
            continue
        anchor = require_object(data[key], key)
        if strict:
            supported_fields(anchor, NESTED_FIELDS["anchor"], key)
        if anchor.get("side") not in tuple(ANCHOR_SIDES):
            raise APIError(400, "Anchor side must be top, right, bottom or left")
        offset = anchor.get("offset")
        if isinstance(offset, bool) or not isinstance(offset, (int, float)) or not math.isfinite(offset) or not 0 <= offset <= 1:
            raise APIError(400, "Anchor offset must be a finite number between zero and one")


def validate_settings(data, strict=False):
    require_object(data, "settings")
    if strict:
        supported_fields(data, SETTINGS_FIELDS, "settings")
    if "language" in data:
        require_text(data["language"], "language", 200)
    for key in ("reduce_motion", "codebase_optimization_enabled"):
        if key in data and not isinstance(data[key], bool):
            raise APIError(400, "%s must be a boolean" % key)
    if "default_node_size" in data and data["default_node_size"] not in ("compact", "medium", "large"):
        raise APIError(400, "Default card size must be compact, medium or large")
    if "field_visibility" in data:
        visibility = require_object(data["field_visibility"], "field_visibility")
        if any(not isinstance(value, bool) for value in visibility.values()) or (strict and set(visibility) - FIELD_KINDS):
            raise APIError(400, "Field visibility maps catalog kinds to boolean values")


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
            "entity_id": entity["id"], "current_revision": entity.get("revision", 1),
            "changed_fields": sorted(key for key, revision in entity.get("field_revisions", {}).items() if revision > expected),
            "changes_complete": entity.get("field_revision_base", expected + 1) <= expected,
        })


class Store:
    def __init__(self, runtime_dir):
        self.runtime_dir = Path(runtime_dir).resolve()
        self.runtime_dir.mkdir(parents=True, exist_ok=True)
        self.attachments_dir = self.runtime_dir / "attachments"
        self.attachments_dir.mkdir(exist_ok=True)
        self.database_path = self.runtime_dir / "autoresearch.sqlite3"
        from .briefing import BriefingCache, project_catalog
        self.briefings = BriefingCache()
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
                CREATE INDEX IF NOT EXISTS events_unresolved_user ON events(project_id, id)
                    WHERE actor = 'user' AND acted_at IS NULL;
                CREATE INDEX IF NOT EXISTS events_owner_layout ON events(project_id, kind)
                    WHERE actor = 'user' AND kind IN ('group.create', 'group.update', 'layout.update');
                CREATE INDEX IF NOT EXISTS events_user_positions ON events(project_id, kind)
                    WHERE actor = 'user' AND kind IN ('group.create', 'group.update', 'layout.update', 'node.create', 'node.update');
                CREATE TABLE IF NOT EXISTS run_publications (
                    project_id TEXT NOT NULL REFERENCES projects(id),
                    run_key TEXT NOT NULL,
                    fingerprint TEXT NOT NULL,
                    receipt TEXT NOT NULL,
                    PRIMARY KEY (project_id, run_key)
                );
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
            from .interaction import install as install_interaction
            install_interaction(connection)
            connection.execute("BEGIN IMMEDIATE")
            project_catalog(connection)
            from .visits import install as install_visits
            install_visits(connection)
            for row in connection.execute("SELECT id, document FROM projects"):
                project = json.loads(row["document"])
                numbering_changed = assign_node_numbers(project)
                adoption_changed = initialize_adoption(project)
                if numbering_changed or adoption_changed:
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

    @staticmethod
    def _owner_layout_positions(connection, project):
        group_ids = {group["id"] for group in project["groups"] if not group.get("archived") and not group.get("owner_positioned")}
        node_ids = {node["id"] for node in project["nodes"] if not node.get("archived")}
        pinned = {"groups": set(), "nodes": set()}
        if not group_ids and not node_ids:
            return pinned
        rows = connection.execute("""
            SELECT entity_id, kind, payload FROM events WHERE project_id = ? AND actor = 'user'
                AND kind IN ('group.create', 'group.update', 'layout.update', 'node.create', 'node.update')
            """, (project["id"],))
        for row in rows:
            data = json.loads(row["payload"]).get("data") or {}
            if not isinstance(data, dict):
                continue
            if row["kind"] == "layout.update":
                patches = {"groups": data.get("groups", []), "nodes": data.get("nodes", [])}
            else:
                collection = "groups" if row["kind"].startswith("group.") else "nodes"
                patches = {collection: [dict(data, id=row["entity_id"])]}
                if row["kind"] == "group.create":
                    patches["nodes"] = data.get("members", [])
            for collection, changes in patches.items():
                allowed = group_ids if collection == "groups" else node_ids
                for change in changes if isinstance(changes, list) else []:
                    if isinstance(change, dict) and change.get("id") in allowed and ("x" in change or "y" in change):
                        pinned[collection].add(change["id"])
        return pinned

    def _with_events(self, connection, project):
        from .visits import overlay_visits, recorded_dates
        recorded_dates(connection,project)
        overlay_visits(connection,project)
        if project["groups"]:
            pinned = self._owner_layout_positions(connection, project)
            for collection, ids in pinned.items():
                if ids:
                    project["owner_positioned_" + collection] = sorted(ids)
        rows = connection.execute("""
            WITH latest AS (SELECT id FROM events WHERE project_id = ? ORDER BY id DESC LIMIT 100),
                 selected AS (SELECT id FROM latest UNION
                    SELECT id FROM events WHERE project_id = ? AND actor = 'user' AND acted_at IS NULL)
            SELECT events.* FROM selected JOIN events ON events.id = selected.id ORDER BY events.id DESC
        """, (project["id"], project["id"])).fetchall()
        project["events"] = [self._event_dict(row) for row in rows]
        project["pending_count"] = sum(event["actor"] == "user" and event["read_at"] is None
                                       for event in project["events"])
        project["unresolved_count"] = sum(event["actor"] == "user" and event["acted_at"] is None
                                          for event in project["events"])
        return project

    def list_projects(self):
        from .briefing import list_catalog
        with self.connect() as connection:
            return list_catalog(connection)

    def get_project(self, project_id):
        with self.connect() as connection:
            connection.execute("BEGIN")
            return self._with_events(connection, self._load(connection, project_id))

    def get_node(self, project_id, reference):
        with self.connect() as connection:
            from .visits import overlay_visits, recorded_dates
            project = self._load(connection, project_id)
            node = copy.deepcopy(find_entity(project, "nodes", reference, include_archived=True))
            recorded_dates(connection, project, [node])
            overlay_visits(connection, project, [node])
            return node

    def events(self, project_id, pending=False, unresolved=False):
        with self.connect() as connection:
            if not connection.execute("SELECT 1 FROM projects WHERE id = ?", (project_id,)).fetchone():
                raise APIError(404, "Project was not found")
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
        initialize_adoption(project)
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
            "adoption": {"initial_graph_ready": False},
            "nodes": [{"id": uuid4().hex, "type": "card", "role": "Project", "title": name,
                       "body": description or "Add your objective, then connect the work that will answer it.",
                       "x": 100, "y": 100, "width": 360, "height": 280, "size": "medium",
                       "status": "planned", "metrics": [], "fields": [], "tags": []}],
        })
        now = timestamp()
        project["nodes"][0].update(created_at=now, updated_at=now, field_revision_base=1, field_revisions={})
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

    def apply_action(self, project_id, action, data=None, actor="user", expected_revision=None, receipt_only=False,
                     dashboard_layout=False):
        require_text(action, "action", 100)
        data = require_object(data if data is not None else {})
        validate_json(data)
        require_text(actor, "actor", 100)
        if actor not in {"user", "agent"}:
            raise APIError(400, "actor must be user or agent")
        handlers = {
            "node.create": self._node_create, "node.update": self._node_update,
            "node.progress": self._node_progress, "node.evidence.add": self._node_evidence_add,
            "node.archive": self._node_archive, "edge.create": self._edge_create,
            "node.set_paused": self._node_set_paused,
            "node.rate": self._node_rate,
            "edge.update": self._edge_update, "edge.delete": self._edge_delete, "group.create": self._group_create,
            "group.update": self._group_update, "group.delete": self._group_delete,
            "project.update": self._project_update, "comment.add": self._comment_add,
            "hold.request": self._hold_request, "question.answer": self._question_answer,
            "question.create": self._question_create, "question.close": self._question_close,
            "resource.upsert": self._resource_upsert,
            "layout.update": self._layout_update,
            "attachment.remove": self._attachment_remove,
            "attachment.preview_request": self._attachment_preview_request,
            "attachment.preview_ready": self._attachment_preview_ready,
            "adoption.ready": self._adoption_ready,
        }
        if action not in {"event.ack", "run.publish"} and action not in handlers:
            raise APIError(400, "Unknown action")
        supported_fields(data, ACTION_FIELDS[action], action + " data")
        if dashboard_layout and actor == "agent":
            if action == "layout.update" or action.startswith("group."):
                raise APIError(403, "The dashboard manages layout. Publish card content, inputs, and observed status.")
            if action in ("node.create", "node.update"):
                clean = {key: value for key, value in data.items() if key not in {"x", "y", "group_id"}}
                if action == "node.update" and clean.keys() == {"id"} and clean != data:
                    raise APIError(403, "The dashboard manages card position and group membership")
                data = clean
            if action == "project.update" and "viewport" in data:
                raise APIError(403, "The supervisor controls the canvas viewport")
        if action == "run.publish":
            if expected_revision is not None:
                raise APIError(400, "run.publish uses run_key idempotency instead of expected_revision")
            return publish_run(self, project_id, data, actor, receipt_only, dashboard_layout=dashboard_layout)
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            project = self._load(connection, project_id)
            data = self._resolve_node_references(project, action, data)
            if action == "event.ack":
                event = self._acknowledge(connection, project, data, actor)
                if event is None:
                    return (action_receipt(project, None) if receipt_only else
                            {"project": self._with_events(connection, project), "event": None})
            else:
                old_nodes = {node["id"]: dict(node) for node in project["nodes"]}
                entity_id, summary, previous = handlers[action](project, data, actor, expected_revision)
                if action == "layout.update" and "drag_view" in data:
                    from .canvas_layout import displaced_cards
                    pinned = self._owner_layout_positions(connection, project)["nodes"]
                    pushed = displaced_cards(project, data["drag_view"], previous["nodes"], pinned)
                    if pushed:
                        previous["dashboard_positions"] = pushed
                changed_fields = set()
                for node in project["nodes"]:
                    old = old_nodes.get(node["id"], {})
                    changed = {key for key in set(node) | set(old) if node.get(key) != old.get(key)}
                    if node.get("revision") != old.get("revision"):
                        if action == "comment.add" or action == "question.answer":
                            changed.add("comments")
                        elif action.startswith("attachment."):
                            changed.add("attachments")
                    if node["id"] == entity_id:
                        changed_fields = changed - {"revision", "field_revision_base", "field_revisions", "created_at", "updated_at"}
                    mark_node_change(project, node, changed, action, actor, timestamp(), old.get("revision", 1))
                event = None
                if action != "project.update" or set(data) != {"viewport"}:
                    event = self._event(connection, project_id, entity_id, action, actor, summary,
                                         {"data": {key: value for key, value in data.items() if key != "drag_view"}, "previous": previous,
                                         "changed_fields": sorted(changed_fields or (set(data) - {"id"})),
                                         "node_ids": self._action_node_ids(project, action, data, entity_id, previous)})
                if action == "node.archive" or (action in ("node.update", "node.progress") and "status" in data):
                    from .guidance import refresh_explanation_summary
                    refresh_explanation_summary(project)
                if action == "adoption.ready":
                    from .guidance import sync_file_trees
                    created = sync_file_trees(self, project)
                    if created:
                        self._event(connection, project_id, project_id, "storage.sync", "agent",
                                    "Published recorded storage folders", {"node_ids": created})
                if action == "comment.add":
                    node = find_entity(project, "nodes", entity_id)
                    node["comments"][-1].update(event_id=event["id"], in_history=True)
                if action == "node.rate":
                    find_entity(project, "nodes", entity_id)["rating"]["event_id"] = event["id"]
                if action == "question.create":
                    find_entity(project, "questions", entity_id)["created_event_id"] = event["id"]
                if action == "question.close":
                    find_entity(project, "questions", entity_id)["closed_event_id"] = event["id"]
                if action == "attachment.preview_request":
                    node = find_entity(project, "nodes", entity_id)
                    attachment = next(item for item in node["attachments"] if item["id"] == data["attachment_id"])
                    attachment["preview_event_id"] = event["id"]
                if action == "question.answer":
                    question = find_entity(project, "questions", entity_id)
                    question["answer_receipt"] = {"event_id": event["id"], "author": actor}
                    if actor == "user":
                        connection.execute(
                            "UPDATE events SET read_at = ? WHERE project_id = ? AND entity_id = ? "
                            "AND actor = 'agent' AND kind = 'question.create' AND read_at IS NULL",
                            (event["created_at"], project_id, entity_id),
                        )
                    if question.get("node_id"):
                        node = find_entity(project, "nodes", question["node_id"], include_archived=True)
                        node["comments"][-1].update(event_id=event["id"], in_history=True)
                        if question.get("trigger") == "comprehension" and actor == "user" and node.get("comprehension"):
                            from .guidance import refresh_explanation_summary
                            answer = question.get("answer")
                            node["comprehension"]["worked_example"] = answer if answer in ("Yes", "No", "Unsure") else "Review response"
                            refresh_explanation_summary(project)
            if action in {"event.ack", "question.close"}:
                from .interaction import compact_discussion
                compact_discussion(project)
            if actor == "agent":
                project["last_agent_update"] = timestamp()
            self._save(connection, project)
            result = (action_receipt(project, event) if receipt_only else
                      {"project": self._with_events(connection, project), "event": event})
        return result

    @staticmethod
    def _action_node_ids(project, action, data, entity_id, previous):
        if action.startswith(("node.", "attachment.")) or action in {"comment.add", "hold.request"}:
            return [entity_id]
        if action.startswith("edge."):
            edge = find_entity(project, "edges", entity_id, include_archived=True)
            node_ids = [edge["source"], edge["target"]]
            if previous:
                node_ids = [previous["source"], previous["target"]] + node_ids
            return list(dict.fromkeys(node_ids))
        if action.startswith("group."):
            node_ids = [node["id"] for node in project["nodes"] if node.get("group_id") == entity_id]
            return list(dict.fromkeys(node_ids + (previous or {}).get("node_ids", [])))
        if action == "layout.update":
            node_ids = [node["id"] for node in data.get("nodes", [])]
            node_ids.extend(node["id"] for node in (previous or {}).get("dashboard_positions", []))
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
        node.setdefault("width", 340)
        node.setdefault("height", 280)
        validate_geometry(node)
        if "x" not in node and "y" not in node:
            place_node(project, node, [node.get("parent_id"), node.get("baseline_id")])
        node.setdefault("x", 100)
        node.setdefault("y", 100)
        node.setdefault("size", "medium")
        node.setdefault("metrics", [])
        node.setdefault("fields", [])
        node.setdefault("tags", [])
        if actor == "user" and (node.get("comments") or node.get("attachments")):
            raise APIError(400, "Use comment and upload actions to add contributions")
        node.setdefault("comments", [])
        node.setdefault("attachments", [])
        node["revision"] = 1
        now = timestamp()
        node.update(created_at=now, updated_at=now, field_revision_base=1, field_revisions={})
        node.pop("hold_requested", None)
        node.pop("archived", None)
        validate_node(node, strict=True)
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
        validate_node(data, strict=True)
        self._validate_group(project, data.get("group_id"))
        if set(data) & {"baseline_id", "parent_id"}:
            self._validate_node_references(project, {**node, **data})
            changed_inputs = {key: value for key, value in data.items()
                              if key in {"baseline_id", "parent_id"} and value != node.get(key)}
            self._check_paused_inputs(project, changed_inputs, actor)
        previous = copy.deepcopy(node)
        if "comments" in previous:
            previous["comments"] = [comment for comment in previous["comments"] if not comment.get("in_history")]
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

    def _node_progress(self, project, data, actor, expected):
        require_agent(actor)
        if "observed_at" not in data:
            raise APIError(400, "Progress updates require observed_at with a timezone")
        if not set(data) & {"progress", "metrics", "status", "change_summary"}:
            raise APIError(400, "Supply progress, metrics, status or change_summary")
        validate_timestamp(data["observed_at"])
        node = find_entity(project, "nodes", data.get("id"))
        if node.get("observed_at") and datetime.fromisoformat(data["observed_at"].replace("Z", "+00:00")) < datetime.fromisoformat(node["observed_at"].replace("Z", "+00:00")):
            raise APIError(409, "This progress observation is older than the saved observation", {
                "entity_id": node["id"], "current_revision": node["revision"], "observed_at": node["observed_at"]})
        return self._node_update(project, data, actor, expected)

    def _node_evidence_add(self, project, data, actor, expected):
        return add_evidence(self, project, data, actor, expected)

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

    def _node_rate(self, project, data, actor, expected):
        if actor != "user":
            raise APIError(403, "Only the supervisor can rate a card")
        node = find_entity(project, "nodes", data.get("id"))
        if type(expected) is not int:
            raise APIError(400, "Supply the card revision for this rating")
        check_revision(node, expected)
        if node.get("rating"):
            raise APIError(409, "This edition already has a rating")
        rating = data.get("rating")
        if rating not in ("like", "dislike"):
            raise APIError(400, "Choose like or dislike")
        node["rating"] = {"value": rating, "rated_at": timestamp()}
        node["revision"] += 1
        return node["id"], ("Liked " if rating == "like" else "Requested improvement to ") + node["title"], None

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
        validate_edge(edge, strict=True)
        project["edges"].append(edge)
        return edge["id"], "Connected %s to %s" % (source["title"], target["title"]), None

    def _edge_update(self, project, data, actor, expected):
        edge = find_entity(project, "edges", data.get("id"))
        check_revision(edge, expected)
        validate_edge(data, strict=True)
        updated = {**edge, **copy.deepcopy(data)}
        source = find_entity(project, "nodes", updated.get("source"))
        target = find_entity(project, "nodes", updated.get("target"))
        if source["id"] == target["id"]:
            raise APIError(400, "Connect two different nodes")
        changes_relationship = any(updated.get(key) != edge.get(key) for key in ("source", "target", "relation"))
        if actor == "agent" and source.get("paused") and changes_relationship:
            raise APIError(409, "A paused card is unavailable as a new planning input")
        previous = copy.deepcopy(edge)
        edge.update(updated)
        edge["revision"] = edge.get("revision", 1) + 1
        return edge["id"], "Updated connection from %s to %s" % (source["title"], target["title"]), previous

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
        self._validate_group_content(group)
        group["revision"] = 1
        if actor == "user" and ("x" in data or "y" in data):
            group["owner_positioned"] = True
        group.pop("archived", None)
        validate_geometry(group)
        targets = []
        previous_members = []
        seen = set()
        for member in members:
            require_object(member, "group member")
            supported_fields(member, NESTED_FIELDS["group_member"], "group member")
            member_id = require_text(member.get("id"), "member ID", 200)
            if member_id in seen:
                raise APIError(400, "Each card can occur once in a group")
            seen.add(member_id)
            node = find_entity(project, "nodes", member_id)
            check_revision(node, member.get("expected_revision"))
            position = {key: member[key] for key in ("x", "y") if key in member}
            validate_geometry(position)
            previous_members.append({"id": member_id, "group_id": node.get("group_id"), "revision": node["revision"],
                                     **{key: node.get(key) for key in position}})
            targets.append((node, position))
        project["groups"].append(group)
        for node, position in targets:
            node.update(position, group_id=group["id"])
            node["revision"] += 1
        previous = {"members": previous_members} if previous_members else None
        return group["id"], "Added group " + group["title"], previous

    def _group_update(self, project, data, actor, expected):
        group = find_entity(project, "groups", data.get("id"))
        check_revision(group, expected)
        if "revision" in data or "archived" in data:
            raise APIError(400, "Group metadata is managed by the server")
        validate_geometry(data)
        self._validate_group_content(data)
        if "collect_enclosed" in data and not isinstance(data["collect_enclosed"], bool):
            raise APIError(400, "collect_enclosed must be a boolean")
        previous = copy.deepcopy(group)
        group.update({key: copy.deepcopy(value) for key, value in data.items() if key != "collect_enclosed"})
        if actor == "user" and ("x" in data or "y" in data):
            group["owner_positioned"] = True
        group["revision"] += 1
        collected = self._collect_enclosed_cards(project, group, previous) if data.get("collect_enclosed") else []
        summary = "Updated group " + group["title"]
        if collected:
            previous["members"] = collected
            summary += " · collected %d card%s" % (len(collected), "" if len(collected) == 1 else "s")
        return group["id"], summary, previous

    @staticmethod
    def _collect_enclosed_cards(project, group, previous):
        width, height = group.get("width", 600), group.get("height", 500)
        enlarged = width > previous.get("width", 600) or height > previous.get("height", 500)
        if group.get("collapsed") or not (enlarged or previous.get("collapsed")):
            return []
        left, top = group.get("x", 0), group.get("y", 0)
        right, bottom = left + width, top + height
        collected = []
        for node in project["nodes"]:
            if node.get("archived") or node.get("deleted") or node.get("group_id"):
                continue
            defaults = CARD_DEFAULT_DIMENSIONS.get(node.get("size"), CARD_DEFAULT_DIMENSIONS["medium"])
            x, y = node.get("x", 0), node.get("y", 0)
            node_width = node.get("width", defaults["width"])
            node_height = node.get("height", defaults["height"])
            if left <= x and top <= y and x + node_width <= right and y + node_height <= bottom:
                collected.append({"id": node["id"], "group_id": node.get("group_id"), "revision": node["revision"]})
                node["group_id"] = group["id"]
                node["revision"] += 1
        return collected

    def _group_delete(self, project, data, actor, expected):
        group = find_entity(project, "groups", data.get("id"))
        check_revision(group, expected)
        previous = copy.deepcopy(group)
        group["archived"] = True
        group["revision"] = group.get("revision", 1) + 1
        previous["node_ids"] = [node["id"] for node in project["nodes"] if node.get("group_id") == group["id"]]
        for node in project["nodes"]:
            if node.get("group_id") == group["id"]:
                node["group_id"] = None
                node["revision"] += 1
        return group["id"], "Ungrouped " + group["title"], previous

    @staticmethod
    def _validate_group_content(data):
        for key in ("title", "color"):
            if key in data:
                require_text(data[key], key, 500)
        if "collapsed" in data and not isinstance(data["collapsed"], bool):
            raise APIError(400, "collapsed must be a boolean")

    def _adoption_ready(self, project, data, actor, expected):
        require_agent(actor)
        check_revision(project, expected)
        if "summary" in data:
            require_text(data["summary"], "summary", 10000)
        previous = copy.deepcopy(project["adoption"])
        project["adoption"].update(initial_graph_ready=True, ready_at=timestamp(), ready_by="agent")
        project["adoption"].update(data)
        return project["id"], "Published the initial project graph", previous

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
                    supported_fields(patch, VIEWPORT_FIELDS, "viewport")
                    validate_geometry(patch)
                    if "saved" in patch and not isinstance(patch["saved"], bool):
                        raise APIError(400, "Viewport saved must be a boolean")
                if key == "settings":
                    validate_settings(patch, strict=True)
                    if patch.get("codebase_optimization_enabled"):
                        if actor != "user":
                            raise APIError(403, "Only the supervisor can enable codebase optimization")
                        if not project["adoption"]["initial_graph_ready"]:
                            raise APIError(409, "Publish the initial project graph before enabling codebase optimization")
                if key == "settings" and "field_visibility" in patch:
                    visibility = patch["field_visibility"]
                    patch = {**patch, "field_visibility": {**project[key].get("field_visibility", {}), **visibility}}
                project[key].update(copy.deepcopy(patch))
        summary = "Updated project preferences" if "settings" in data else "Updated project overview"
        if "kind" in data:
            summary = "Changed project type to " + project["kind"]
        return project["id"], summary, previous

    def _layout_update(self, project, data, actor, expected):
        check_revision(project, expected)
        if set(data) - {"nodes", "groups", "drag_view"}:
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
                if collection == "groups" and actor == "user" and ("x" in changes or "y" in changes):
                    changes["owner_positioned"] = True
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
        from .interaction import MAX_MESSAGE_LENGTH
        node = find_entity(project, "nodes", data.get("node_id") or data.get("id"))
        body = require_text(data.get("body"), "body", MAX_MESSAGE_LENGTH).strip()
        if not body:
            raise APIError(400, "Write a comment before saving")
        comment = {"id": uuid4().hex, "body": body, "author": actor, "created_at": timestamp()}
        node.setdefault("comments", []).append(comment)
        node["revision"] += 1
        return node["id"], "Commented on " + node["title"], None

    def _hold_request(self, project, data, actor, expected):
        node = find_entity(project, "nodes", data.get("id") or data.get("node_id"))
        check_revision(node, expected)
        if "requested" in data and not isinstance(data["requested"], bool):
            raise APIError(400, "requested must be a boolean")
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
        for key in ("preview_url", "image_url"):
            if node.get(key) == attachment.get("url"):
                node.pop(key)
        node["revision"] += 1
        return node["id"], "Removed attachment " + attachment["name"], previous

    def _attachment_preview_request(self, project, data, actor, expected):
        node, attachment = self._node_attachment(project, data, expected)
        previous = copy.deepcopy(attachment)
        attachment["preview_status"] = "pending"
        attachment["preview_requested_at"] = timestamp()
        attachment.pop("preview_read_at", None)
        attachment.pop("preview_acted_at", None)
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
        from .interaction import MAX_MESSAGE_LENGTH
        question = find_entity(project, "questions", data.get("id"))
        check_revision(question, expected)
        if question.get("status") == "closed":
            raise APIError(409, "This question has closed")
        if question.get("trigger") == "comprehension":
            from .briefing import accepts_questions
            node = find_entity(project, "nodes", question.get("node_id"), include_archived=True)
            if question.get("status") == "closed" or not accepts_questions(node):
                raise APIError(409, "This explanation check has closed")
        previous = copy.deepcopy(question)
        question["answer"] = require_text(data.get("answer"), "answer", MAX_MESSAGE_LENGTH).strip()
        if not question["answer"]:
            raise APIError(400, "Write an answer before saving")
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
        from .briefing import accepts_questions
        from .interaction import DEFAULT_ANSWERS, MAX_MESSAGE_LENGTH, MAX_OPEN_QUESTIONS
        require_agent(actor)
        validate_question(data, strict=True)
        if data.get("node_id"):
            if not accepts_questions(find_entity(project, "nodes", data["node_id"])):
                raise APIError(409, "This card is outside the active research")
        eligible = {node["id"] for node in project["nodes"] if accepts_questions(node)}
        if sum(accepts_questions(item) and not item.get("answer") and item.get("status") not in ("answered", "closed")
               and (not item.get("node_id") or item["node_id"] in eligible) for item in project["questions"]) >= MAX_OPEN_QUESTIONS:
            raise APIError(409, "Resolve or close an existing question before asking another")
        question = copy.deepcopy(data)
        question["id"] = uuid4().hex
        question["prompt"] = require_text(question.get("prompt"), "prompt", MAX_MESSAGE_LENGTH).strip()
        if not question["prompt"]:
            raise APIError(400, "Write the decision or question before saving")
        question["options"] = question.get("options") or list(DEFAULT_ANSWERS)
        for key, limit in (("options", 8), ("examples", 6)):
            entries = question.get(key, [])
            if len(entries) > limit or any(len(json.dumps(item, ensure_ascii=False)) > MAX_MESSAGE_LENGTH for item in entries):
                raise APIError(400, "Keep question " + key + " brief")
        question["status"] = "open"
        question["revision"] = 1
        project["questions"].append(question)
        return question["id"], "Asked " + question["prompt"], None

    def _question_close(self, project, data, actor, expected):
        require_agent(actor)
        question = find_entity(project, "questions", data.get("id"))
        check_revision(question, expected)
        if question.get("answer") or question.get("status") in ("answered", "closed"):
            raise APIError(409, "This question is already settled")
        reason = require_text(data.get("reason"), "reason", 1000).strip()
        if not reason:
            raise APIError(400, "Explain why this question is no longer needed")
        previous = copy.deepcopy(question)
        question.update(status="closed", closed_at=timestamp(), revision=question.get("revision", 1) + 1)
        return question["id"], "Closed question: " + reason, previous

    def _resource_upsert(self, project, data, actor, expected):
        require_agent(actor)
        validate_resource(data, strict=True)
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
        nodes = {node["id"]: node for node in project["nodes"]}
        questions = {question["id"]: question for question in project["questions"]}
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
                question = questions.get(row["entity_id"]) if row["kind"] == "question.answer" else None
                answer = (question or {}).get("answer_receipt") or {}
                if answer.get("event_id") == row["id"]:
                    answer.update(read_at=read_at, acted_at=acted_at)
                for node_id in node_ids:
                    node = nodes.get(node_id)
                    if node is None:
                        continue
                    rating = node.get("rating") or {}
                    if rating.get("event_id") == row["id"]:
                        rating.update(read_at=read_at, acted_at=acted_at)
                    for comment in node.get("comments", []):
                        if comment.get("event_id") == row["id"]:
                            comment["read_at"] = read_at
                            comment["acted_at"] = acted_at
                            node["revision"] += 1
                            mark_node_change(project, node, {"comments"}, "event.ack", actor, now,
                                             node["revision"] - 1, touch_activity=False)
                    for attachment in node.get("attachments", []):
                        if attachment.get("preview_event_id") == row["id"]:
                            attachment["preview_read_at"] = read_at
                            attachment["preview_acted_at"] = acted_at
                            node["revision"] += 1
                            mark_node_change(project, node, {"attachments"}, "event.ack", actor, now,
                                             node["revision"] - 1, touch_activity=False)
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
                mark_node_change(project, node, {"attachments"}, "attachment.add", actor, timestamp(), node["revision"] - 1)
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
            if project.get("evidence_demo") or project.get("demo_revision") == 3:
                changed_nodes = []
                for node in project["nodes"]:
                    replay = node.get("replay")
                    if not replay or replay.get("kind") != "recorded" or not replay.get("frames") or node.get("archived"):
                        continue
                    replay["cursor"] = (replay.get("cursor", 0) + 1) % len(replay["frames"])
                    node["revision"] += 1
                    changed_nodes.append(node["id"])
                event = self._event(connection, project_id, project_id, "demo.replay", "agent",
                                    "Advanced recorded evidence playback", {"recorded_playback": True, "node_ids": changed_nodes})
                self._save(connection, project)
                return {"project": self._with_events(connection, project), "event": event}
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
        if source is None and project_id in {"research-demo", "competition-demo", "application-demo"}:
            from .legacy_demo import build_projects as legacy_projects
            source = next(item for item in legacy_projects() if item["id"] == project_id)
        if source is None:
            raise APIError(404, "This historical demo template is unavailable. Its existing graph and evidence are preserved.")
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
                       "run_publications": [{**dict(row), "receipt": json.loads(row["receipt"])}
                                            for row in connection.execute("SELECT * FROM run_publications WHERE project_id = ?", (project_id,))],
                       "events": [self._event_dict(row) for row in connection.execute(
                           "SELECT * FROM events WHERE project_id = ? ORDER BY id", (project_id,))]}
            for path in attachment_paths:
                if path.is_file():
                    shutil.copy2(str(path), str(history_directory / path.name))
            (history_directory / "workspace.json").write_text(json.dumps(history, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            connection.execute("DELETE FROM attachments WHERE project_id = ?", (project_id,))
            connection.execute("DELETE FROM run_publications WHERE project_id = ?", (project_id,))
            connection.execute("DELETE FROM events WHERE project_id = ?", (project_id,))
            self._seed_events(connection, project, initial_events)
            self._save(connection, project)
            result = {"project": self._with_events(connection, project), "history_path": str(history_directory)}
        for path in attachment_paths:
            path.unlink(missing_ok=True)
        return result
