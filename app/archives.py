"""Portable local project snapshots with bounded validation and atomic imports."""

import copy
import hashlib
import io
import json
import mimetypes
import os
import re
from pathlib import Path, PurePosixPath
import shutil
import stat
import tempfile
from uuid import uuid4
from urllib.parse import unquote, urlsplit
import zipfile

from .store import (APIError, MAX_UPLOAD, KINDS, NODE_TYPES, assign_node_numbers, initialize_adoption, require_object,
                    require_text, timestamp, validate_edge, validate_geometry, validate_json,
                    validate_node, validate_question, validate_resource, validate_settings, validate_timestamp)


MAX_ARCHIVE = 2 * 1024 * 1024 * 1024
MAX_EXPANDED = 8 * 1024 * 1024 * 1024
MAX_MANIFEST = 128 * 1024 * 1024
MAX_ENTRIES = 20000
MAX_COLLECTION = 1000000
MAX_EVENTS = 1000000
HISTORY_CHUNK_TARGET = 8 * 1024 * 1024
MAX_HISTORY_CHUNK = 32 * 1024 * 1024
MAX_EVENT = 32 * 1024 * 1024
V1_HISTORY_THRESHOLD = 32 * 1024 * 1024
ARCHIVE_FORMAT = "autoresearch-project"
LOCAL_REFERENCE = re.compile(r"(?<![A-Za-z0-9:/])/(?:files|demo(?:-assets)?)/[^\s<>\"'\]\[()]+")
SCIENTIFIC_FIELDS = {"paths", "fields", "metrics", "configuration", "config", "parameters", "tags", "source_data"}


