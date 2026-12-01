"""Supervisor comprehension signals and the editable guidance card for one project."""

from hashlib import sha256
import os
import re
from tempfile import NamedTemporaryFile

from .workflow import mark_node_change
from .store import APIError, check_revision, find_entity, require_text, supported_fields, timestamp


MAX_MEMORY_BYTES = 10_000_000


def memory_text(rules):
    lines = ["# Interaction memory", "", "Project-specific preferences for communication and workflow.", ""]
    for rule in rules:
        key = " ".join(rule["key"].replace("`", "'").split())
        instruction = rule["instruction"].replace("\n", "\n  ")
        lines.append(f"- `{key}` {instruction}")
    return "\n".join(lines) + "\n"


def interaction_record(project):
    if isinstance(project.get("interaction_memory"), dict):
        return project["interaction_memory"]
    card = next((node for node in project["nodes"] if node["id"] == project.get("explanation_memory_id")
                 and not (node.get("archived") or node.get("deleted"))), None)
    return card if card is not None else {"revision": 0, "guidance_rules": []}


def read_memory(store, project_id):
    from .directory import owning_directory
    with store.connect() as db:
        # Serialize creation and replacement so the Markdown always reflects the newest committed rules.
        db.execute("BEGIN IMMEDIATE")
        project = store._load(db, project_id)
        memory = interaction_record(project)
        content = memory_text(memory.get("guidance_rules", []))
        payload = content.encode("utf-8")
        if len(payload) > MAX_MEMORY_BYTES:
            raise APIError(409, "Consolidate interaction memory below 10 MB")
        if owning_directory(store.runtime_dir, project_id):
            path = store.runtime_dir / "interaction-memory.md"
        else:
            name = project_id if re.fullmatch(r"[A-Za-z0-9_-]{1,120}", project_id) else sha256(project_id.encode()).hexdigest()
            path = store.runtime_dir / "memory" / (name + ".md")
        if path.parent.is_symlink() or path.is_symlink():
            raise APIError(409, "Interaction memory must be stored in this workspace")
        result = {"path": str(path), "bytes": len(payload), "max_bytes": MAX_MEMORY_BYTES,
                  "revision": memory["revision"], "content": content}
        path.parent.mkdir(exist_ok=True)
        if path.exists():
            if not path.is_file() or path.stat().st_size > MAX_MEMORY_BYTES:
                raise APIError(409, "The interaction memory path or file needs review")
            previous = path.read_bytes()
            if not previous.startswith(b"# Interaction memory\n"):
                raise APIError(409, "An existing file occupies the interaction memory path")
            if previous == payload:
                return result
        temporary = None
        try:
            with NamedTemporaryFile(dir=path.parent, prefix=".memory-", delete=False) as output:
                temporary = output.name
                output.write(payload)
                output.flush()
                os.fsync(output.fileno())
            os.replace(temporary, path)
        finally:
            if temporary and os.path.exists(temporary):
                os.unlink(temporary)
        return result


def connect_project_record(store, project, node_id, relation, label):
    """Trace a generated project-wide record to the project's objective card."""
    root = next((item for item in project["nodes"] if item.get("role") == "Project"
                 and not (item.get("archived") or item.get("deleted"))), None)
    if root:
        store._edge_create(project, {"source": node_id, "target": root["id"],
                                     "relation": relation, "label": label}, "agent", None)


def memory_card(store, project):
    memory_id = project.get("explanation_memory_id")
    if memory_id:
        node = next((n for n in project["nodes"] if n["id"] == memory_id), None)
        if node and not (node.get("archived") or node.get("deleted")):
            return node
    memory_id, _, _ = store._node_create(project, {
        "title": "How to explain this project", "role": "Project memory",
        "status": "ready", "presentation": "summary",
        "body": "Project-specific guidance for the next explanation.",
    }, "agent", None)
    project["explanation_memory_id"] = memory_id
    card = find_entity(project, "nodes", memory_id)
    card["guidance_rules"] = []
    connect_project_record(store, project, memory_id, "guidance", "guides how to explain this project")
    return card


