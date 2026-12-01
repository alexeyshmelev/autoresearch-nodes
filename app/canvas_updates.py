"""Bounded revision indexes for incremental browser updates."""

from collections import OrderedDict
from hashlib import blake2b
import json
from threading import Lock


COLLECTIONS = ("nodes", "edges", "groups", "resources", "questions", "events")


def signature(record):
    encoded = json.dumps(record, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return blake2b(encoded, digest_size=12).digest()


class CanvasUpdates:
    def __init__(self):
        self.lock = Lock()
        self.indexes = OrderedDict()

    def update(self, project, base=None):
        # The browser uses current event fields and receipts. The full
        # historical event remains available from the ordinary event endpoint.
        for event in project["events"]:
            event["payload"].pop("previous", None)
        if sum(len(project[name]) for name in COLLECTIONS) > 25_000:
            return {"project": project}
        revision = project["revision"]
        key = (project["id"], revision)
        with self.lock:
            previous = self.indexes.get((project["id"], base))
        current = {name: {row["id"]: signature(row) for row in project[name]} for name in COLLECTIONS}
        with self.lock:
            self.indexes.setdefault(key, current)
            self.indexes.move_to_end(key)
            while len(self.indexes) > 12:
                self.indexes.popitem(last=False)
        if previous is None or base >= revision:
            return {"project": project}
        collections = {}
        for name in COLLECTIONS:
            old, new = previous[name], current[name]
            rows = [row for row in project[name] if old.get(row["id"]) != new[row["id"]]]
            entry = {}
            if rows:
                entry["upsert"] = rows
            if list(old) != list(new):
                entry["order"] = list(new)
            if entry:
                collections[name] = entry
        header = {key: value for key, value in project.items() if key not in COLLECTIONS}
        return {"base": base, "header": header, "collections": collections}
