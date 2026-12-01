#!/usr/bin/env python3
"""Start a local research workspace and exchange records with its agent API."""

import argparse
import fcntl
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

from app.store import APIError


ROOT = Path(__file__).resolve().parent
COPY_ITEMS = ("autoresearch.py", "AGENTS.md", "README.md", "app", "web", "skills")


class LocalAPIRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("The local agent API must respond directly. Redirects are blocked.")


def read_json(path):
    with Path(path).open(encoding="utf-8") as handle:
        return json.load(handle)


def print_json(value):
    print(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False))


def local_url(value):
    parsed = urllib.parse.urlsplit(value)
    if (parsed.scheme != "http" or parsed.hostname not in ("127.0.0.1", "localhost", "::1")
            or parsed.username or parsed.password or parsed.query or parsed.fragment
            or parsed.path not in ("", "/")):
        raise ValueError("The agent interface requires an HTTP loopback address.")
    return value.rstrip("/")


def request(base_url, path, method="GET", data=None, raw=None, content_type=None, binary=False, length=None, destination=None, timeout=20):
    headers = {}
    body = raw
    if data is not None:
        body = json.dumps(data, allow_nan=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    elif raw is not None:
        headers["Content-Type"] = content_type or "application/octet-stream"
        if length is not None:
            headers["Content-Length"] = str(length)
    req = urllib.request.Request(local_url(base_url) + path, data=body, method=method, headers=headers)
    # Loopback traffic stays on the Mac even when the shell has proxy variables.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), LocalAPIRedirectHandler())
    try:
        with opener.open(req, timeout=timeout) as response:
            if destination is not None:
                shutil.copyfileobj(response, destination, length=65536)
                return None
            return response.read() if binary else json.load(response)
    except urllib.error.HTTPError as error:
        try:
            detail = json.loads(error.read().decode("utf-8"))
        except (ValueError, UnicodeError):
            detail = {"error": error.reason}
        message = "HTTP {}: {}".format(error.code, detail.get("error", detail))
        if isinstance(detail, dict) and detail.get("details") is not None:
            message += "\n" + json.dumps(detail["details"], ensure_ascii=False, indent=2)
        raise ValueError(message) from error


def running_server(runtime):
    record_path = runtime / "server.json"
    if not record_path.is_file():
        return None
    try:
        record = read_json(record_path)
        health = request(record["url"], "/api/health")
        if (Path(health["runtime_dir"]).resolve() == runtime.resolve()
                and record.get("pid") == health.get("pid")):
            return record
    except (OSError, ValueError, KeyError, urllib.error.URLError):
        pass
    return None


def start_server(runtime, port=0, demo=False):
    runtime.mkdir(parents=True, exist_ok=True)
    with (runtime / "start.lock").open("a", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return start_locked_server(runtime, port, demo)


def start_locked_server(runtime, port, demo):
    existing = running_server(runtime)
    if existing:
        if demo:
            from app.store import Store
            Store(runtime).ensure_demo_projects()
        return existing
    runtime.mkdir(parents=True, exist_ok=True)
    command = [sys.executable, "-B", str(ROOT / "autoresearch.py"),
               "--runtime", str(runtime), "serve", "--port", str(port)]
    if demo:
        command.append("--demo")
    with (runtime / "server.log").open("a", encoding="utf-8") as log:
        process = subprocess.Popen(command, cwd=str(ROOT), stdin=subprocess.DEVNULL,
                                   stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    for _ in range(100):
        record = running_server(runtime)
        if record and record.get("pid") == process.pid:
            return record
        if process.poll() is not None:
            raise ValueError("The server exited. Inspect {}.".format(runtime / "server.log"))
        time.sleep(0.1)
    raise ValueError("Startup is taking longer than expected. Inspect {} before retrying.".format(
        runtime / "server.log"))


def stop_server(runtime):
    record = running_server(runtime)
    if not record:
        return {"stopped": True, "message": "This workspace has no responding local server."}
    os.kill(record["pid"], signal.SIGTERM)
    for _ in range(50):
        if not running_server(runtime):
            return {"stopped": True, "url": record["url"]}
        time.sleep(0.1)
    raise ValueError("The server is still responding. Inspect its local log before retrying.")


def git_literal(value):
    if any(character in value for character in "\n\r\x00"):
        raise ValueError("Project paths must be representable as a single Git exclusion line.")
    return "".join("\\" + character if character in "\\*?[]" else character for character in value)


def add_local_exclusion(project_root, destination):
    """Protect the wrapper through local metadata in existing Git repositories."""
    try:
        probe = subprocess.run(["git", "-C", str(project_root), "rev-parse", "--show-toplevel"],
                               text=True, capture_output=True, check=False)
    except FileNotFoundError:
        probe = None
    if probe is not None and probe.returncode == 0:
        git_root = Path(probe.stdout.strip()).resolve()
        exclude_probe = subprocess.run(
            ["git", "-C", str(project_root), "rev-parse", "--git-path", "info/exclude"],
            text=True, capture_output=True, check=True)
        exclude_file = Path(exclude_probe.stdout.strip())
        if not exclude_file.is_absolute():
            exclude_file = project_root / exclude_file
        relative = destination.relative_to(git_root)
    else:
        return None
    parent = relative.parent.as_posix()
    prefix = "" if parent == "." else git_literal(parent) + "/"
    patterns = ["/" + git_literal(relative.as_posix()) + "/",
                "/" + prefix + ".autoresearch-setup-*/"]
    existing = exclude_file.read_text(encoding="utf-8") if exclude_file.exists() else ""
    missing = [pattern for pattern in patterns if pattern not in existing.splitlines()]
    if missing:
        exclude_file.parent.mkdir(parents=True, exist_ok=True)
        with exclude_file.open("a", encoding="utf-8") as handle:
            if existing and not existing.endswith("\n"):
                handle.write("\n")
            handle.write("\n# Local autoresearch workspace\n" + "\n".join(missing) + "\n")
    return str(exclude_file)


def initialize_project(args):
    from app.upgrade import record_install, resume_instance

    project_root = Path(args.directory).expanduser().resolve()
    if project_root == ROOT or ROOT in project_root.parents:
        raise ValueError("Use a project outside this template. The master has dedicated demo workspaces.")
    project_root.mkdir(parents=True, exist_ok=True)
    destination = project_root / ".autoresearch"
    if destination.exists():
        upgrade = resume_instance(ROOT, destination, COPY_ITEMS, request, running_server, stop_server,
                                  no_start=args.no_start)
        result = {"workspace": str(destination), "project_id": upgrade["project_id"], "upgrade": upgrade,
                  "git_exclusion": add_local_exclusion(project_root, destination) or str(destination / ".gitignore")}
        if not args.no_start:
            command = [sys.executable, "-B", str(destination / "autoresearch.py"), "start"]
            if upgrade.get("restart_required"):
                port = urllib.parse.urlsplit(upgrade["previous_server"]["url"]).port
                if port:
                    command.extend(["--port", str(port)])
            completed = subprocess.run(command, cwd=str(destination), capture_output=True, text=True, check=False)
            if completed.returncode:
                raise ValueError("Workspace preserved. Dashboard restart needs attention: " + completed.stderr.strip())
            result["server"] = json.loads(completed.stdout)
        return result
    for name in COPY_ITEMS:
        source = ROOT / name
        if not source.exists():
            raise ValueError("The template is incomplete: {}".format(source))
        if source.is_symlink() or (source.is_dir() and any(path.is_symlink() for path in source.rglob("*"))):
            raise ValueError("Template files must be local files, without symbolic links: {}".format(source))
    exclusion = add_local_exclusion(project_root, destination)
    staging = Path(tempfile.mkdtemp(prefix=".autoresearch-setup-", dir=str(project_root)))
    try:
        for name in COPY_ITEMS:
            source = ROOT / name
            target = staging / name
            if source.is_dir():
                shutil.copytree(source, target, ignore=shutil.ignore_patterns("__pycache__", ".DS_Store"))
            else:
                shutil.copy2(source, target)
        (staging / ".gitignore").write_text("# This workspace stays local to this Mac.\n*\n", encoding="utf-8")
        runtime = staging / "local"
        from app.store import Store
        store = Store(runtime)
        project = store.create_project(args.name or project_root.name, args.kind, args.description)
        metadata = {"project_root": str(project_root), "project_id": project["id"],
                    "template_source": str(ROOT), "local_only": True,
                    "adoption_policy": "Read existing project files and publish the graph before supervisor optimization opt-in."}
        metadata["framework_version"] = record_install(staging, COPY_ITEMS)["version"]
        (runtime / "instance.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
        if destination.exists():
            raise ValueError("An autoresearch workspace was created concurrently. Resume that instance.")
        staging.rename(destination)
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    result = {"workspace": str(destination), "project_id": project["id"],
              "git_exclusion": exclusion or str(destination / ".gitignore"),
              "codebase_optimization_enabled": False, "initial_graph_ready": False}
    if not args.no_start:
        command = [sys.executable, "-B", str(destination / "autoresearch.py"), "start"]
        completed = subprocess.run(command, cwd=str(destination), capture_output=True, text=True, check=False)
        if completed.returncode:
            raise ValueError("Workspace created. Startup needs attention: " + completed.stderr.strip())
        result["server"] = json.loads(completed.stdout)
    return result


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", type=Path, default=ROOT / "local", help="Local state directory")
    parser.add_argument("--url", help="Loopback address of an already running instance")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, help_text in (("serve", "Run the server in this terminal"),
                            ("start", "Start a persistent local server")):
        command = commands.add_parser(name, help=help_text)
        command.add_argument("--port", type=int, default=0)
        command.add_argument("--demo", action="store_true", help="Create three sample workspaces")
    init = commands.add_parser("init", help="Copy the template into a project and start its server")
    init.add_argument("directory")
    init.add_argument("--name")
    init.add_argument("--kind", choices=("research", "competition", "application"), default="research")
    init.add_argument("--description", default="")
    init.add_argument("--no-start", action="store_true")
    commands.add_parser("projects", help="List project workspaces")
    commands.add_parser("stop", help="Stop this instance's verified local server")
    graph = commands.add_parser("graph", help="Read the current graph, settings, and feedback")
    graph.add_argument("project")
    node = commands.add_parser("node", help="Read a card by its ID or quoted #number")
    node.add_argument("project")
    node.add_argument("reference")
    search = commands.add_parser("search", help="Find cards through a bounded query")
    search.add_argument("project")
    search.add_argument("--query", default="")
    for option in ("run-key", "status", "source", "evidence-path"):
        search.add_argument("--" + option)
    search.add_argument("--after", type=int, default=0)
    search.add_argument("--limit", type=int, default=50)
    search.add_argument("--include-archived", action="store_true")
    inputs = commands.add_parser("inputs", help="Read a card, its evidence and direct source eligibility")
    inputs.add_argument("project")
    inputs.add_argument("reference")
    inputs.add_argument("--after", type=int, default=0)
    inputs.add_argument("--limit", type=int, default=50)
    event = commands.add_parser("event", help="Read one complete audit event")
    event.add_argument("project")
    event.add_argument("event_id", type=int)
    export = commands.add_parser("export", help="Save a portable local snapshot ZIP")
    export.add_argument("project")
    export.add_argument("output", type=Path)
    restore = commands.add_parser("import", help="Import a local snapshot ZIP as a new project")
    restore.add_argument("file", type=Path)
    restore.add_argument("--receipt", action="store_true", help="Return the imported project identity without its full graph")
    commands.add_parser("resources", help="Read measured local Mac and dashboard server usage")
    commands.add_parser("contract", help="Read supported actions, card fields, and adoption policy")
    events = commands.add_parser("events", help="Read ordered supervisor changes")
    events.add_argument("project")
    filters = events.add_mutually_exclusive_group()
    filters.add_argument("--pending", action="store_true", help="Read all unread user changes")
    filters.add_argument("--unresolved", action="store_true", help="Include read but unacted changes")
    events.add_argument("--summary", action="store_true", help="Bounded compact events in ascending ID order")
    events.add_argument("--after", type=int)
    events.add_argument("--through", type=int)
    events.add_argument("--limit", type=int)
    events.add_argument("--actor", choices=("user", "agent"))
    events.add_argument("--node", help="Filter events affecting a card ID or quoted #number")
    act = commands.add_parser("act", help="Apply an agent action through the shared API")
    act.add_argument("project")
    act.add_argument("action")
    payload = act.add_mutually_exclusive_group(required=True)
    payload.add_argument("--data", help="JSON object for a small action")
    payload.add_argument("--data-file", type=Path, help="Readable JSON file for a larger action")
    act.add_argument("--expected-revision", type=int)
    act.add_argument("--receipt", action="store_true", help="Return identifiers and revisions without the full graph")
    publish = commands.add_parser("publish", help="Atomically publish a run and input edges from JSON")
    publish.add_argument("project")
    publish.add_argument("--data-file", type=Path, required=True)
    publish.add_argument("--receipt", action="store_true", help="Return the durable publication receipt only")
    ack = commands.add_parser("ack", help="Explicitly acknowledge exact supervisor changes")
    ack.add_argument("project")
    ack.add_argument("--events", type=int, nargs="+", required=True)
    ack.add_argument("--status", choices=("read", "acted"), default="read")
    ack.add_argument("--response", default="")
    ack.add_argument("--receipt", action="store_true")
    comment = commands.add_parser("comment", help="Reply on a graph node")
    comment.add_argument("project")
    comment.add_argument("node")
    comment.add_argument("body")
    comment.add_argument("--receipt", action="store_true")
    figure = commands.add_parser("figure", help="Publish a replaceable, source-linked figure on a card")
    figure.add_argument("project")
    figure.add_argument("node")
    figure.add_argument("slot")
    figure.add_argument("file", type=Path)
    figure.add_argument("--source-data", required=True)
    figure.add_argument("--expected-revision", required=True, type=int)
    figure.add_argument("--pin-previous", action="store_true")
    upload = commands.add_parser("upload", help="Attach a local file to the project graph")
    upload.add_argument("project")
    upload.add_argument("file", type=Path)
    upload.add_argument("--node")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    runtime = args.runtime.expanduser().resolve()
    try:
        if args.command == "init":
            print_json(initialize_project(args))
            return 0
        if args.command == "serve":
            from app.server import run_server
            run_server(runtime, ROOT / "web", port=args.port, demo=args.demo)
            return 0
        if args.command == "start":
            print_json(start_server(runtime, port=args.port, demo=args.demo))
            return 0
        if args.command == "stop":
            print_json(stop_server(runtime))
            return 0
        record = running_server(runtime) if not args.url else None
        base_url = args.url or (record and record["url"])
        if not base_url:
            raise ValueError("Start this workspace with 'python3 -B autoresearch.py start' first.")
        if args.command == "projects":
            print_json(request(base_url, "/api/projects"))
            return 0
        if args.command == "resources":
            print_json(request(base_url, "/api/resources/local"))
            return 0
        if args.command == "contract":
            print_json(request(base_url, "/api/contract"))
            return 0
        if args.command == "import":
            from app.archives import MAX_ARCHIVE
            source = args.file.expanduser().resolve()
            if source.stat().st_size > MAX_ARCHIVE:
                raise ValueError("Snapshot archives must be at most 2 GB.")
            with source.open("rb") as archive:
                print_json(request(base_url, "/api/projects/import" + ("?receipt=1" if args.receipt else ""), method="POST", raw=archive,
                                   length=source.stat().st_size, content_type="application/zip", timeout=300))
            return 0
        prefix = "/api/projects/" + urllib.parse.quote(args.project, safe="")
        if args.command == "graph":
            result = request(base_url, prefix)
        elif args.command == "node":
            result = request(base_url, prefix + "/nodes/" + urllib.parse.quote(args.reference, safe=""))
        elif args.command == "search":
            query = {key: getattr(args, key) for key in ("run_key", "status", "source", "evidence_path", "after", "limit") if getattr(args, key) is not None}
            query["q"] = args.query
            if args.include_archived:
                query["include_archived"] = "1"
            result = request(base_url, prefix + "/nodes/search?" + urllib.parse.urlencode(query))
        elif args.command == "inputs":
            result = request(base_url, prefix + "/nodes/" + urllib.parse.quote(args.reference, safe="") + "/inputs?" +
                             urllib.parse.urlencode({"after": args.after, "limit": args.limit}))
        elif args.command == "event":
            result = request(base_url, prefix + "/events/" + str(args.event_id))
        elif args.command == "export":
            destination = args.output.expanduser().resolve()
            with destination.open("xb") as output:
                try:
                    request(base_url, prefix + "/export", destination=output, timeout=300)
                except Exception:
                    destination.unlink(missing_ok=True)
                    raise
            result = {"path": str(destination), "size": destination.stat().st_size, "local_only": True}
        elif args.command == "events":
            query = {key: getattr(args, key) for key in ("after", "through", "limit", "actor", "node") if getattr(args, key) is not None}
            if args.pending:
                query["pending"] = "1"
            if args.unresolved:
                query["unresolved"] = "1"
            if args.summary:
                query["summary"] = "1"
            result = request(base_url, prefix + "/events" + ("?" + urllib.parse.urlencode(query) if query else ""))
        elif args.command == "figure":
            import mimetypes
            file_path = args.file.expanduser().resolve()
            if file_path.stat().st_size > 32 * 1024 * 1024:
                raise ValueError("Figure previews may be at most 32 MB.")
            query = {"name":file_path.name, "actor":"agent", "slot":args.slot, "source_data":args.source_data,
                     "expected_revision":args.expected_revision, "pin_previous":int(args.pin_previous)}
            path = prefix + "/figures/" + urllib.parse.quote(args.node, safe="") + "?" + urllib.parse.urlencode(query)
            result = request(base_url, path, method="POST", raw=file_path.read_bytes(),
                             content_type=mimetypes.guess_type(file_path.name)[0] or "application/octet-stream")
        elif args.command == "upload":
            import mimetypes
            file_path = args.file.expanduser().resolve()
            if file_path.stat().st_size > 32 * 1024 * 1024:
                raise ValueError("Attachments must be at most 32 MB.")
            query = {"filename": file_path.name, "actor": "agent"}
            if args.node:
                query["node_id"] = args.node
            result = request(base_url, prefix + "/attachments?" + urllib.parse.urlencode(query),
                             method="POST", raw=file_path.read_bytes(),
                             content_type=mimetypes.guess_type(file_path.name)[0])
        else:
            if args.command in {"act", "publish"}:
                data = read_json(args.data_file) if args.data_file else json.loads(args.data)
                action = "run.publish" if args.command == "publish" else args.action
            elif args.command == "ack":
                action = "event.ack"
                data = {"ids": args.events, "status": args.status, "response": args.response}
            else:
                action = "comment.add"
                data = {"node_id": args.node, "body": args.body}
            body = {"action": action, "data": data, "actor": "agent"}
            if getattr(args, "expected_revision", None) is not None:
                body["expected_revision"] = args.expected_revision
            result = request(base_url, prefix + "/actions" + ("?receipt=1" if getattr(args, "receipt", False) else ""), method="POST", data=body)
        print_json(result)
        return 0
    except (OSError, ValueError, KeyError, APIError, urllib.error.URLError, subprocess.SubprocessError) as error:
        print(str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
