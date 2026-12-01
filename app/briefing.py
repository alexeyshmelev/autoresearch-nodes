"""Bounded, read-only projections of a project's research graph."""

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from itertools import islice
from threading import Lock

from .store import APIError
from .guidance import storage_name
from .interaction import MAX_OPEN_QUESTIONS


PAGE = 12
RUNNING = {"running", "responding", "recovering", "repairing", "active", "in_progress"}
PROBLEMS = {"blocked", "failed", "error", "needs_attention"}
FINISHED = {"complete", "completed", "verified", "succeeded", "done"}
INACTIVE = {"stale", "superseded", "archived"}


def active(item):
    return not (item.get("archived") or item.get("deleted"))


def accepts_questions(item):
    return active(item) and not item.get("stale") and not item.get("superseded_by") and item.get("status") not in INACTIVE


def clip(value, maximum):
    if value is None:
        return ""
    text = str(value)
    return text if len(text) <= maximum else text[:maximum - 1] + "…"


def date_order(value):
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
    except (OSError, ValueError, OverflowError):
        return 0


def research_time(node):
    values = (node.get("last_activity_at"), node.get("research_updated_at"), node.get("updated_at"), node.get("observed_at"),
              (node.get("agent_activity") or {}).get("observed_at"), node.get("created_at"))
    dates = [value for value in values if value]
    return max(dates, key=date_order, default=None)


def page(items, offset):
    return {"items": items[offset:offset + PAGE], "total": len(items), "offset": offset,
            "next": offset + PAGE if offset + PAGE < len(items) else None}


def project_catalog(connection):
    """Keep browser project selection independent of project and history size."""
    connection.execute("""CREATE TABLE IF NOT EXISTS briefing_catalog (
        id TEXT PRIMARY KEY REFERENCES projects(id) ON DELETE CASCADE,
        name TEXT, kind TEXT, description TEXT, demo INTEGER, updated_at TEXT,
        revision INTEGER, node_count INTEGER, featured INTEGER, generation INTEGER NOT NULL DEFAULT 1)""")
    columns = "id,name,kind,description,demo,updated_at,revision,node_count,featured"
    def values(prefix):
        doc = prefix + "document"
        keys = ["name", "kind", "description", "demo", "updated_at", "revision"]
        return ",".join([prefix + "id"] + ["json_extract(%s,'$.%s')" % (doc, key) for key in keys] + [
            "json_array_length(%s,'$.nodes')" % doc,
            "coalesce(json_extract(%s,'$.evidence_demo'),0) OR coalesce(json_extract(%s,'$.demo_revision')=3,0)" % (doc, doc)])
    for op in ("INSERT", "UPDATE OF document"):
        name = "briefing_after_" + op.split()[0].lower()
        connection.execute("""CREATE TRIGGER IF NOT EXISTS %s AFTER %s ON projects BEGIN
            INSERT INTO briefing_catalog (%s) VALUES (%s) ON CONFLICT(id) DO UPDATE SET %s,
            generation=briefing_catalog.generation+1; END""" % (name, op, columns, values("NEW."),
              ",".join(k + "=excluded." + k for k in columns.split(",")[1:])))
    connection.execute("INSERT OR IGNORE INTO briefing_catalog (%s) SELECT %s FROM projects WHERE id NOT IN (SELECT id FROM briefing_catalog)" % (columns, values("")))


def list_catalog(connection):
    rows = connection.execute("""SELECT id,name,kind,description,demo,updated_at,revision,node_count
        FROM briefing_catalog ORDER BY featured DESC,rowid""")
    return [dict(dict(row), demo=bool(row["demo"])) for row in rows]