def strings_in(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from strings_in(item)
    elif isinstance(value, list):
        for item in value:
            yield from strings_in(item)


def _write_archive_file(archive, record, source):
    digest = hashlib.sha256()
    size = 0
    with source.open("rb") as input_file, archive.open(record["path"], "w", force_zip64=True) as output_file:
        while True:
            chunk = input_file.read(65536)
            if not chunk:
                break
            digest.update(chunk)
            output_file.write(chunk)
            size += len(chunk)
            if size > MAX_UPLOAD:
                raise APIError(413, "Snapshot attachment exceeds the 32 MB per-file limit")
    if size != record["size"]:
        raise APIError(409, "An attachment changed while the snapshot was being prepared")
    record["sha256"] = digest.hexdigest()


def _demo_urls(value, urls):
    for text, _ in evidence_strings(value):
        for match in LOCAL_REFERENCE.finditer(text):
            if match.group().startswith(("/demo-assets/", "/demo/")):
                urls.add(urlsplit(match.group()).path)
                if len(urls) >= MAX_ENTRIES:
                    raise APIError(413, "Snapshot references too many evidence assets")


def _write_history(store, connection, project_id, archive, urls):
    """Stream one event at a time; each JSONL chunk has an independently checked digest."""
    chunks, record, stream, digest = [], None, None, None
    total = count = 0
    try:
        for row in connection.execute("SELECT * FROM events WHERE project_id = ? ORDER BY id", (project_id,)):
            event = store._event_dict(row)
            _demo_urls(event, urls)
            line = json.dumps(event, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8") + b"\n"
            count += 1
            if len(line) > MAX_EVENT or count > MAX_EVENTS:
                raise APIError(413, "Snapshot history exceeds the per-event or event-count limit")
            if stream is not None and record["size"] + len(line) > HISTORY_CHUNK_TARGET:
                stream.close()
                record["sha256"] = digest.hexdigest()
                stream = None
            if stream is None:
                if len(chunks) >= MAX_ENTRIES - 1:
                    raise APIError(413, "Snapshot history needs too many chunks")
                record = {"path": "history/%06d.jsonl" % len(chunks), "size": 0, "count": 0}
                chunks.append(record)
                stream = archive.open(record["path"], "w", force_zip64=True)
                digest = hashlib.sha256()
            stream.write(line)
            digest.update(line)
            record["size"] += len(line)
            record["count"] += 1
            total += len(line)
            if total > MAX_EXPANDED:
                raise APIError(413, "Expanded snapshot history exceeds the 8 GB limit")
    finally:
        if stream is not None:
            stream.close()
            record["sha256"] = digest.hexdigest()
    return chunks, total


def export_project(store, project_id, web_dir=None, destination=None):
    with store.connect() as connection:
        connection.execute("BEGIN")
        project = store._load(connection, project_id)
        from .visits import overlay_visits
        overlay_visits(connection, project)
        history_size, event_count, largest = connection.execute("""SELECT COALESCE(SUM(length(CAST(payload AS BLOB)) +
            6 * length(CAST(summary AS BLOB)) + 6 * COALESCE(length(CAST(response AS BLOB)),0) + 1024),0), COUNT(*)
            , COALESCE(MAX(length(CAST(payload AS BLOB)) + 6 * length(CAST(summary AS BLOB)) +
                          6 * COALESCE(length(CAST(response AS BLOB)),0) + 1024),0)
            FROM events WHERE project_id = ?""", (project_id,)).fetchone()
        if event_count > MAX_EVENTS or history_size > MAX_EXPANDED:
            raise APIError(413, "Snapshot history exceeds the event-count or expanded-size limit")
        project_size = len(json.dumps(project, ensure_ascii=False).encode("utf-8"))
        if project_size > MAX_MANIFEST:
            raise APIError(413, "The project document exceeds the 128 MB snapshot manifest limit")
        version = 2 if history_size + project_size > V1_HISTORY_THRESHOLD else 1
        if largest > MAX_EVENT:
            # Preserve the earlier format's ability to carry a large single
            # audit record when its entire manifest still has a safe bound.
            if history_size + project_size > MAX_MANIFEST:
                raise APIError(413, "History needs chunking, but an event exceeds the 32 MB chunked-record limit")
            version = 1
        events = ([store._event_dict(row) for row in connection.execute(
            "SELECT * FROM events WHERE project_id = ? ORDER BY id", (project_id,))] if version == 1 else None)
        attachments = [dict(row) for row in connection.execute(
            "SELECT * FROM attachments WHERE project_id = ? ORDER BY rowid", (project_id,))]
        files = []
        total_size = 0
        output = io.BytesIO() if destination is None else Path(destination)
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            urls = set()
            _demo_urls(project, urls)
            history = None
            if version == 2:
                history, total_size = _write_history(store, connection, project_id, archive, urls)
            else:
                _demo_urls(events, urls)
            for attachment in attachments:
                path = store.attachments_dir / attachment["storage_name"]
                if path.is_symlink() or not path.is_file():
                    raise APIError(409, "A stored attachment is missing; restore it before exporting")
                total_size += path.stat().st_size
                if total_size > MAX_EXPANDED:
                    raise APIError(413, "Project attachments exceed the 8 GB expanded snapshot limit")
                record = {key: attachment[key] for key in ("id", "name", "mime", "size", "created_at")}
                record.update(path="attachments/" + attachment["id"] + ".blob",
                              url="/files/%s/%s" % (project_id, attachment["id"]))
                _write_archive_file(archive, record, path)
                files.append(record)
            # Demo evidence is shipped as static local assets. Preserve referenced
            # assets in the snapshot so imported cards keep their original evidence.
            for url in sorted(urls):
                if web_dir is None:
                    raise APIError(409, "This snapshot needs the dashboard's local demo evidence directory")
                relative = PurePosixPath(unquote(url).lstrip("/"))
                if ".." in relative.parts or "\\" in unquote(url) or "\0" in unquote(url):
                    raise APIError(400, "A demo asset reference has an invalid local path")
                path = Path(web_dir).resolve()
                for part in relative.parts:
                    path = path / part
                    if path.is_symlink():
                        raise APIError(403, "Snapshot assets must be local regular files")
                if not path.is_file() or path.stat().st_size > MAX_UPLOAD:
                    raise APIError(409, "A referenced demo asset is unavailable or exceeds the attachment limit")
                total_size += path.stat().st_size
                if total_size > MAX_EXPANDED:
                    raise APIError(413, "Project attachments exceed the 8 GB expanded snapshot limit")
                record = {"id": "asset-" + uuid4().hex, "name": path.name, "size": path.stat().st_size,
                          "mime": mimetypes.guess_type(path.name)[0] or "application/octet-stream",
                          "url": url, "created_at": project["updated_at"]}
                record["path"] = "attachments/" + record["id"] + ".blob"
                _write_archive_file(archive, record, path)
                files.append(record)
            manifest = {"format": ARCHIVE_FORMAT, "version": version, "exported_at": timestamp(),
                        "project": project, "attachments": files}
            manifest["events" if version == 1 else "history"] = events if version == 1 else history
            manifest_bytes = json.dumps(manifest, ensure_ascii=False, allow_nan=False).encode("utf-8")
            if (len(manifest_bytes) > MAX_MANIFEST or len(archive.infolist()) >= MAX_ENTRIES
                    or total_size + len(manifest_bytes) > MAX_EXPANDED):
                raise APIError(413, "Project history exceeds the supported snapshot size")
            archive.writestr("manifest.json", manifest_bytes)
        size = len(output.getbuffer()) if destination is None else output.stat().st_size
        if size > MAX_ARCHIVE:
            raise APIError(413, "Compressed snapshot exceeds the 2 GB limit")
        return output.getvalue() if destination is None else output


def validate_project(project):
    require_object(project, "project")
    require_text(project.get("id"), "project id", 200)
    require_text(project.get("name"), "project name", 300)
    if project.get("kind") not in tuple(KINDS):
        raise APIError(400, "Snapshot project type is unknown")
    settings = require_object(project.get("settings", {}), "settings")
    validate_settings(settings)
    if "adoption" in project:
        adoption = require_object(project["adoption"], "adoption")
        if "initial_graph_ready" in adoption and not isinstance(adoption["initial_graph_ready"], bool):
            raise APIError(400, "Snapshot initial_graph_ready must be a boolean")
        if "ready_at" in adoption:
            validate_timestamp(adoption["ready_at"], "ready_at")
        for key in ("ready_by", "summary"):
            if key in adoption:
                require_text(adoption[key], key, 10000)
    require_object(project.get("viewport", {}), "viewport")
    validate_geometry(project.get("viewport", {}))
    collections = {}
    for key in ("nodes", "edges", "groups", "resources", "questions"):
        records = project.get(key)
        if not isinstance(records, list) or len(records) > MAX_COLLECTION:
            raise APIError(400, "Snapshot collections must contain at most %d records" % MAX_COLLECTION)
        identifiers = set()
        for record in records:
            require_object(record, key + " record")
            record_id = require_text(record.get("id"), "record id", 200)
            if not record_id or record_id in identifiers:
                raise APIError(400, "Snapshot record IDs must be unique within each collection")
            identifiers.add(record_id)
            if isinstance(record.get("revision", 1), bool) or not isinstance(record.get("revision", 1), int):
                raise APIError(400, "Snapshot revisions must be integers")
        collections[key] = identifiers
    by_id = {item["id"]: item for item in project["nodes"]}
    for node in project["nodes"]:
        if node.get("type", "card") not in tuple(NODE_TYPES):
            raise APIError(400, "Snapshot contains an unknown card type")
        validate_node(node)
        for key, collection in (("group_id", "groups"), ("host_id", "resources"),
                                ("parent_id", "nodes"), ("baseline_id", "nodes")):
            if node.get(key) and node[key] not in collections[collection]:
                raise APIError(400, "Snapshot card references an absent record")
    completed = set()
    for node in project["nodes"]:
        parent = node["id"]
        seen = set()
        while parent:
            if parent in completed:
                break
            if parent in seen:
                raise APIError(400, "Snapshot lineage contains a cycle")
            seen.add(parent)
            parent = by_id[parent].get("parent_id")
        completed.update(seen)
    for edge in project["edges"]:
        validate_edge(edge)
        if edge.get("source") not in collections["nodes"] or edge.get("target") not in collections["nodes"]:
            raise APIError(400, "Snapshot connection references an absent card")
    for group in project["groups"]:
        validate_geometry(group)
        require_text(group.get("title", ""), "group title", 500)
    for item in project["resources"]:
        validate_resource(item)
    for question in project["questions"]:
        validate_question(question)
        if question.get("node_id") and question["node_id"] not in collections["nodes"]:
            raise APIError(400, "Snapshot question references an absent card")


def _read_manifest(archive):
    entries = archive.infolist()
    names = [entry.filename for entry in entries]
    name_set = set(names)
    if len(entries) > MAX_ENTRIES or len(names) != len(name_set) or "manifest.json" not in name_set:
        raise APIError(400, "Snapshot has duplicate entries, too many files or no manifest")
    total = 0
    for entry in entries:
        path = PurePosixPath(entry.filename)
        if (path.is_absolute() or ".." in path.parts or "\\" in entry.filename or "\0" in entry.filename
                or path.as_posix() != entry.filename or entry.is_dir() or entry.flag_bits & 1
                or stat.S_IFMT(entry.external_attr >> 16) not in (0, stat.S_IFREG)):
            raise APIError(400, "Snapshot entries must be unencrypted regular files with safe relative paths")
        maximum = (MAX_MANIFEST if entry.filename == "manifest.json" else
                   MAX_HISTORY_CHUNK if entry.filename.startswith("history/") else MAX_UPLOAD)
        if entry.file_size > maximum:
            raise APIError(413, "A snapshot entry exceeds its size limit")
        total += entry.file_size
    if total > MAX_EXPANDED:
        raise APIError(413, "Expanded snapshot exceeds the 8 GB limit")
    try:
        manifest = json.loads(archive.read("manifest.json").decode("utf-8"))
        validate_json(manifest)
    except (ValueError, UnicodeError, RecursionError):
        raise APIError(400, "Snapshot manifest must contain finite UTF-8 JSON")
    require_object(manifest, "manifest")
    if manifest.get("format") != ARCHIVE_FORMAT or manifest.get("version") not in (1, 2):
        raise APIError(400, "Unsupported snapshot format")
    validate_project(manifest.get("project"))
    files = manifest.get("attachments")
    if not isinstance(files, list):
        raise APIError(400, "Snapshot attachments must be an array")
    ids, paths, urls = set(), {"manifest.json"}, set()
    for item in files:
        require_object(item, "attachment record")
        for key in ("id", "name", "mime", "path", "sha256", "url", "created_at"):
            require_text(item.get(key), "attachment " + key, 2000)
        if (not item["id"] or item["id"] in ids or item["url"] in urls
                or item["path"] in paths or not item["path"].startswith("attachments/")):
            raise APIError(400, "Snapshot attachment identities and paths must be unique")
        if isinstance(item.get("size"), bool) or not isinstance(item.get("size"), int) or item["size"] < 0:
            raise APIError(400, "Snapshot attachment sizes must be nonnegative integers")
        if item["path"] not in name_set or archive.getinfo(item["path"]).file_size != item.get("size"):
            raise APIError(400, "Snapshot attachment size or file is missing")
        if not item["url"].startswith(("/files/", "/demo-assets/", "/demo/")):
            raise APIError(400, "Snapshot attachment URLs must be local evidence references")
        ids.add(item["id"])
        paths.add(item["path"])
        urls.add(item["url"])
    if manifest["version"] == 2:
        history = manifest.get("history")
        if not isinstance(history, list) or "events" in manifest:
            raise APIError(400, "Version 2 snapshots declare chunked history")
        count = 0
        for chunk in history:
            require_object(chunk, "history chunk")
            path = chunk.get("path")
            require_text(path, "history path", 2000)
            if (path in paths or not path.startswith("history/") or not path.endswith(".jsonl")
                    or path not in name_set or type(chunk.get("size")) is not int or chunk["size"] < 0
                    or archive.getinfo(path).file_size != chunk["size"]
                    or type(chunk.get("count")) is not int or chunk["count"] < 1
                    or not isinstance(chunk.get("sha256"), str) or not re.fullmatch(r"[0-9a-f]{64}", chunk["sha256"])):
                raise APIError(400, "History chunk metadata, size or digest is invalid")
            count += chunk["count"]
            if count > MAX_EVENTS:
                raise APIError(413, "Snapshot exceeds the supported event count")
            paths.add(path)
    if paths != name_set:
        raise APIError(400, "Snapshot contains files outside its manifest")
    if manifest["version"] == 1 and "events" not in manifest:
        raise APIError(400, "Version 1 snapshots require a history array")
    events = manifest.get("events", [])
    if not isinstance(events, list) or len(events) > MAX_EVENTS:
        raise APIError(400, "Snapshot history must be an array")
    event_ids = set()
    for event in events:
        validate_event(event)
        if event["id"] in event_ids:
            raise APIError(400, "Snapshot event IDs must be unique positive integers")
        event_ids.add(event["id"])
    validate_attachment_references([manifest["project"], events], urls, manifest["project"]["id"])
    return manifest


def validate_event(event):
    require_object(event, "event")
    if type(event.get("id")) is not int or not 1 <= event["id"] <= 9223372036854775807:
        raise APIError(400, "Snapshot event IDs must be unique positive integers")
    if event.get("actor") not in ("user", "agent", "dashboard"):
        raise APIError(400, "Snapshot event actor must be user, agent or dashboard")
    require_text(event.get("kind"), "event kind", 100)
    require_text(event.get("summary"), "event summary")
    require_object(event.get("payload"), "event payload")
    if event.get("entity_id") is not None:
        require_text(event["entity_id"], "event entity ID", 200)
    if event.get("response") is not None:
        require_text(event["response"], "event response")
    for key in ("created_at", "read_at", "acted_at"):
        if event.get(key) is not None:
            validate_timestamp(event[key], "event " + key)


def evidence_strings(value):
    """Identify evidence URLs without interpreting scientific paths or table values."""
    if isinstance(value, dict):
        for key, item in value.items():
            if key in SCIENTIFIC_FIELDS:
                continue
            if key == "table" and isinstance(item, dict):
                columns = [column.get("key") for column in item.get("columns", []) if column.get("kind") in ("image", "link", "markdown")]
                for row in item.get("rows", []):
                    for column in columns:
                        if isinstance(row.get(column), str):
                            yield row[column], True
                for field in ("source_url",):
                    if isinstance(item.get(field), str):
                        yield item[field], True
            elif isinstance(item, str):
                if key.endswith("path") or key in {"path", "storage_name"}:
                    continue
                yield item, key in {"url", "image_url", "preview_url", "source_url"}
            else:
                yield from evidence_strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from evidence_strings(item)


def validate_attachment_references(value, urls, project_id=None):
    for text, explicit in evidence_strings(value):
        for match in LOCAL_REFERENCE.finditer(text):
            path = urlsplit(match.group()).path
            if path not in urls and path.rstrip(".,;:") in urls:
                path = path.rstrip(".,;:")
            canonical = bool(project_id and path.startswith("/files/" + project_id + "/"))
            if path.startswith("/files/") and (explicit or canonical) and path not in urls:
                raise APIError(400, "Snapshot history references a missing local attachment")
def snapshot_events(archive, manifest):
    if manifest["version"] == 1:
        yield from sorted(manifest["events"], key=lambda event: event["id"])
        return
    previous = 0
    urls = {item["url"] for item in manifest["attachments"]}
    for chunk in manifest["history"]:
        digest = hashlib.sha256()
        count = size = 0
        with archive.open(chunk["path"]) as stream:
            while True:
                line = stream.readline(MAX_EVENT + 1)
                if not line:
                    break
                size += len(line)
                count += 1
                if len(line) > MAX_EVENT or size > MAX_HISTORY_CHUNK or count > chunk["count"]:
                    raise APIError(413, "A history event or chunk exceeds its declared limit")
                digest.update(line)
                if not line.endswith(b"\n"):
                    raise APIError(400, "History chunks require complete JSON lines")
                try:
                    event = json.loads(line.decode("utf-8"))
                    validate_json(event)
                except (ValueError, UnicodeError, RecursionError):
                    raise APIError(400, "Snapshot history must contain finite UTF-8 JSON lines")
                validate_event(event)
                if event["id"] <= previous:
                    raise APIError(400, "Chunked history event IDs must be unique and ascending")
                previous = event["id"]
                validate_attachment_references(event, urls, manifest["project"]["id"])
                yield event
        if size != chunk["size"] or count != chunk["count"] or digest.hexdigest() != chunk["sha256"]:
            raise APIError(400, "History chunk length, count or digest does not match its manifest")


def _rewrite(value, identifiers, urls, events, key=""):
    if isinstance(value, dict):
        if key == "table":
            result = copy.deepcopy(value)
            columns = [column.get("key") for column in value.get("columns", []) if column.get("kind") in ("image", "link", "markdown")]
            for row in result.get("rows", []):
                for column in columns:
                    if isinstance(row.get(column), str):
                        row[column] = _rewrite(row[column], identifiers, urls, events, "url")
            if isinstance(result.get("source_url"), str):
                result["source_url"] = _rewrite(result["source_url"], identifiers, urls, events, "url")
        else:
            result = {name: (copy.deepcopy(item) if name in SCIENTIFIC_FIELDS else _rewrite(item, identifiers, urls, events, name))
                      for name, item in value.items()}
        return result
    if isinstance(value, list):
        return [_rewrite(item, identifiers, urls, events, key) for item in value]
    if isinstance(value, str):
        if key == "url" and value.startswith("/briefing.html?project="):
            base, separator, fragment = value.partition("#")
            old_project = base.split("=", 1)[1]
            if old_project in identifiers:
                return "/briefing.html?project=" + identifiers[old_project] + separator + fragment
        if key.endswith("path") or key in {"path", "storage_name"}:
            return value
        if value in urls:
            return urls[value]
        def replace_reference(match):
            reference = match.group()
            path = urlsplit(reference).path
            if path not in urls and path.rstrip(".,;:") in urls:
                path = path.rstrip(".,;:")
            return urls.get(path, path) + reference[len(path):]
        value = LOCAL_REFERENCE.sub(replace_reference, value)
    return value


def _remap_ids(record, identifiers, keys):
    if isinstance(record, dict):
        for key in keys:
            if isinstance(record.get(key), str):
                record[key] = identifiers.get(record[key], record[key])


def _remap_node_ids(node, identifiers):
    if not isinstance(node, dict):
        return
    _remap_ids(node, identifiers, ("id", "group_id", "host_id", "baseline_id", "parent_id", "primary_attachment_id"))
    for attachment in node.get("attachments", []) if isinstance(node.get("attachments"), list) else []:
        _remap_ids(attachment, identifiers, ("id", "preview_attachment_id"))
    for comment in node.get("comments", []) if isinstance(node.get("comments"), list) else []:
        _remap_ids(comment, identifiers, ("question_id",))
    if isinstance(node.get("live_figures"), dict):
        for figure in node["live_figures"].values():
            _remap_figure_ids(figure, identifiers)


def _remap_figure_ids(figure, identifiers):
    _remap_ids(figure, identifiers, ("attachment_id",))
    if isinstance(figure, dict) and isinstance(figure.get("pinned_ids"), list):
        figure["pinned_ids"] = [identifiers.get(value, value) if isinstance(value, str) else value for value in figure["pinned_ids"]]


def _remap_project_ids(project, identifiers):
    _remap_ids(project, identifiers, ("id", "explanation_memory_id"))
    for node in project["nodes"]:
        _remap_node_ids(node, identifiers)
    for collection, keys in (("edges", ("id", "source", "target")), ("groups", ("id",)),
                             ("resources", ("id",)), ("questions", ("id", "node_id"))):
        for item in project[collection]:
            _remap_ids(item, identifiers, keys)
    _remap_ids(project.get("latest_research_activity"), identifiers, ("node_id",))


def _remap_audit_ids(event, identifiers):
    _remap_ids(event, identifiers, ("project_id", "entity_id"))
    payload = event["payload"]
    if isinstance(payload.get("node_ids"), list):
        payload["node_ids"] = [identifiers.get(value, value) if isinstance(value, str) else value for value in payload["node_ids"]]
    _remap_ids(payload, identifiers, ("node_id",))
    kind = event["kind"]
    for key in ("data", "previous"):
        item = payload.get(key)
        if kind.startswith("node."):
            _remap_node_ids(item, identifiers)
        elif kind.startswith("edge."):
            _remap_ids(item, identifiers, ("id", "source", "target"))
        elif kind.startswith("attachment."):
            _remap_ids(item, identifiers, ("id", "node_id", "attachment_id", "preview_attachment_id"))
        elif kind.startswith("question.") or kind in ("comment.add", "hold.request"):
            _remap_ids(item, identifiers, ("id", "node_id"))
        elif kind == "run.publish" and isinstance(item, dict):
            _remap_node_ids(item.get("node"), identifiers)
            for source in item.get("sources", []):
                _remap_ids(source, identifiers, ("source",))
        elif kind == "figure.update" and isinstance(item, dict):
            _remap_figure_ids(item.get("figure") if key == "data" else item, identifiers)
    _remap_ids(payload.get("attachment"), identifiers, ("id", "preview_attachment_id"))


def _remap_receipt(record, events, key="event_id"):
    if isinstance(record, dict) and type(record.get(key)) is int:
        record[key] = events.get(record[key], record[key])


def _remap_node_receipts(node, events):
    """Audit identifiers have meaning only at their defined schema locations."""
    if not isinstance(node, dict):
        return
    for key in ("comments", "guidance_rules"):
        for record in node.get(key, []) if isinstance(node.get(key), list) else []:
            _remap_receipt(record, events)
    for record in node.get("attachments", []) if isinstance(node.get("attachments"), list) else []:
        _remap_receipt(record, events, "preview_event_id")
    _remap_receipt(node.get("comprehension"), events)
    _remap_receipt(node.get("rating"), events)


def _remap_question_receipts(question, events):
    if not isinstance(question, dict):
        return
    _remap_receipt(question, events, "created_event_id")
    _remap_receipt(question, events, "closed_event_id")
    _remap_receipt(question.get("answer_receipt"), events)


def _remap_audit_receipts(event, events):
    payload = event["payload"]
    kind = event["kind"]
    if kind.startswith("question."):
        _remap_question_receipts(payload.get("previous"), events)
    if kind == "event.ack":
        for record in (payload, payload.get("data")):
            if isinstance(record, dict) and isinstance(record.get("ids"), list):
                record["ids"] = [events.get(value, value) if type(value) is int else value for value in record["ids"]]
    elif kind.startswith("node."):
        for record in (payload.get("data"), payload.get("previous")):
            _remap_node_receipts(record, events)
    elif kind == "run.publish":
        data = payload.get("data")
        if isinstance(data, dict):
            _remap_node_receipts(data.get("node"), events)
    elif kind.startswith("attachment."):
        for record in (payload.get("attachment"), payload.get("previous")):
            _remap_receipt(record, events, "preview_event_id")
    elif kind == "memory.update":
        for record in (payload.get("data"), payload.get("previous")):
            _remap_receipt(record, events)


def _attachment_aliases(value, identifiers, urls):
    """Static demo IDs are aliases only in actual attachment records."""
    records = []
    if not isinstance(value, dict):
        return
    def append_node(node):
        if isinstance(node, dict) and isinstance(node.get("attachments"), list):
            records.extend(node["attachments"])
    if isinstance(value.get("nodes"), list):
        for node in value["nodes"]:
            append_node(node)
    elif isinstance(value.get("payload"), dict):
        payload, kind = value["payload"], value.get("kind", "")
        if kind.startswith("node."):
            for node in (payload.get("data"), payload.get("previous")):
                append_node(node)
        elif kind.startswith("attachment."):
            records.extend((payload.get("attachment"), payload.get("previous")))
        elif kind == "run.publish":
            node = payload.get("data", {}).get("node", {})
            append_node(node)
    for item in records:
        if isinstance(item, dict) and isinstance(item.get("url"), str) and item["url"] in urls and isinstance(item.get("id"), str):
            identifiers[item["id"]] = urls[item["url"]].rsplit("/", 1)[-1]


def import_project(store, content, receipt_only=False):
    source = io.BytesIO(content) if isinstance(content, bytes) else Path(content)
    size = len(content) if isinstance(content, bytes) else source.stat().st_size
    if size > MAX_ARCHIVE:
        raise APIError(413, "Snapshot exceeds the 2 GB upload limit")
    staged_directory = None
    installed = []
    committed = False
    try:
        with zipfile.ZipFile(source) as archive:
            manifest = _read_manifest(archive)
            staged_directory = Path(tempfile.mkdtemp(prefix="snapshot-import-", dir=str(store.runtime_dir)))
            project_id = uuid4().hex
            old_project_id = manifest["project"]["id"]
            identifiers = {old_project_id: project_id}
            urls = {}
            records = []
            for item in manifest["attachments"]:
                new_id = uuid4().hex
                identifiers[item["id"]] = new_id
                urls[item["url"]] = "/files/%s/%s" % (project_id, new_id)
                record = {**item, "id": new_id, "storage_name": new_id + ".blob"}
                digest = hashlib.sha256()
                written = 0
                with archive.open(item["path"]) as input_file, (staged_directory / record["storage_name"]).open("xb") as output_file:
                    while True:
                        chunk = input_file.read(65536)
                        if not chunk:
                            break
                        digest.update(chunk)
                        output_file.write(chunk)
                        written += len(chunk)
                        if written > item["size"] or written > MAX_UPLOAD:
                            raise APIError(413, "An expanded attachment exceeds its declared size")
                    output_file.flush()
                    os.fsync(output_file.fileno())
                if written != item["size"]:
                    raise APIError(400, "Snapshot attachment length does not match its manifest")
                if digest.hexdigest() != item["sha256"]:
                    raise APIError(400, "Snapshot attachment checksum does not match its manifest")
                records.append(record)
            _attachment_aliases(manifest["project"], identifiers, urls)
            with store.connect() as connection:
                connection.execute("BEGIN IMMEDIATE")
                project = copy.deepcopy(manifest["project"])
                project["id"] = project_id
                project.pop("events", None)
                project.pop("pending_count", None)
                project.pop("unresolved_count", None)
                project["imported_from"] = {"project_id": old_project_id, "imported_at": timestamp(),
                                            "exported_at": manifest.get("exported_at"), "demo": project.get("demo", False)}
                project["demo"] = False
                project["revision"] = 1
                project["updated_at"] = timestamp()
                assign_node_numbers(project)
                initialize_adoption(project, source="import", reset_optimization=True)
                connection.execute("INSERT INTO projects VALUES (?, ?, ?, ?)",
                                   (project_id, json.dumps(project), timestamp(), project["updated_at"]))
                event_ids = {}
                for old in snapshot_events(archive, manifest):
                    _attachment_aliases(old, identifiers, urls)
                    cursor = connection.execute("""INSERT INTO events (project_id, entity_id, kind, actor, summary, payload,
                                                created_at, read_at, acted_at, response) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                        (project_id, old.get("entity_id"), old["kind"], old["actor"], old["summary"], json.dumps(old["payload"]),
                         old.get("created_at") or timestamp(), old.get("read_at"), old.get("acted_at"), old.get("response")))
                    event_ids[old["id"]] = cursor.lastrowid
                project = _rewrite(project, identifiers, urls, event_ids)
                _remap_project_ids(project, identifiers)
                for node in project["nodes"]:
                    _remap_node_receipts(node, event_ids)
                for question in project["questions"]:
                    _remap_question_receipts(question, event_ids)
                memory = project.get("interaction_memory")
                if isinstance(memory, dict) and isinstance(memory.get("guidance_rules"), list):
                    for rule in memory["guidance_rules"]:
                        _remap_receipt(rule, event_ids)
                project["imported_from"]["project_id"] = old_project_id
                for row in connection.execute("SELECT * FROM events WHERE project_id = ? ORDER BY id", (project_id,)):
                    event = store._event_dict(row)
                    event = _rewrite(event, identifiers, urls, event_ids)
                    _remap_audit_ids(event, identifiers)
                    _remap_audit_receipts(event, event_ids)
                    connection.execute("UPDATE events SET entity_id = ?, payload = ?, summary = ?, response = ? WHERE id = ?",
                                       (event["entity_id"], json.dumps(event["payload"]), event["summary"], event.get("response"), event["id"]))
                safe_mimes = {"image/png", "image/jpeg", "image/gif", "image/webp", "application/pdf", "text/plain", "text/csv"}
                for record in records:
                    mime = record["mime"] if record["mime"] in safe_mimes else "application/octet-stream"
                    destination = store.attachments_dir / record["storage_name"]
                    (staged_directory / record["storage_name"]).rename(destination)
                    installed.append(destination)
                    connection.execute("INSERT INTO attachments VALUES (?, ?, ?, ?, ?, ?, ?)",
                                       (record["id"], project_id, Path(record["name"]).name, mime, record["size"],
                                        record["storage_name"], record["created_at"]))
                connection.execute("UPDATE projects SET document = ? WHERE id = ?", (json.dumps(project), project_id))
            committed = True
        if receipt_only:
            return {"project_id": project_id, "project_revision": project["revision"], "imported": True,
                    "event_count": len(event_ids), "node_count": len(project["nodes"]), "snapshot_version": manifest["version"]}
        return {"project": store.get_project(project_id), "imported": True}
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError, EOFError) as error:
        raise APIError(400, "Snapshot archive could not be read") from error
    finally:
        if not committed:
            for path in installed:
                path.unlink(missing_ok=True)
        if staged_directory is not None:
            shutil.rmtree(staged_directory, ignore_errors=True)
