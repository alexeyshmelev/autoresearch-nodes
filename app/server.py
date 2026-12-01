"""Loopback HTTP service for the shared local canvas and agent API."""

from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
from pathlib import Path
import platform
import signal
import socket
import sqlite3
import sys
import tempfile
import threading
import traceback
from urllib.parse import parse_qs, quote, unquote, urlsplit

from .store import APIError, MAX_UPLOAD, Store, require_object, require_text, supported_fields, timestamp
from . import VERSION
from .contracts import api_contract
from .archives import MAX_ARCHIVE, export_project, import_project
from .fields import FIELD_CATALOG
from .resources import LocalResourceMonitor, workspace_root
from .skills import SkillLibrary
from .workflow import event_page, get_event, node_inputs, search_nodes


LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
CSP = "; ".join((
    "default-src 'self'", "script-src 'self'", "style-src 'self' 'unsafe-inline'",
    "img-src 'self' blob: data:", "font-src 'self'", "connect-src 'self'",
    "object-src 'none'", "frame-src 'self'", "frame-ancestors 'self'",
    "base-uri 'none'", "form-action 'self'"
))


class DashboardHandler(BaseHTTPRequestHandler):
    server_version = "Autoresearch/" + VERSION

    def __init__(self, *args, store, web_dir, **kwargs):
        self.store = store
        self.web_dir = Path(web_dir).resolve()
        super().__init__(*args, **kwargs)

    def log_message(self, format_string, *args):
        # Routine polling remains quiet. Failed requests retain short diagnostics.
        if len(args) > 1 and str(args[1]).isdigit() and int(args[1]) < 400:
            return
        sys.stderr.write("%s %s\n" % (timestamp(), format_string % args))

    def _check_origin(self):
        host = self.headers.get("Host", "")
        try:
            address = urlsplit("http://" + host)
            valid_host = (address.hostname in LOCAL_HOSTS and address.port == self.server.server_port
                          and address.username is None and address.password is None
                          and not address.path and not address.query and not address.fragment)
        except ValueError:
            valid_host = False
        if not valid_host:
            raise APIError(403, "Use this dashboard's loopback address")
        origin = self.headers.get("Origin")
        if origin:
            try:
                source = urlsplit(origin)
                valid_origin = (source.scheme == "http" and source.hostname in LOCAL_HOSTS
                                and source.port == self.server.server_port and not source.username
                                and not source.path and not source.query and not source.fragment)
            except ValueError:
                valid_origin = False
            if not valid_origin:
                raise APIError(403, "Cross-origin requests are unavailable")
        if self.headers.get("Sec-Fetch-Site") == "cross-site":
            raise APIError(403, "Open the dashboard directly to use its local API")

    def _headers(self, status, mime, length, disposition=None, cache_control="no-store"):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", cache_control)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", CSP)
        if disposition:
            self.send_header("Content-Disposition", disposition)
        self.end_headers()

    def _json(self, payload, status=200):
        content = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self._headers(status, "application/json; charset=utf-8", len(content))
        if self.command != "HEAD":
            self.wfile.write(content)

    def _body_length(self, maximum):
        if self.headers.get("Transfer-Encoding"):
            raise APIError(400, "Send a request with a known Content-Length")
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            raise APIError(400, "Invalid Content-Length")
        if length < 0:
            raise APIError(400, "Invalid Content-Length")
        if length > maximum:
            raise APIError(413, "Request exceeds the upload limit")
        self.connection.settimeout(30)
        return length

    def _body(self, maximum):
        length = self._body_length(maximum)
        content = self.rfile.read(length)
        if len(content) != length:
            raise APIError(400, "The upload was interrupted")
        return content

    def _read_json(self):
        content = self._body(8 * 1024 * 1024)
        if not content:
            return {}
        if self.headers.get("Content-Type", "").split(";", 1)[0].strip() != "application/json":
            raise APIError(415, "Send JSON with Content-Type application/json")
        try:
            value = json.loads(content.decode("utf-8"), parse_constant=self._reject_constant)
        except (ValueError, UnicodeDecodeError, RecursionError):
            raise APIError(400, "Request body must be valid finite JSON")
        return require_object(value)

    @staticmethod
    def _reject_constant(value):
        raise ValueError("Non-finite JSON number")

    def do_HEAD(self):
        self._dispatch(self._get)

    def do_GET(self):
        self._dispatch(self._get)

    def do_POST(self):
        self._dispatch(self._post)

    def do_OPTIONS(self):
        self._dispatch(lambda: self._json({"error": "Cross-origin API access is unavailable"}, 405))

    def _dispatch(self, action):
        try:
            self._check_origin()
            action()
        except APIError as error:
            payload = {"error": error.message}
            if error.details is not None:
                payload["details"] = error.details
            self._json(payload, error.status)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except (socket.timeout, TimeoutError):
            self.close_connection = True
        except Exception:
            traceback.print_exc(file=sys.stderr)
            self._json({"error": "The local server could not complete this request"}, 500)

    def _route(self):
        request = urlsplit(self.path)
        path = unquote(request.path)
        return path, [part for part in path.split("/") if part], parse_qs(request.query, keep_blank_values=True)

    def _get(self):
        path, parts, query = self._route()
        if path == "/api/health":
            self._json({"ok": True, "runtime_dir": str(self.store.runtime_dir), "version": VERSION, "pid": os.getpid()})
            return
        if path == "/api/field-catalog":
            self._json({"fields": FIELD_CATALOG})
            return
        if path == "/api/contract":
            self._json(api_contract())
            return
        if path == "/api/resources/local":
            with self.server.telemetry_lock:
                if self.server.resource_monitor is None:
                    self.server.resource_monitor = LocalResourceMonitor(self.web_dir.parent, self.store.runtime_dir)
                monitor = self.server.resource_monitor
            self._json(monitor.sample())
            return
        if path == "/api/info":
            self._json({
                "name": "Autoresearch", "version": VERSION, "local_only": True,
                "backend": {"language": "Python", "python_version": platform.python_version(),
                            "http": "Python standard library HTTP server", "database": "SQLite",
                            "sqlite_version": sqlite3.sqlite_version},
                "skill_count": len(self._skills_listing()["skills"]),
                "paths": {"application_root": str(self.web_dir.parent),
                          "project_root": str(workspace_root(self.web_dir.parent, self.store.runtime_dir)),
                          "runtime_dir": str(self.store.runtime_dir), "database": str(self.store.database_path)},
            })
            return
        if path == "/api/skills":
            self._json(self._skills_listing())
            return
        if path == "/api/skills/file":
            self._json(self._skill_file(query.get("path", [""])[0]))
            return
        if path == "/favicon.svg":
            payload = (self.web_dir / "favicon.svg").read_bytes()
            if "unread" in query:
                from xml.etree import ElementTree

                value = query["unread"][0]
                if not value.isascii() or not value.isdigit() or len(value) > 16 or not 1 <= int(value) <= 2**53 - 1:
                    raise APIError(400, "Invalid notification count")
                label = str(int(value))
                font_size = min(44, 84 // len(label))
                svg = ElementTree.fromstring(payload)
                namespace = "{http://www.w3.org/2000/svg}"
                for child in list(svg):
                    if child.tag == namespace + "title":
                        child.text = f"{label} unread"
                    elif child.tag != namespace + "rect":
                        svg.remove(child)
                ElementTree.SubElement(svg, namespace + "text", {
                    "x": "32", "y": "32", "dominant-baseline": "central", "text-anchor": "middle",
                    "fill": "#fff8ee", "font-family": "sans-serif", "font-size": str(font_size), "font-weight": "700",
                }).text = label
                payload = ElementTree.tostring(svg, encoding="utf-8")
            self._headers(200, "image/svg+xml", len(payload), cache_control="private, max-age=300")
            if self.command != "HEAD":
                self.wfile.write(payload)
            return
        if parts[:2] == ["api", "projects"]:
            if len(parts) == 2:
                self._json({"projects": self.store.list_projects()})
                return
            if len(parts) == 4 and parts[3] == "inbox":
                from .interaction import inbox
                self._json(inbox(self.store, parts[2]))
                return
            if len(parts) == 4 and parts[3] == "memory":
                from .guidance import read_memory
                self._json(read_memory(self.store, parts[2]))
                return
            if len(parts) == 5 and parts[3] == "questions":
                from .store import find_entity
                with self.store.connect() as connection:
                    project = self.store._load(connection, parts[2])
                    self._json({"question": find_entity(project, "questions", parts[4])})
                return
            if len(parts) == 4 and parts[3] == "file-tree":
                from .directory import local_tree, owning_directory, recorded_tree, tree_text
                root = owning_directory(self.store.runtime_dir, parts[2])
                if root:
                    try:
                        structure = local_tree(root, structured=True)
                    except APIError:
                        pass
                    else:
                        self._json({"tree": tree_text(structure), "structure": structure})
                        return
                briefing = self.store.briefings.get(self.store, parts[2])
                structure = recorded_tree(briefing.storage, structured=True)
                self._json({"tree": tree_text(structure), "structure": structure})
                return
            if len(parts) == 4 and parts[3] == "artifact-preview":
                from .directory import owning_directory, read_artifact
                root = owning_directory(self.store.runtime_dir, parts[2])
                location = require_text(query.get("path", [""])[0], "path", 4096)
                mime, length, content = read_artifact(root, location, head=self.command == "HEAD")
                self._headers(200, mime + ("; charset=utf-8" if mime.startswith("text/") else ""), length)
                if self.command != "HEAD":
                    self.wfile.write(content)
                return
            if len(parts) == 4 and parts[3] == "directory":
                from .directory import directory_page, owning_directory
                root = owning_directory(self.store.runtime_dir, parts[2])
                self._json(directory_page(root, query.get("folder", [""])[0], query.get("after", [""])[0]))
                return
            if len(parts) == 4 and parts[3] in ("briefing", "canvas"):
                briefing = self.store.briefings.get(self.store, parts[2])
                params = {key: values[0] for key, values in query.items()}
                result = briefing.canvas(params.get("focus")) if parts[3] == "canvas" else briefing.read(params)
                if parts[3] == "canvas" or params.get("section") == "card":
                    from .visits import overlay_visits
                    nodes = result["nodes"] if parts[3] == "canvas" else [result]
                    with self.store.connect() as connection:
                        overlay_visits(connection, briefing.project, nodes)
                if parts[3] == "briefing" and params.get("section", "overview") == "overview":
                    from .directory import owning_directory
                    result["has_local_directory"] = owning_directory(self.store.runtime_dir, parts[2]) is not None
                self._json(result)
                return
            if len(parts) == 3:
                self._json(self.store.get_project(parts[2]))
                return
            if len(parts) == 4 and parts[3] == "sync":
                from .workflow import bounded_integer
                base = bounded_integer(query["base"][0], "base") if "base" in query else None
                self._json(self.server.canvas_updates.update(self.store.get_project(parts[2]), base))
                return
            if len(parts) == 4 and parts[3] == "events":
                if set(query) & {"after", "through", "limit", "actor", "node", "summary"}:
                    options = {key: query[key][0] for key in ("after", "through", "limit", "actor", "node") if key in query}
                    self._json(event_page(self.store, parts[2], pending=query.get("pending") == ["1"],
                                          unresolved=query.get("unresolved") == ["1"],
                                          summary=query.get("summary") != ["0"], **options))
                    return
                self._json({"events": self.store.events(parts[2], pending=query.get("pending") == ["1"],
                                                        unresolved=query.get("unresolved") == ["1"])})
                return
            if len(parts) == 5 and parts[3] == "events":
                self._json({"event": get_event(self.store, parts[2], parts[4])})
                return
            if len(parts) == 5 and parts[3:] == ["nodes", "search"]:
                options = {key: query[key][0] for key in ("q", "run_key", "status", "source", "evidence_path", "after", "limit") if key in query}
                self._json(search_nodes(self.store, parts[2], include_archived=query.get("include_archived") == ["1"], **options))
                return
            if len(parts) == 6 and parts[3] == "nodes" and parts[5] == "inputs":
                options = {key: query[key][0] for key in ("after", "limit") if key in query}
                self._json(node_inputs(self.store, parts[2], parts[4], **options))
                return
            if len(parts) == 5 and parts[3] == "nodes":
                self._json({"node": self.store.get_node(parts[2], parts[4])})
                return
            if len(parts) == 4 and parts[3] == "export":
                descriptor, temporary = tempfile.mkstemp(prefix="snapshot-export-", suffix=".zip", dir=str(self.store.runtime_dir))
                os.close(descriptor)
                try:
                    path = export_project(self.store, parts[2], self.web_dir, Path(temporary))
                    self._file(path, "application/zip", "attachment; filename=autoresearch-project.zip")
                finally:
                    Path(temporary).unlink(missing_ok=True)
                return
        if len(parts) == 3 and parts[0] == "files":
            attachment = self.store.attachment(parts[1], parts[2])
            disposition = "attachment" if attachment["mime"] == "application/octet-stream" else "inline"
            self._file(attachment["path"], attachment["mime"],
                       disposition + "; filename*=UTF-8''" + quote(attachment["name"]))
            return
        if parts and parts[0] in {"api", "files"}:
            raise APIError(404, "Endpoint was not found")
        static_path = (self.web_dir / (path.lstrip("/") or "index.html")).resolve()
        try:
            static_path.relative_to(self.web_dir)
        except ValueError:
            raise APIError(403, "This path is outside the application")
        if not static_path.is_file():
            raise APIError(404, "Page or asset was not found")
        mime = mimetypes.guess_type(str(static_path))[0] or "application/octet-stream"
        if mime.startswith("text/") or mime in {"application/javascript", "application/json"}:
            mime += "; charset=utf-8"
        self._file(static_path, mime)

    def _skills_listing(self):
        return SkillLibrary(self.web_dir.parent, self.store.runtime_dir).listing()

    def _skill_file(self, requested_path):
        return SkillLibrary(self.web_dir.parent, self.store.runtime_dir).read(requested_path)

    def _file(self, path, mime, disposition=None):
        self._headers(200, mime, path.stat().st_size, disposition)
        if self.command == "HEAD":
            return
        with path.open("rb") as source:
            while True:
                chunk = source.read(65536)
                if not chunk:
                    break
                self.wfile.write(chunk)

    def _post(self):
        path, parts, query = self._route()
        if parts == ["api", "projects", "import"]:
            remaining = self._body_length(MAX_ARCHIVE)
            descriptor, temporary = tempfile.mkstemp(prefix="snapshot-upload-", suffix=".zip", dir=str(self.store.runtime_dir))
            try:
                with os.fdopen(descriptor, "wb") as output:
                    while remaining:
                        chunk = self.rfile.read(min(65536, remaining))
                        if not chunk:
                            raise APIError(400, "The snapshot upload was interrupted")
                        output.write(chunk)
                        remaining -= len(chunk)
                self._json(import_project(self.store, Path(temporary), receipt_only=query.get("receipt") == ["1"]), 201)
            finally:
                Path(temporary).unlink(missing_ok=True)
            return
        if parts == ["api", "projects"]:
            body = self._read_json()
            supported_fields(body, {"name", "kind", "description"}, "project creation")
            project = self.store.create_project(body.get("name"), body.get("kind", "research"), body.get("description", ""))
            self._json({"project": project}, 201)
            return
        if len(parts) < 4 or parts[:2] != ["api", "projects"]:
            raise APIError(404, "Endpoint was not found")
        project_id = parts[2]
        if len(parts) == 5 and parts[3] == "figures":
            from .figures import publish_figure
            if query.get("actor") != ["agent"]:
                raise APIError(403, "An agent publishes a named research figure")
            try:
                expected = int(query.get("expected_revision", [""])[0])
            except ValueError:
                raise APIError(400, "Supply the expected card revision")
            mime = self.headers.get("Content-Type", "").split(";", 1)[0]
            result = publish_figure(self.store, project_id, parts[4], query.get("slot", [""])[0],
                                    query.get("name", [""])[0], query.get("source_data", [""])[0],
                                    self._body(MAX_UPLOAD), mime, expected, query.get("pin_previous") == ["1"])
            self._json(result)
            return
        if len(parts) == 4 and parts[3] == "attachments":
            content = self._body(MAX_UPLOAD)
            try:
                x = float(query.get("x", [100])[0])
                y = float(query.get("y", [100])[0])
            except ValueError:
                raise APIError(400, "Attachment coordinates must be numbers")
            result = self.store.add_attachment(project_id, query.get("filename", [""])[0], content,
                                               self.headers.get("Content-Type"), query.get("node_id", [None])[0], x, y,
                                               actor=query.get("actor", ["user"])[0])
            self._json(result, 201)
            return
        body = self._read_json()
        if len(parts) == 4 and parts[3] == "inbox":
            from .interaction import mark_inbox_read
            self._json(mark_inbox_read(self.store, project_id, body))
            return
        if len(parts) == 4 and parts[3] == "visits":
            from .visits import record_visit
            self._json(record_visit(self.store, project_id, body))
            return
        if len(parts) == 4 and parts[3] in ("comprehension", "memory", "storage-maps"):
            from .guidance import sync_storage, write_comprehension, write_rule
            writer = {"memory": write_rule, "storage-maps": sync_storage, "comprehension": write_comprehension}[parts[3]]
            self._json(writer(self.store, project_id, body))
            return
        if len(parts) == 4 and parts[3] == "actions":
            supported_fields(body, {"action", "data", "actor", "expected_revision"}, "action request")
            self._json(self.store.apply_action(project_id, body.get("action"), body.get("data", {}),
                                              body.get("actor", "user"), body.get("expected_revision"),
                                              receipt_only=query.get("receipt") == ["1"], dashboard_layout=True))
            return
        if len(parts) == 5 and parts[3:] == ["demo", "step"]:
            self._json(self.store.demo_step(project_id))
            return
        if len(parts) == 5 and parts[3:] == ["demo", "reset"]:
            self._json(self.store.reset_demo(project_id))
            return
        raise APIError(404, "Endpoint was not found")


class LocalHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, *args, **kwargs):
        from .canvas_updates import CanvasUpdates
        self.canvas_updates = CanvasUpdates()
        self.telemetry_lock = threading.Lock()
        self.resource_monitor = None
        super().__init__(*args, **kwargs)