def card_summary(node):
    image = next((a for a in node.get("attachments", []) if a.get("id") == node.get("primary_attachment_id")), None)
    if not image:
        image = next((a for a in node.get("attachments", []) if a.get("preview_url") or str(a.get("mime","")).startswith("image/")), {})
    preview = image.get("preview_url") or (image.get("url") if str(image.get("mime","")).startswith("image/") else "")
    result = {k: node.get(k) for k in ("id", "number", "revision", "status", "group_id", "created_at", "updated_at", "observed_at", "last_visited_at", "paused")}
    result.update(title=clip(node.get("title"), 240), role=clip(node.get("role") or node.get("type"), 80),
                  summary=clip(node.get("change_summary") or node.get("body"), 330),
                  image=clip(preview or node.get("preview_url") or node.get("image_url"), 2000),
                  image_alt=clip(image.get("name") or node.get("title"), 240), activity_at=research_time(node),
                  metrics=[{k:clip(m.get(k), 90) for k in ("label","value","unit")} for m in node.get("metrics", [])[:3]])
    return result


def locations(node):
    paths = node.get("paths") or []
    if isinstance(paths, dict):
        yield from paths.values()
    else:
        for path in paths:
            yield path if isinstance(path, str) else path.get("value") or path.get("path")
    for field in node.get("fields", []):
        if field.get("kind") == "storage" and isinstance(field.get("value"), str):
            yield field["value"]


def resource_view(resource):
    scalar = ("id","name","kind","address","location","connection","observed_at","simulated","cpu_percent",
              "cpu_logical","memory_used_gb","memory_total_gb","allocation","observation_scope")
    bounded = {key:clip(value,300) if isinstance(value,str) else value for key in scalar
               for value in [resource.get(key)] if value is not None and not isinstance(value,(list,dict))}
    for key, fields in (("disk", ("path","scope","total_bytes","used_bytes","free_bytes","observed_at")),
                        ("repository", ("path","scope","allocated_bytes","logical_bytes","status","observed_at")),
                        ("gpu", ("name","free","total","utilization_percent","memory_used_gb","memory_total_gb"))):
        record = resource.get(key) or {}
        if isinstance(record,dict):
            bounded[key] = {k:clip(v,500) if isinstance(v,str) else v for k,v in record.items()
                            if k in fields and not isinstance(v,(list,dict))}
    return bounded


def compact_node(node):
    """Keep focused-canvas data bounded even when a single card holds a large run ledger."""
    keep = ("id", "number", "title", "status", "revision", "role", "type", "size", "paused",
            "host_id", "observed_at", "created_at", "updated_at", "last_visited_at", "last_activity_at",
            "agent_activity", "progress", "primary_attachment_id", "project_tree", "file_tree_host", "presentation", "image_url",
            "preview_url", "comprehension", "rating")
    out = {k: node[k] for k in keep if k in node}
    for key in ("title","role","status"):
        if key in out:
            out[key] = clip(out[key], 300)
    out["body"] = clip(node.get("body"), 2400)
    out["change_summary"] = clip(node.get("change_summary"), 600)
    out["width"], out["height"] = 340, 300
    for key, limit in (("metrics", 8), ("fields", 10), ("links", 6), ("attachments", 6), ("comments", 3)):
        entries = node.get(key, [])
        chosen = entries[-limit:] if key == "comments" else entries[:limit]
        out[key] = [{k: clip(v, 1800) if isinstance(v, str) else v for k, v in item.items()
                     if not isinstance(v, (list,dict))} for item in chosen]
    out["paths"] = [clip(p, 1500) for p in islice(locations(node), 5) if p]
    table = node.get("table") or {}
    if table.get("columns") and table.get("rows"):
        cols = [{k:clip(v, 180) for k,v in c.items() if k in ("key","kind","label")} for c in table["columns"][:8]]
        out["table"] = {"columns": cols, "rows": [{c["key"]:clip(row.get(c["key"]), 260) for c in cols} for row in table["rows"][:8]]}
    out["_preview_counts"] = {key:len(node.get(key) or []) for key in
                              ("metrics","fields","links","attachments","comments","paths")}
    out["_preview_counts"]["rows"] = len(table.get("rows") or [])
    out["_preview_counts"]["body"] = len(node.get("body") or "")
    return out