def write_comprehension(store, project_id, data):
    supported_fields(data, {"node_id", "answer", "expected_revision"}, "comprehension check")
    answer = data.get("answer")
    if answer not in ("Yes", "No", "Unsure"):
        raise APIError(400, "Choose Yes, No or Unsure")
    with store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        project = store._load(db, project_id)
        node = find_entity(project, "nodes", require_text(data.get("node_id"), "node_id", 200))
        from .briefing import accepts_questions
        if not accepts_questions(node):
            raise APIError(409, "This card is outside the active research")
        if node["id"] == project.get("explanation_memory_id"):
            raise APIError(400, "Choose a research step for this check")
        previous = node.get("comprehension") or {}
        if previous.get("answer") == answer and previous.get("for_revision") == node["revision"]:
            return {"saved":True, "event_id":previous["event_id"], "memory_id":project.get("explanation_memory_id")}
        check_revision(node, data.get("expected_revision"))
        card = memory_card(store, project)
        now = timestamp()
        event = store._event(db, project_id, node["id"], "node.comprehension", "user",
                             "Checked understanding of " + node["title"],
                             {"data":{"answer":answer,"question_id":None},"node_ids":[node["id"],card["id"]]})
        node["revision"] += 1
        node["comprehension"] = {"answer":answer,"at":now,"event_id":event["id"],"for_revision":node["revision"]}
        mark_node_change(project, node, {"comprehension"}, "node.comprehension", "user", now,
                         node["revision"] - 1, touch_activity=False)
        refresh_explanation_summary(project, card, now)
        store._save(db, project)
        return {"saved":True,"answer":answer,"node_id":node["id"],"event_id":event["id"],
                "memory_id":card["id"],"node_revision":node["revision"],"project_revision":project["revision"]}


def refresh_explanation_summary(project, card=None, now=None):
    """Derive the current teaching task from living cards; keep prior checks in the audit."""
    if card is None:
        memory_id = project.get("explanation_memory_id")
        if not memory_id:
            return
        card = next((n for n in project["nodes"] if n["id"] == memory_id), None)
    if not card or card.get("archived") or card.get("deleted"):
        return
    outstanding = sum(1 for item in project["nodes"]
                      if not item.get("archived") and not item.get("deleted")
                      and item.get("status") not in ("stale", "superseded", "archived")
                      and (item.get("comprehension") or {}).get("answer") in ("No", "Unsure"))
    if outstanding:
        wants_example = sum(1 for item in project["nodes"]
                            if not item.get("archived") and not item.get("deleted")
                            and item.get("status") not in ("stale", "superseded", "archived")
                            and (item.get("comprehension") or {}).get("worked_example") == "Yes"
                            and (item.get("comprehension") or {}).get("answer") != "Yes")
        plural = "" if outstanding == 1 else "s"
        summary = (f"Revisit {outstanding} active explanation{plural}. Start with the input, "
                   "show one worked step, and ask what is still unclear.")
        if wants_example:
            summary += f" A worked example was requested on {wants_example}."
    else:
        summary = "Recent checks identify no active request for clarification."
    if card.get("change_summary") != summary:
        card["change_summary"] = summary
        card["revision"] += 1
        card["updated_at"] = now or timestamp()
        mark_node_change(project, card, {"change_summary"}, "memory.refresh", "user", card["updated_at"],
                         card["revision"] - 1, touch_activity=False)