def run_server(runtime_dir, web_dir, host="127.0.0.1", port=8765, demo=False):
    if host not in LOCAL_HOSTS:
        raise ValueError("Autoresearch binds to loopback addresses only")
    store = Store(runtime_dir)
    if demo:
        store.ensure_demo_projects()
    handler = partial(DashboardHandler, store=store, web_dir=web_dir)
    server_class = LocalHTTPServer
    if host == "::1":
        class IPv6LocalHTTPServer(LocalHTTPServer):
            address_family = socket.AF_INET6
        server_class = IPv6LocalHTTPServer
    with server_class((host, port), handler) as server:
        visible_host = "[::1]" if host == "::1" else "127.0.0.1"
        url = "http://%s:%d" % (visible_host, server.server_port)
        metadata = {"url": url, "pid": os.getpid(), "runtime_dir": str(store.runtime_dir), "started_at": timestamp()}
        metadata_path = store.runtime_dir / "server.json"
        temporary_path = store.runtime_dir / ("server.%d.json" % os.getpid())
        temporary_path.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
        temporary_path.replace(metadata_path)
        print("Autoresearch is available at " + url, flush=True)
        previous_handler = None
        if threading.current_thread() is threading.main_thread():
            previous_handler = signal.signal(signal.SIGTERM, _interrupt_server)
        from .canvas_layout import maintain_canvases
        stop_layout = threading.Event()
        layout_worker = threading.Thread(target=maintain_canvases, args=(store, stop_layout), daemon=True)
        layout_worker.start()
        try:
            server.serve_forever(poll_interval=0.25)
        except KeyboardInterrupt:
            pass
        finally:
            stop_layout.set()
            layout_worker.join()
            if previous_handler is not None:
                signal.signal(signal.SIGTERM, previous_handler)
            try:
                if json.loads(metadata_path.read_text(encoding="utf-8")).get("pid") == os.getpid():
                    metadata_path.unlink()
            except (OSError, ValueError):
                pass


def _interrupt_server(signum, frame):
    raise KeyboardInterrupt