class Briefing:
    def __init__(self, project):
        self.project = project
        self.nodes = {n["id"]: n for n in project["nodes"] if active(n)}
        self.groups = {g["id"]: g for g in project["groups"] if active(g)}
        self.resources = {r["id"]: r for r in project.get("resources",[]) if active(r)}
        self.used_hosts = {n.get("host_id") for n in self.nodes.values() if n.get("host_id")}
        self.members = defaultdict(list)
        self.inputs, self.outputs = defaultdict(list), defaultdict(list)
        self.sections = defaultdict(list)
        self.questions = defaultdict(list)
        self.question_history = defaultdict(list)
        self.storage = defaultdict(set)
        for q in project.get("questions", []):
            self.question_history[q.get("node_id")].append(q)
            if q.get("trigger") == "comprehension":
                continue
            parent = self.nodes.get(q.get("node_id"))
            if q.get("node_id") and (not parent or not accepts_questions(parent) or parent.get("status") == "closed"):
                continue
            if accepts_questions(q) and not q.get("answer") and q.get("status") not in ("answered", "closed"):
                self.questions[q.get("node_id")].append(q)
        for edge in project["edges"]:
            if active(edge) and edge.get("source") in self.nodes and edge.get("target") in self.nodes:
                self.inputs[edge["target"]].append(edge)
                self.outputs[edge["source"]].append(edge)
        self.ordered = sorted(self.nodes.values(), key=lambda n:(date_order(research_time(n)), n.get("number") or 0), reverse=True)
        self.last_active = self.nodes.get((project.get("latest_research_activity") or {}).get("node_id"))
        if not self.last_active:
            self.last_active = next((node for node in self.ordered if research_time(node)
                                     and "file_tree_host" not in node
                                     and node["id"] != project.get("explanation_memory_id")), None)
        for n in self.ordered:
            self.members[n.get("group_id")].append(n)
            status = str(n.get("status","")).lower()
            role = str(n.get("role") or n.get("type","")).lower()
            if status in RUNNING or (n.get("agent_activity") or {}).get("state") == "responding":
                self.sections["work"].append(n)
            if status in PROBLEMS or (role in ("blocker","open problem","core problem") and status not in FINISHED | INACTIVE):
                self.sections["problems"].append(n)
            if n.get("metrics") or n.get("primary_attachment_id") or status in FINISHED:
                self.sections["results"].append(n)
            if role in ("project","objective","overview","briefing","project overview") or n.get("type") == "overview":
                self.sections["objective"].append(n)
            if n.get("comprehension",{}).get("answer") in ("No","Unsure") and status not in INACTIVE:
                self.sections["clarify"].append(n)
            for path in locations(n):
                if isinstance(path,str) and path.strip():
                    self.storage[n.get("host_id") or ""].add(path)
        self.sections["all"] = self.ordered
        self.open_questions = [q for values in self.questions.values() for q in values]

    def question(self, q):
        choices = q.get("options") or []
        return {"id":q["id"], "status":q.get("status","open"), "answer":clip(q.get("answer"),1000), "node_id":q.get("node_id"), "prompt":clip(q.get("prompt"), 800),
                "revision":q.get("revision"), "topic":clip(q.get("topic"),100),
                "created_event_id":q.get("created_event_id"), "answer_receipt":q.get("answer_receipt"),
                "options":[clip(o.get("label") if isinstance(o,dict) else o,200) for o in choices[:8]]}

    def read(self, params):
        offset = params.get("offset", "0")
        if not str(offset).isascii() or not str(offset).isdigit() or len(str(offset)) > 9:
            raise APIError(400, "offset must be a nonnegative integer")
        offset = int(offset)
        section = params.get("section","overview")
        focus = params.get("focus")
        if section == "overview":
            return self.overview()
        if section == "changes":
            return self.recent_changes(params, offset)
        if section == "figures":
            figures = []
            for n in self.ordered:
                if n.get("image_url") or n.get("preview_url") or n.get("attachments"):
                    card = card_summary(n)
                    if card["image"]:
                        figures.append(card)
                        if len(figures) == 3:
                            break
            return {"items":figures}
        if section == "walkthrough":
            return self.walkthrough()
        if section == "folder_routes":
            return self.folder_routes(focus, offset, params.get("direction"))
        if section == "folders":
            result = page(list(self.groups.values()),offset)
            tiles = []
            for group in result["items"]:
                members = self.members.get(group["id"], [])
                tiles.append({"id":group["id"], "title":clip(group.get("title"),200),
                              "count":len(members), "sample":clip(members[0].get("title"),115) if members else ""})
            result["items"] = tiles
            return result
        if section == "files":
            return self.file_page(params, offset)
        if section == "resources":
            records = [r for k, r in self.resources.items() if k in self.used_hosts and storage_name(k,r) != "This computer"]
            result = page(records,offset)
            result["items"] = [resource_view(r) for r in result["items"]]
            return result
        if section == "questions":
            if params.get("include_answered") == "1":
                questions = self.question_history.get(focus, []) if focus else self.project.get("questions", [])
            else:
                questions = self.questions.get(focus, []) if focus else self.open_questions
            result = page(questions,offset)
            result["items"] = [self.question(q) for q in result["items"]]
            return result
        if section in ("card","inputs","outputs","rows","fields","attachments"):
            return self.card_page(section, focus, offset)
        if section == "folder":
            if focus not in self.groups:
                raise APIError(404, "Folder was not found")
            nodes = self.members[focus]
        elif section in ("all","work","problems","results","clarify"):
            nodes = self.sections[section]
        else:
            raise APIError(400, "Unknown briefing section")
        q = params.get("q","").strip().casefold()
        if q:
            nodes = [n for n in nodes if q in str(n.get("title","")).casefold() or q == n["id"].casefold() or q == "#"+str(n.get("number"))]
        result = page(nodes,offset)
        result["items"] = [card_summary(n) for n in result["items"]]
        return result

    def overview(self):
        p = self.project
        objective = min(self.sections["objective"],key=lambda n:n.get("number") or 0,default=None)
        return {"id":p["id"], "name":p["name"], "kind":p["kind"], "description":clip(p.get("description"), 500),
                "revision":p["revision"], "updated_at":p.get("updated_at"), "total":len(self.nodes),
                "counts":{k:len(self.sections[k]) for k in ("work","results","problems","clarify")},
                "objective":dict(card_summary(objective),purpose=clip(objective.get("body"),550)) if objective else None,
                "memory":p.get("explanation_memory_id") if p.get("explanation_memory_id") in self.nodes else None,
                "last_active":card_summary(self.last_active) if self.last_active else None,
                "questions":len(self.open_questions), "folders":len(self.groups), "machines":len(self.storage)}

    def recent_changes(self, params, offset):
        if params.get("since"):
            from .store import validate_timestamp
            validate_timestamp(params["since"], "since")
            since = date_order(params["since"])
        else:
            since = (datetime.now(timezone.utc) - timedelta(days=1)).timestamp()
        changed = [n for n in self.ordered if date_order(research_time(n)) >= since
                   and "file_tree_host" not in n and n["id"] != self.project.get("explanation_memory_id")]
        counts = Counter(n.get("status","unknown") for n in changed)
        result = page(changed,offset)
        result["items"] = [card_summary(n) for n in result["items"]]
        result["states"] = dict(counts.most_common(5))
        return result

    def walkthrough(self):
        # Authors can curate a sequence. Historical projects get an evidence-based starting path.
        chosen = []
        for n in self.ordered:
            for tag in n.get("tags", []):
                prefix, sep, rank = tag.partition(":")
                if prefix == "walkthrough" and sep and rank.isascii() and rank.isdigit() and len(rank) <= 5:
                    chosen.append((int(rank), n["number"], n))
                    break
        if chosen:
            cards = [card_summary(n) for _, _, n in sorted(chosen, key=lambda item:item[:2])[:8]]
        else:
            route = []
            objective = min(self.sections["objective"], key=lambda n:n.get("number") or 0, default=None)
            def measured_sources(n):
                return [e for e in self.inputs.get(n["id"], ()) if e.get("relation") in ("input","ancestry") and not e.get("proposed")]
            result = next((n for n in self.sections["results"] if n.get("status") in FINISHED and measured_sources(n)), None)
            if result is None:
                result = next((n for n in self.sections["results"] if measured_sources(n)), None)
            if objective:
                route.append(("Project objective", objective))
            if result:
                sources = measured_sources(result)
                edge = next((e for e in sources if self.nodes[e["source"]].get("title") != result.get("title")), sources[0])
                route.append((edge.get("label") or "Input to the result", self.nodes[edge["source"]]))
                route.append(("Result from that input", result))
            if self.sections["work"]:
                route.append(("Current work", self.sections["work"][0]))
            if self.sections["problems"]:
                route.append(("Open problem", self.sections["problems"][0]))
            seen = set()
            cards = []
            for label, n in route:
                if n["id"] not in seen:
                    summary = (n.get("change_summary") if n is result or n is objective else n.get("body"))
                    cards.append(dict(card_summary(n), step=clip(label, 120), summary=clip(summary or n.get("body") or n.get("change_summary"), 245)))
                    seen.add(n["id"])
        return {"items":cards}

    def folder_routes(self, focus, offset, only_direction=None):
        if focus not in self.groups:
            raise APIError(404, "Folder was not found")
        counts = Counter()
        labels = defaultdict(list)
        for node in self.members[focus]:
            for direction, edges, endpoint in (("Input", self.inputs[node["id"]], "source"),
                                               ("Output", self.outputs[node["id"]], "target")):
                if only_direction and direction != only_direction:
                    continue
                for edge in edges:
                    neighbor = self.nodes[edge[endpoint]]
                    group = neighbor.get("group_id")
                    if group == focus:
                        continue
                    group = group if group in self.groups else None
                    key = (direction, group, group or neighbor["id"])
                    counts[key] += 1
                    label = clip(edge.get("label"), 120)
                    if label and len(labels[key]) < 2 and label not in labels[key]:
                        labels[key].append(label)
        result = page(counts.most_common(), offset)
        result["items"] = [
            {"direction": kind, "folder": bool(group), "id": key, "count": count,
             "title": clip((self.groups.get(group) or self.nodes.get(key) or {}).get("title"), 200),
             "labels": labels[(kind, group, key)]}
            for (kind, group, key), count in result["items"]
        ]
        return result

    def file_page(self, params, offset):
        host = params.get("host")
        hosts = [{"id":key,"name":clip(storage_name(key,self.resources.get(key,{})),120),
                  "count":len(paths)} for key, paths in self.storage.items()]
        if host is None:
            return dict(page(hosts,offset),level="hosts")
        if host not in self.storage:
            raise APIError(404, "Storage host was not found")
        prefix = params.get("prefix","")
        entries = Counter()
        for path in self.storage[host]:
            normalized = path.replace("\\", "/")
            if not normalized.startswith(prefix) or normalized == prefix:
                continue
            tail = normalized[len(prefix):]
            first, sep, _ = tail.partition("/")
            entries[(prefix+first+sep, first or "/",bool(sep))] += 1
        result = page(sorted(entries, key=lambda x:(not x[2],x[1].casefold())),offset)
        result["items"] = [{"path":path,"name":name,"directory":directory,"count":entries[(path,name,directory)]} for path,name,directory in result["items"]]
        return dict(result,level="paths")

    def card_page(self, section, focus, offset):
        n = self.nodes.get(focus)
        if not n:
            raise APIError(404, "Card was not found")
        if section == "card":
            details = compact_node(n)
            memory = self.project.get("explanation_memory_id") == focus
            return dict(card_summary(n), detail=details, inputs=len(self.inputs[focus]), outputs=len(self.outputs[focus]),
                        rows=len((n.get("table") or {}).get("rows",[])), fields=len(n.get("fields",[])),
                        attachments=len(n.get("attachments",[])), questions=len(self.questions.get(focus,[])),
                        question_history=len(self.question_history.get(focus,[])),
                        memory=memory, rules=n.get("guidance_rules",[])[:12] if memory else [])
        if section in ("inputs","outputs"):
            incoming = section == "inputs"
            result = page((self.inputs if incoming else self.outputs)[focus],offset)
            result["items"] = [dict(card_summary(self.nodes[e["source" if incoming else "target"]]),
                                    relation=e.get("relation"), label=clip(e.get("label"),160), proposed=bool(e.get("proposed"))) for e in result["items"]]
        elif section == "rows":
            table = n.get("table") or {}
            cols = table.get("columns",[])[:12]
            result = page(table.get("rows",[]),offset)
            result["columns"] = [{"key":c["key"],"label":clip(c.get("label") or c["key"],120)} for c in cols]
            result["items"] = [{c["key"]:clip(row.get(c["key"]),350) for c in cols} for row in result["items"]]
        elif section == "fields":
            result = page(n.get("fields",[]),offset)
            result["items"] = [{"label":clip(f.get("label"),160),"value":clip(f.get("value"),550)} for f in result["items"]]
        else:
            result = page(n.get("attachments",[]),offset)
            result["items"] = [{k:clip(a.get(k),3000) for k in ("id","name","url","preview_url","mime")} for a in result["items"]]
        return result

    def canvas(self, focus=None):
        if focus is None:
            start = self.last_active or next(iter(self.sections["objective"]), None) or next(iter(self.ordered), None)
            focus = start["id"] if start else None
        if focus is not None and focus not in self.nodes:
            raise APIError(404, "Card was not found")
        selected, edges = ({focus: (0, 0)} if focus else {}), []
        for column, members, other in ((-1,self.inputs[focus],"source"),(1,self.outputs[focus],"target")):
            row = 0
            for edge in members:
                target = edge[other]
                if target not in selected:
                    if row == 4:
                        continue
                    selected[target] = (column,row)
                    row += 1
                if len(edges) < 20:
                    edges.append(edge)
        p = self.project
        result = {k:p[k] for k in ("id","revision","name","kind","description","settings","updated_at","adoption","last_agent_update","latest_research_activity","explanation_memory_id") if k in p}
        if self.last_active and (result.get("latest_research_activity") or {}).get("node_id") not in self.nodes:
            result["latest_research_activity"] = {"node_id":self.last_active["id"], "at":research_time(self.last_active)}
        result.update(nodes=[],groups=[],edges=edges,events=[],questions=[],resources=[],demo=False,
                      viewport={"saved":False},_scope={"focus":focus,"total":len(self.nodes),"visible":len(selected)})
        for key, (col,row) in selected.items():
            node = compact_node(self.nodes[key])
            node.update(x=col*455,y=row*360 if col else 180)
            result["nodes"].append(node)
        for q in islice(self.open_questions, MAX_OPEN_QUESTIONS):
            question = self.question(q)
            if q.get("node_id"):
                question["node_title"] = clip(self.nodes[q["node_id"]].get("title"), 200)
            result["questions"].append(question)
        host_ids = {n.get("host_id") for n in result["nodes"]}
        result["resources"] = [resource_view(self.resources[k]) for k in host_ids if k in self.resources]
        return result


class BriefingCache:
    """A single immutable snapshot per HTTP store. Never persist view geometry."""
    def __init__(self):
        self.lock = Lock()
        self.key = self.index = None

    def get(self, store, project_id):
        with self.lock, store.connect() as db:
            db.execute("BEGIN")
            row = db.execute("SELECT generation FROM briefing_catalog WHERE id=?", (project_id,)).fetchone()
            if not row:
                raise APIError(404, "Project was not found")
            key = project_id, row[0]
            if self.key != key:
                from .visits import recorded_dates
                document = store._load(db, project_id)
                recorded_dates(db,document)
                self.index = Briefing(document)
                self.key = key
            return self.index
