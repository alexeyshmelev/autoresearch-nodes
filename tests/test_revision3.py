"""Persistence, portable evidence and local telemetry regressions for revision three."""

from concurrent.futures import ThreadPoolExecutor
from functools import partial
import http.client
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
import zipfile

from app.archives import export_project, import_project
from app.fields import FIELD_CATALOG
from app.resources import LocalResourceMonitor
from app.server import DashboardHandler, LocalHTTPServer
from app.skills import SkillLibrary
from app.store import APIError, Store


TEST_ROOT = Path(__file__).resolve().parents[1] / "local" / "tests"


def altered_snapshot(content, change, extra=None):
    output = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(content)) as source, zipfile.ZipFile(output, "w") as target:
        manifest = json.loads(source.read("manifest.json"))
        change(manifest)
        for entry in source.infolist():
            if entry.filename != "manifest.json":
                target.writestr(entry.filename, source.read(entry.filename))
        target.writestr("manifest.json", json.dumps(manifest))
        if extra:
            target.writestr(extra[0], extra[1])
    return output.getvalue()


class Revision3Tests(unittest.TestCase):
    def setUp(self):
        TEST_ROOT.mkdir(parents=True, exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(prefix="revision3-", dir=str(TEST_ROOT))
        self.root = Path(self.temporary.name)
        self.store = Store(self.root / "runtime")
        self.project = self.store.create_project("Measured project")
        self.project_id = self.project["id"]
        self.node_id = self.project["nodes"][0]["id"]

    def tearDown(self):
        self.temporary.cleanup()

    def act(self, action, data, actor="agent", expected=None):
        return self.store.apply_action(self.project_id, action, data, actor, expected)

    def test_numbers_migrate_archived_cards_and_never_reuse(self):
        self.act("node.create", {"id": "archived", "title": "Old work"})
        self.act("node.archive", {"id": "archived"})
        with self.store.connect() as connection:
            project = self.store._load(connection, self.project_id)
            project.pop("next_node_number")
            for node in project["nodes"]:
                node.pop("number")
            connection.execute("UPDATE projects SET document = ? WHERE id = ?", (json.dumps(project), self.project_id))
        self.store = Store(self.root / "runtime")
        migrated = self.store.get_project(self.project_id)
        self.assertEqual([node["number"] for node in migrated["nodes"]], [1, 2])
        self.assertEqual(self.store.get_node(self.project_id, "#2")["id"], "archived")
        result = self.act("node.create", {"id": "next", "title": "Next"})
        self.assertEqual(result["project"]["nodes"][-1]["number"], 3)
        reopened = Store(self.root / "runtime")
        self.assertEqual(reopened.get_project(self.project_id), self.store.get_project(self.project_id))
        for action, data in (("node.create", {"title": "Forged", "number": 10}),
                             ("node.update", {"id": "#1", "number": 10})):
            with self.assertRaises(APIError):
                self.act(action, data)

    def test_concurrent_numbers_and_numbered_reference_actions(self):
        def create(index):
            self.act("node.create", {"id": "card-%d" % index, "title": "Card"})
        with ThreadPoolExecutor(max_workers=5) as workers:
            list(workers.map(create, range(12)))
        nodes = self.store.get_project(self.project_id)["nodes"]
        self.assertEqual(sorted(node["number"] for node in nodes), list(range(1, 14)))
        self.act("comment.add", {"node_id": "#2", "body": "Numbered reference"})
        self.assertEqual(self.store.get_node(self.project_id, "#2")["comments"][-1]["body"], "Numbered reference")
        result = self.act("edge.create", {"source": "#1", "target": "#2"})
        edge = result["project"]["edges"][-1]
        self.assertEqual(edge["source"], self.node_id)
        self.assertEqual(edge["target"], self.store.get_node(self.project_id, "#2")["id"])

    def test_planning_pause_preserves_execution_and_existing_evidence(self):
        self.act("node.create", {"id": "target", "title": "Target", "baseline_id": "#1"})
        self.act("edge.create", {"source": "#1", "target": "target", "relation": "evidence"})
        self.act("node.update", {"id": "#1", "status": "running"})
        paused = self.act("node.set_paused", {"id": "#1", "paused": True}, "user")
        self.assertEqual(paused["project"]["nodes"][0]["status"], "running")
        self.assertEqual(len(paused["project"]["edges"]), 1)
        for relation in ("input", "ancestry", "guidance", "evidence"):
            with self.assertRaises(APIError) as failure:
                self.act("edge.create", {"source": "#1", "target": "target", "relation": relation})
            self.assertEqual(failure.exception.status, 409)
        with self.assertRaises(APIError):
            self.act("node.create", {"title": "Future", "parent_id": "#1"})
        self.act("node.update", {"id": "target", "baseline_id": "#1", "body": "Existing evidence retained"})
        self.act("node.set_paused", {"id": "#1", "paused": False}, "user")
        self.act("edge.create", {"source": "#1", "target": "target"})
        with self.assertRaises(APIError):
            self.act("node.update", {"id": "target", "paused": True})

    def test_structured_table_and_settings_validation_is_atomic(self):
        table = {"columns": [{"key": "method", "label": "Method"}, {"key": "score", "label": "Score", "kind": "number"}],
                 "rows": [{"method": "Baseline", "score": 0.6}, {"method": "Candidate", "score": 0.7}]}
        self.act("node.update", {"id": "#1", "presentation": "table", "table": table,
                                 "fields": [{"label": "Method", "value": "kept", "kind": "method"}]})
        self.act("project.update", {"settings": {"field_visibility": {"metrics": False}}}, "user")
        self.act("project.update", {"settings": {"field_visibility": {"table": True}}}, "user")
        before = self.store.get_project(self.project_id)
        self.assertEqual(before["settings"]["field_visibility"], {"metrics": False, "table": True})
        for invalid in ({"columns": [{"key": "a"}, {"key": "a"}], "rows": []},
                        {"columns": [{"key": "score", "kind": "number"}], "rows": [{"score": "string"}]},
                        {"columns": [{"key": "a"}], "rows": [{"undeclared": 1}]}):
            with self.assertRaises(APIError):
                self.act("node.update", {"id": "#1", "table": invalid})
        self.assertEqual(before, self.store.get_project(self.project_id))
        self.assertEqual(len(FIELD_CATALOG), 26)
        self.assertTrue(all(field["description"] for field in FIELD_CATALOG))

    def test_preview_requests_have_exact_receipts_and_removal_retains_bytes(self):
        original = self.store.add_attachment(self.project_id, "data.csv", b"a,b\n1,2", "text/csv", self.node_id)["attachment"]
        request = self.act("attachment.preview_request", {"node_id": "#1", "attachment_id": original["id"]}, "user")
        self.act("event.ack", {"ids": [request["event"]["id"]], "status": "read"})
        image = self.store.add_attachment(self.project_id, "preview.png", b"png-evidence", "image/png", self.node_id, actor="agent")["attachment"]
        result = self.act("attachment.preview_ready", {"node_id": "#1", "attachment_id": original["id"], "preview_attachment_id": image["id"]})
        attached = result["project"]["nodes"][0]["attachments"][0]
        self.assertEqual(attached["preview_url"], image["url"])
        self.assertIsNotNone(attached["preview_read_at"])
        self.act("attachment.remove", {"node_id": "#1", "attachment_id": original["id"]}, "user")
        self.assertEqual(self.store.attachment(self.project_id, original["id"])["path"].read_bytes(), b"a,b\n1,2")

    def test_snapshot_roundtrip_preserves_history_settings_receipts_and_files(self):
        attachment = self.store.add_attachment(self.project_id, "figure.png", b"figure", "image/png", self.node_id)["attachment"]
        self.act("node.update", {"id": "#1", "presentation": "image", "primary_attachment_id": attachment["id"]})
        comment = self.act("comment.add", {"node_id": "#1", "body": "Keep this evidence"}, "user")
        self.act("event.ack", {"ids": [comment["event"]["id"]], "status": "acted"})
        self.act("project.update", {"settings": {"language": "Russian", "field_visibility": {"table": False}}}, "user")
        output = self.root / "project.zip"
        with patch.object(Path, "read_bytes", side_effect=AssertionError("Snapshot export must stream attachment files")):
            export_project(self.store, self.project_id, destination=output)
        with patch.object(zipfile.ZipFile, "read", autospec=True, side_effect=lambda archive, name, *args: archive.open(name).read() if name == "manifest.json" else self.fail("Import must stream blobs")):
            imported = import_project(self.store, output)["project"]
        self.assertNotEqual(imported["id"], self.project_id)
        self.assertEqual(imported["imported_from"]["project_id"], self.project_id)
        self.assertEqual(imported["settings"]["language"], "Russian")
        node = imported["nodes"][0]
        copied = node["attachments"][0]
        self.assertNotEqual(copied["id"], attachment["id"])
        self.assertEqual(node["primary_attachment_id"], copied["id"])
        self.assertEqual(self.store.attachment(imported["id"], copied["id"])["path"].read_bytes(), b"figure")
        comments = node["comments"]
        event = next(item for item in imported["events"] if item["id"] == comments[0]["event_id"])
        self.assertEqual(event["kind"], "comment.add")
        self.assertEqual(event["acted_at"], comments[0]["acted_at"])
        self.assertEqual(len(self.store.events(imported["id"])), len(self.store.events(self.project_id)))
        acknowledgement = next(item for item in imported["events"] if item["kind"] == "event.ack")
        self.assertEqual(acknowledgement["payload"]["ids"], [event["id"]])

    def test_snapshot_static_evidence_preserves_primary_attachment_and_table_urls(self):
        web = self.root / "web"
        (web / "demo" / "evidence").mkdir(parents=True)
        (web / "demo" / "evidence" / "plot.png").write_bytes(b"real-plot")
        (web / "demo" / "evidence" / "runs.csv").write_text("a,b\n1,2")
        self.act("node.update", {"id": "#1", "attachments": [{"id": "static-plot", "name": "Plot", "mime": "image/png", "url": "/demo/evidence/plot.png"}],
                                 "primary_attachment_id": "static-plot", "table": {"columns": [{"key": "a"}], "rows": [{"a": 1}], "source_url": "/demo/evidence/runs.csv"}})
        imported = import_project(self.store, export_project(self.store, self.project_id, web))["project"]
        node = imported["nodes"][0]
        self.assertEqual(node["primary_attachment_id"], node["attachments"][0]["id"])
        self.assertTrue(node["table"]["source_url"].startswith("/files/" + imported["id"] + "/"))

    def test_invalid_snapshot_leaves_no_partial_project_or_files(self):
        self.store.add_attachment(self.project_id, "file.txt", b"evidence", "text/plain", self.node_id)
        content = export_project(self.store, self.project_id)
        before_projects = self.store.list_projects()
        before_files = {path.name for path in self.store.attachments_dir.iterdir()}
        bad_archives = [
            altered_snapshot(content, lambda manifest: manifest["attachments"][0].update(sha256="wrong")),
            altered_snapshot(content, lambda manifest: manifest["project"]["settings"].update(field_visibility=[])),
            altered_snapshot(content, lambda manifest: manifest["project"]["nodes"][0].update(url="/files/missing/attachment")),
            altered_snapshot(content, lambda manifest: None, ("../escaped.txt", b"outside")),
        ]
        for invalid in bad_archives:
            with self.assertRaises(APIError):
                import_project(self.store, invalid)
        self.assertEqual(self.store.list_projects(), before_projects)
        self.assertEqual({path.name for path in self.store.attachments_dir.iterdir()}, before_files)
        self.assertFalse(list(self.store.runtime_dir.glob("snapshot-import-*")))

    def test_evidence_demo_step_only_advances_recorded_replay(self):
        replay = {"kind": "recorded", "cursor": 0, "playing": False,
                  "frames": [{"run_id": "one", "phase": "running", "recorded_at": "2026-11-06T12:00:00+00:00"},
                             {"run_id": "two", "phase": "complete", "recorded_at": "2026-11-06T12:01:00+00:00"}]}
        self.act("node.update", {"id": "#1", "status": "complete", "metrics": [{"label": "Score", "value": .75}], "replay": replay})
        with self.store.connect() as connection:
            project = self.store._load(connection, self.project_id)
            project.update(demo=True, demo_revision=3)
            self.store._save(connection, project)
        before = self.store.get_project(self.project_id)
        after = self.store.demo_step(self.project_id)["project"]
        self.assertEqual(after["nodes"][0]["replay"]["cursor"], 1)
        self.assertEqual(after["nodes"][0]["metrics"], before["nodes"][0]["metrics"])
        self.assertEqual(after["nodes"][0]["status"], "complete")
        self.assertEqual(after.get("last_agent_update"), before.get("last_agent_update"))
        self.assertEqual(after["resources"], before["resources"])

    def test_legacy_reset_remains_available_without_seeding_legacy_demos(self):
        from app.legacy_demo import build_projects
        legacy = self.store._normalize_project(build_projects()[0])
        legacy["demo"] = True
        with self.store.connect() as connection:
            connection.execute("INSERT INTO projects VALUES (?, ?, ?, ?)",
                               (legacy["id"], json.dumps(legacy), legacy["updated_at"], legacy["updated_at"]))
        upload = self.store.add_attachment(legacy["id"], "previous.txt", b"history", "text/plain")
        old_number = upload["project"]["nodes"][-1]["number"]
        self.store.ensure_demo_projects()
        self.assertNotIn("competition-demo", {project["id"] for project in self.store.list_projects()})
        reset = self.store.reset_demo(legacy["id"])
        self.assertTrue((Path(reset["history_path"]) / "workspace.json").is_file())
        added = self.store.apply_action(legacy["id"], "node.create", {"title": "After reset"})
        self.assertGreater(added["project"]["nodes"][-1]["number"], old_number)

    def test_skill_catalog_prefers_workspace_skill_and_preserves_origins(self):
        for folder, description in ((self.root / "skills" / "same", "Bundled behavior"),
                                    (self.root / ".agents" / "skills" / "same", "Workspace behavior")):
            folder.mkdir(parents=True)
            (folder / "SKILL.md").write_text('---\nname: same\ndescription: "' + description + '"\n---\n\n# Same\n')
        library = SkillLibrary(self.root, self.store.runtime_dir)
        skills = library.listing()["skills"]
        self.assertEqual(len(skills), 1)
        self.assertEqual(skills[0]["description"], "Workspace behavior")
        self.assertEqual(len(skills[0]["origins"]), 2)
        self.assertIn("Workspace behavior", library.read(skills[0]["entrypoint"])["content"])
        with self.assertRaises(APIError):
            library.read("workspace-agents/../../private.txt")

    def test_local_resource_scope_and_cache_are_explicit(self):
        monitor = LocalResourceMonitor()
        first = monitor.sample()
        second = monitor.sample()
        self.assertEqual(first["observed_at"], second["observed_at"])
        self.assertEqual(first["dashboard"]["pid"], second["dashboard"]["pid"])
        self.assertFalse(first["browser"]["available"])
        self.assertIsNone(first["browser"]["memory_bytes"])
        self.assertIn("reason", first["browser"])
        self.assertIsNone(first["dashboard"]["cpu_percent"])

    def test_http_snapshot_and_numbered_node_endpoints(self):
        web = self.root / "web"
        web.mkdir()
        (web / "index.html").write_text("Local")
        server = LocalHTTPServer(("127.0.0.1", 0), partial(DashboardHandler, store=self.store, web_dir=web))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            client = http.client.HTTPConnection("127.0.0.1", server.server_port)
            client.request("GET", "/api/projects/%s/nodes/%%231" % self.project_id)
            response = client.getresponse()
            self.assertEqual(response.status, 200)
            self.assertEqual(json.loads(response.read())["node"]["id"], self.node_id)
            client.request("GET", "/api/projects/%s/export" % self.project_id)
            response = client.getresponse()
            self.assertEqual(response.status, 200)
            archive = response.read()
            client.request("POST", "/api/projects/import", body=archive, headers={"Content-Type": "application/zip"})
            response = client.getresponse()
            self.assertEqual(response.status, 201)
            self.assertNotEqual(json.loads(response.read())["project"]["id"], self.project_id)
            client.close()
            self.assertFalse(list(self.store.runtime_dir.glob("snapshot-*.zip")))
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == "__main__":
    unittest.main()
