"""Publish the current edition of a named figure without replacing unrelated evidence."""
from hashlib import sha256
import os
from pathlib import Path
from uuid import uuid4

from .store import APIError, MAX_UPLOAD, check_revision, find_entity, require_text, timestamp
from .workflow import mark_node_change


def publish_figure(store, project_id, node_id, slot, name, source_data, content, mime, expected, pin_previous=False):
    slot = require_text(slot, "slot", 100).strip()
    name = Path(require_text(name, "name", 300)).name
    source_data = require_text(source_data, "source_data", 2000).strip()
    if not slot or not name or not source_data or not content or len(content) > MAX_UPLOAD:
        raise APIError(400, "Provide a named figure, its source-data reference, and up to 32 MB of image data")
    if mime not in ("image/png", "image/jpeg", "image/webp", "image/gif"):
        raise APIError(415, "Use a PNG, JPEG, WebP or GIF preview")
    if type(expected) is not int:
        raise APIError(400, "Supply the expected card revision")
    digest = sha256(content).hexdigest()
    created_file = None
    try:
        with store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            project = store._load(db, project_id)
            node = find_entity(project, "nodes", node_id)
            if node.get("deleted"):
                raise APIError(404, "Card was not found")
            slots = node.setdefault("live_figures", {})
            previous = slots.get(slot)
            files = node.setdefault("attachments", [])
            old_id = (previous or {}).get("attachment_id")
            if previous and not any(f.get("id") == old_id for f in files):
                raise APIError(409, "The figure was removed from the card. Choose a new slot to publish another figure.")
            if previous and (previous["sha256"], previous["name"], previous["source_data"]) == (digest, name, source_data):
                return {"figure":previous, "revision":node["revision"], "reused":True}
            check_revision(node, expected)
            now = timestamp()
            identifier = sha256("\0".join((project_id, node["id"], slot, digest)).encode("utf-8")).hexdigest()
            if previous and previous["sha256"] == digest:
                identifier = old_id
            record = db.execute("SELECT * FROM attachments WHERE project_id=? AND id=?",
                                (project_id,identifier)).fetchone()
            if record is None:
                filename = uuid4().hex + ".blob"
                created_file = store.attachments_dir / filename
                with created_file.open("xb") as output:
                    output.write(content)
                    output.flush()
                    os.fsync(output.fileno())
                db.execute("INSERT INTO attachments VALUES(?,?,?,?,?,?,?)",
                           (identifier,project_id,name,mime,len(content),filename,now))
            elif not (store.attachments_dir/record["storage_name"]).is_file():
                raise APIError(409, "The recorded figure bytes are missing")
            attachment = {"id":identifier,"name":name,"url":"/files/%s/%s" % (project_id,identifier),
                          "mime":mime,"size":len(content),"created_at":now}
            # A pinned edition remains independently attached. Immutable editions also keep audit/export reads consistent.
            visible = {f.get("id") for f in files}
            pinned = set((previous or {}).get("pinned_ids", ())) & visible
            if old_id and pin_previous:
                pinned.add(old_id)
            if old_id and old_id not in pinned:
                files[:] = [f for f in files if f.get("id") != old_id]
            if not any(f.get("id") == identifier for f in files):
                files.append(attachment)
            if node.get("primary_attachment_id") == old_id or not node.get("primary_attachment_id"):
                node["primary_attachment_id"] = identifier
            figure = {"attachment_id":identifier,"pinned_ids":sorted(pinned),"sha256":digest,"name":name,"source_data":source_data,"updated_at":now}
            slots[slot] = figure
            node["revision"] += 1
            mark_node_change(project,node,{"attachments","primary_attachment_id","live_figures"},
                             "figure.update","agent",now,node["revision"]-1)
            event = store._event(db,project_id,node["id"],"figure.update","agent","Updated " + name,
                                 {"node_ids":[node["id"]],"data":{"slot":slot,"figure":figure},
                                  "previous":previous, "pin_previous":pin_previous})
            project["last_agent_update"] = now
            store._save(db,project)
            return {"figure":figure,"revision":node["revision"],"event_id":event["id"],"reused":False}
    except BaseException:
        if created_file:
            created_file.unlink(missing_ok=True)
        raise