def write_rule(store, project_id, data):
    supported_fields(data, {"key","instruction","source_event_id","chat_reference","expected_revision","actor"}, "project guidance")
    key = require_text(data.get("key"), "rule key", 80).strip()
    instruction = require_text(data.get("instruction"), "instruction", 360).strip()
    actor = data.get("actor","agent")
    if not key or actor not in ("user","agent"):
        raise APIError(400, "Provide a rule key and valid actor")
    source = data.get("source_event_id")
    chat = require_text(data.get("chat_reference",""), "chat reference", 180).strip()
    if actor != "user" and not chat and not source:
        raise APIError(400, "Reference the feedback event or chat that supports this instruction")
    with store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        project = store._load(db, project_id)
        if source is not None and (type(source) is not int or not db.execute(
                "SELECT 1 FROM events WHERE project_id=? AND id=? AND actor='user'", (project_id, source)).fetchone()):
            raise APIError(400, "Reference a supervisor event from this project")
        memory = interaction_record(project)
        memory_id = memory.get("id")
        rules = [dict(rule) for rule in memory.get("guidance_rules",[])]
        old = next((rule for rule in rules if rule["key"] == key), None)
        if old and data.get("expected_revision") is None:
            raise APIError(409, "Supply the interaction memory revision to change an existing rule", {"revision":memory["revision"]})
        check_revision(memory,data.get("expected_revision"))
        if not old and not instruction:
            raise APIError(404, "Rule was not found")
        rules = [r for r in rules if r["key"] != key]
        if instruction:
            rules.append({"key":key,"instruction":instruction,"event_id":source,"chat_reference":chat})
        if len(memory_text(rules).encode("utf-8")) > MAX_MEMORY_BYTES:
            raise APIError(409, "Consolidate interaction memory below 10 MB")
        memory["guidance_rules"] = rules
        memory["revision"] += 1
        if memory_id:
            memory["body"] = "\n".join("- " + r["instruction"] for r in rules[-12:]) or "No current project-specific guidance."
            memory["updated_at"] = timestamp()
            mark_node_change(project, memory, {"body", "guidance_rules"}, "memory.update", actor, memory["updated_at"],
                             memory["revision"] - 1, touch_activity=False)
        else:
            project["interaction_memory"] = memory
        event = store._event(db,project_id,memory_id or project_id,"memory.update",actor,"Updated project interaction preferences",
                             {"node_ids":[memory_id] if memory_id else [],"data":{"key":key,"instruction":instruction,"event_id":source,
                                                                 "chat_reference":chat},"previous":old})
        if actor == "user" and not chat and source is None and instruction:
            rules[-1]["event_id"] = event["id"]
        store._save(db,project)
        receipt = {"memory_id":memory_id,"revision":memory["revision"],"event_id":event["id"]}
    try:
        materialized = read_memory(store, project_id)
        receipt.update(path=materialized["path"], bytes=materialized["bytes"])
    except (OSError, APIError) as error:
        receipt["memory_warning"] = str(error.message) if isinstance(error, APIError) else "The workspace could not write the Markdown file"
    return receipt


def sync_file_trees(store, project):
    """Publish a single canvas card for the project directory or its recorded paths."""
    from .briefing import active, locations
    from .directory import owning_directory

    if any(active(node) and (node.get("project_tree") or "file_tree_host" in node) for node in project["nodes"]):
        return []
    owns_directory = owning_directory(store.runtime_dir, project["id"]) is not None
    if not owns_directory and not any(active(node) and any(locations(node)) for node in project["nodes"]):
        return []
    node_id, _, _ = store._node_create(project, {
        "role": "Project tree", "title": "Project tree", "status": "ready", "presentation": "summary",
        "body": "Top-level folders and files.",
    }, "agent", None)
    find_entity(project, "nodes", node_id)["project_tree"] = True
    connect_project_record(store, project, node_id, "evidence", "shows where the project keeps its files")
    return [node_id]


def storage_name(host, resource):
    if not resource.get("simulated") and (host in ("local","local-mac","localhost") or
                                          resource.get("address") in ("localhost","127.0.0.1","::1")):
        return "This computer"
    return resource.get("name") or host or "Host unspecified"


def sync_storage(store, project_id, data):
    supported_fields(data, {"actor"}, "storage maps")
    if data.get("actor") != "agent":
        raise APIError(403, "An agent publishes the storage inventory")
    with store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        project = store._load(db,project_id)
        ids = sync_file_trees(store,project)
        if ids:
            store._event(db,project_id,project_id,"storage.sync","agent","Published recorded storage folders",{"node_ids":ids})
            store._save(db,project)
        return {"created":ids, "revision":project["revision"]}
