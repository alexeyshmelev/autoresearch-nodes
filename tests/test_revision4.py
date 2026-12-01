"""Regression coverage for strict writes, graph reconnects and adoption policy."""

from concurrent.futures import ThreadPoolExecutor
from functools import partial
import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest

from app.archives import export_project, import_project
from app import VERSION
from app.contracts import ACTION_FIELDS, api_contract
from app.demo import build_projects
from app.server import DashboardHandler, LocalHTTPServer
from app.store import APIError, Store, validate_edge, validate_node, validate_resource
from test_revision3 import altered_snapshot


TEST_ROOT = Path(__file__).resolve().parents[1] / "local" / "revision4"


class Revision4Tests(unittest.TestCase):
    def setUp(self):
        TEST_ROOT.mkdir(parents=True, exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(prefix="backend-", dir=TEST_ROOT)
        self.root = Path(self.temporary.name)
        self.store = Store(self.root / "runtime")
        self.project_id = self.store.create_project("Adopt existing work")["id"]
        self.node_id = self.store.get_node(self.project_id, "#1")["id"]

    def tearDown(self):
        self.temporary.cleanup()

    def act(self, action, data, actor="agent", expected=None):
        return self.store.apply_action(self.project_id, action, data, actor, expected)

    def seed_legacy(self, edit):
        with self.store.connect() as connection:
            project = self.store._load(connection, self.project_id)
            edit(project)
            connection.execute("UPDATE projects SET document = ? WHERE id = ?", (json.dumps(project), self.project_id))

    def add_edge(self):
        self.act("node.create", {"id": "second", "title": "Second"})
        self.act("node.create", {"id": "third", "title": "Third"})
        result = self.act("edge.create", {"source": "#1", "target": "second", "label": "supports",
                                          "relation": "evidence", "proposed": True,
                                          "source_anchor": {"side": "right", "offset": .2},
                                          "target_anchor": {"side": "left", "offset": .6}})
        return result["project"]["edges"][0]

    def assert_rejected_without_changes(self, action, data, actor="agent", expected=None, status=400):
        before = self.store.get_project(self.project_id)
        with self.assertRaises(APIError) as failure:
            self.act(action, data, actor, expected)
        self.assertEqual(failure.exception.status, status)
        self.assertEqual(self.store.get_project(self.project_id), before)

    def test_reconnect_is_atomic_preserves_identity_and_records_all_affected_cards(self):
        original = self.add_edge()
        self.seed_legacy(lambda project: project["edges"][0].update(legacy_metadata={"paper": "retained"}))
        result = self.act("edge.update", {"id": original["id"], "source": "#2", "target": "#3",
                                           "source_anchor": {"side": "bottom", "offset": .4},
                                           "target_anchor": {"side": "top", "offset": .8}}, expected=1)
        edge = result["project"]["edges"][0]
        self.assertEqual(edge["id"], original["id"])
        self.assertEqual((edge["source"], edge["target"]), ("second", "third"))
        self.assertEqual(edge["source_anchor"], {"side": "bottom", "offset": .4})
        self.assertEqual(edge["target_anchor"], {"side": "top", "offset": .8})
        self.assertEqual(edge["legacy_metadata"], {"paper": "retained"})
        self.assertEqual([edge[key] for key in ("label", "relation", "proposed")], ["supports", "evidence", True])
        self.assertEqual(edge["revision"], 2)
        self.assertEqual(result["event"]["payload"]["node_ids"], [self.node_id, "second", "third"])
        self.assertEqual(result["event"]["payload"]["previous"]["source"], self.node_id)
        self.assertEqual(len([event for event in result["project"]["events"] if event["kind"] == "edge.create"]), 1)

    def test_reconnect_rejects_stale_dangling_archived_and_self_endpoints(self):
        edge = self.add_edge()
        self.act("edge.update", {"id": edge["id"], "target": "third"}, expected=1)
        self.assert_rejected_without_changes("edge.update", {"id": edge["id"], "target": "second"}, expected=1, status=409)
        for target, status in ((self.node_id, 400), ("missing", 404)):
            self.assert_rejected_without_changes("edge.update", {"id": edge["id"], "target": target}, status=status)
        self.act("node.archive", {"id": "second"})
        self.assert_rejected_without_changes("edge.update", {"id": edge["id"], "target": "second"}, status=404)

    def test_reconnect_concurrency_keeps_one_exact_revision_winner(self):
        edge = self.add_edge()
        def reconnect(target):
            try:
                self.act("edge.update", {"id": edge["id"], "target": target}, expected=1)
                return 200
            except APIError as failure:
                return failure.status
        with ThreadPoolExecutor(max_workers=2) as workers:
            statuses = list(workers.map(reconnect, ("second", "third")))
        self.assertEqual(sorted(statuses), [200, 409])
        events = self.store.events(self.project_id)
        self.assertEqual(len([event for event in events if event["kind"] == "edge.update"]), 1)

    def test_paused_sources_allow_geometry_and_user_edits_but_reject_new_agent_relationships(self):
        edge = self.add_edge()
        self.act("node.set_paused", {"id": "#1", "paused": True}, "user")
        self.act("edge.update", {"id": edge["id"], "label": "retained evidence",
                                  "source_anchor": {"side": "bottom", "offset": .5}})
        for patch in ({"target": "third"}, {"relation": "input"}):
            self.assert_rejected_without_changes("edge.update", {"id": edge["id"], **patch}, status=409)
        self.act("edge.update", {"id": edge["id"], "target": "third"}, "user")
        self.act("edge.update", {"id": edge["id"], "source": "second"})
        self.assert_rejected_without_changes("edge.update", {"id": edge["id"], "source": "#1"}, status=409)

    def test_group_resize_and_delete_preserve_member_cards(self):
        self.act("group.create", {"id": "group", "title": "Direction", "members": [{"id": "#1"}]})
        member = self.store.get_node(self.project_id, "#1")
        self.act("layout.update", {"groups": [{"id": "group", "width": 1200, "height": 700, "expected_revision": 1}]}, "user")
        self.assertEqual(self.store.get_node(self.project_id, "#1"), member)
        self.act("group.update", {"id": "group", "title": "New title", "color": "sage"}, "user", expected=2)
        self.act("group.delete", {"id": "group"}, "user", expected=3)
        current = self.store.get_node(self.project_id, "#1")
        self.assertEqual(current, {**member, "group_id": None, "revision": member["revision"] + 1,
                                   "field_revisions": {**member["field_revisions"], "group_id": member["revision"] + 1}})
        self.assertEqual(self.store.get_project(self.project_id)["groups"][0]["revision"], 4)

    def test_optimization_requires_agent_readiness_then_user_opt_in(self):
        project = self.store.get_project(self.project_id)
        self.assertFalse(project["settings"]["codebase_optimization_enabled"])
        self.assertFalse(project["adoption"]["initial_graph_ready"])
        opt_in = {"settings": {"codebase_optimization_enabled": True}}
        self.assert_rejected_without_changes("project.update", opt_in, "user", status=409)
        self.assert_rejected_without_changes("project.update", opt_in, "agent", status=403)
        self.assert_rejected_without_changes("adoption.ready", {}, "user", status=403)
        self.act("adoption.ready", {"summary": "Inventoried existing source and published its graph"})
        self.assert_rejected_without_changes("project.update", opt_in, "agent", status=403)
        enabled = self.act("project.update", opt_in, "user")["project"]
        self.assertTrue(enabled["settings"]["codebase_optimization_enabled"])
        reopened = Store(self.root / "runtime")
        self.assertEqual(reopened.get_project(self.project_id), enabled)
        self.act("project.update", {"settings": {"codebase_optimization_enabled": False}})
        self.assertFalse(self.store.get_project(self.project_id)["settings"]["codebase_optimization_enabled"])

    def test_legacy_adoption_migration_is_idempotent_and_keeps_all_graph_content(self):
        self.act("node.create", {"id": "history", "title": "Prior experiment"})
        self.act("node.archive", {"id": "history"})
        def remove_policy(project):
            project.pop("adoption")
            project["settings"].pop("codebase_optimization_enabled")
        self.seed_legacy(remove_policy)
        before = self.store.get_project(self.project_id)
        self.store = Store(self.root / "runtime")
        after = self.store.get_project(self.project_id)
        self.assertTrue(after["adoption"]["initial_graph_ready"])
        self.assertEqual(after["adoption"]["ready_by"], "legacy-migration")
        self.assertFalse(after["settings"]["codebase_optimization_enabled"])
        for key in ("nodes", "edges", "groups", "questions", "resources", "events"):
            self.assertEqual(after[key], before[key])
        self.assertEqual(after["revision"], before["revision"] + 1)
        self.assertEqual(Store(self.root / "runtime").get_project(self.project_id), after)

    def test_legacy_single_card_starter_is_unready(self):
        self.seed_legacy(lambda project: project.pop("adoption"))
        self.store = Store(self.root / "runtime")
        self.assertFalse(self.store.get_project(self.project_id)["adoption"]["initial_graph_ready"])

    def test_import_resets_opt_in_and_preserves_explicit_readiness(self):
        self.act("adoption.ready", {"summary": "Published"})
        self.act("project.update", {"settings": {"codebase_optimization_enabled": True}}, "user")
        content = export_project(self.store, self.project_id)
        imported = import_project(self.store, content)["project"]
        self.assertFalse(imported["settings"]["codebase_optimization_enabled"])
        self.assertEqual(imported["adoption"], self.store.get_project(self.project_id)["adoption"])
        unready = altered_snapshot(content, lambda manifest: manifest["project"]["adoption"].update(initial_graph_ready=False))
        self.assertFalse(import_project(self.store, unready)["project"]["adoption"]["initial_graph_ready"])

    def test_legacy_import_infers_ready_from_stored_cards(self):
        self.act("node.create", {"title": "Archived history", "id": "history"})
        self.act("node.archive", {"id": "history"})
        content = export_project(self.store, self.project_id)
        legacy = altered_snapshot(content, lambda manifest: manifest["project"].pop("adoption"))
        imported = import_project(self.store, legacy)["project"]
        self.assertTrue(imported["adoption"]["initial_graph_ready"])
        self.assertEqual(imported["adoption"]["ready_by"], "import")

    def test_new_writes_reject_unknown_top_level_and_nested_fields(self):
        cases = [
            ("node.create", {"title": "Extension", "custom_context": {"seed": 42}}),
            ("node.update", {"id": "#1", "custom_context": {"seed": 42}}),
            ("node.update", {"id": "#1", "fields": [{"kind": "legacy-kind", "value": 4}]}),
            ("node.update", {"id": "#1", "fields": [{"label": "Missing kind", "value": 4}]}),
            ("node.update", {"id": "#1", "metrics": [{"label": "Score", "arbitrary": 4}]}),
            ("node.update", {"id": "#1", "progress": {"current": 1, "total": 2, "arbitrary": 4}}),
            ("node.update", {"id": "#1", "table": {"columns": [{"key": "a", "extra": True}], "rows": []}}),
            ("project.update", {"settings": {"unknown": True}}),
            ("project.update", {"viewport": {"unknown": True}}),
            ("group.create", {"title": "Group", "unknown": True}),
            ("question.create", {"prompt": "Question?", "options": [{"unknown": True}]}),
            ("resource.upsert", {"gpu": {"utilization_percent": 10, "unknown": True}}),
        ]
        for action, data in cases:
            with self.subTest(action=action, data=data):
                self.assert_rejected_without_changes(action, data)
        edge = self.add_edge()
        self.assert_rejected_without_changes("edge.update", {"id": edge["id"], "source_anchor": {"side": "left", "offset": .5, "extra": 1}})

    def test_legacy_extensions_survive_supported_patches_reads_and_snapshots(self):
        def extend(project):
            project["nodes"][0].update(custom_context={"seed": 42}, fields=[{"kind": "legacy-kind", "label": "Legacy", "value": 4, "extra": "keep"}])
            project["settings"]["legacy_setting"] = "keep"
        self.seed_legacy(extend)
        self.act("node.update", {"id": "#1", "title": "Updated title", "links": [{"label": "Paper", "url": "https://example.com/paper"}]})
        self.act("project.update", {"settings": {"language": "Russian"}})
        project = self.store.get_project(self.project_id)
        node = self.store.get_node(self.project_id, "#1")
        self.assertEqual(node["custom_context"], {"seed": 42})
        self.assertEqual(node["fields"][0]["kind"], "legacy-kind")
        imported = import_project(self.store, export_project(self.store, self.project_id))["project"]
        self.assertEqual(imported["nodes"], project["nodes"])
        self.assertEqual(imported["settings"], project["settings"])

    def test_gpu_observations_accept_usage_and_memory_with_or_without_inventory(self):
        gpu = {"name": "GPU", "free": 1, "total": 4, "utilization_percent": 75.5,
               "memory_used_gb": 24.5, "memory_total_gb": 80}
        result = self.act("resource.upsert", {"id": "remote", "name": "Compute", "gpu": gpu})
        self.assertEqual(result["project"]["resources"][0]["gpu"], gpu)
        self.act("resource.upsert", {"id": "local", "gpu": {"utilization_percent": 25, "memory_used_gb": 2}})
        for value in (True, -1, 101, "75", None):
            self.assert_rejected_without_changes("resource.upsert", {"id": "remote", "gpu": {**gpu, "utilization_percent": value}})

    def test_recorded_demo_replays_support_full_updates_with_provenance_and_playback(self):
        for project in build_projects():
            for node in project["nodes"]:
                validate_node(node, strict=True)
                replay = node.get("replay")
                if replay:
                    patch = {**replay, "playing": False, "loop": False}
                    result = self.act("node.update", {"id": "#1", "replay": patch})
                    self.assertEqual(result["project"]["nodes"][0]["replay"], patch)
                    for invalid in ({"source_url": "javascript:alert(1)"}, {"source_path": []}, {"loop": 1}):
                        self.assert_rejected_without_changes("node.update", {"id": "#1", "replay": {**patch, **invalid}})
            for edge in project["edges"]:
                validate_edge(edge, strict=True)
            for resource in project["resources"]:
                validate_resource(resource, strict=True)

    def test_contract_endpoint_and_unknown_envelope_rejection(self):
        web = self.root / "web"
        web.mkdir()
        server = LocalHTTPServer(("127.0.0.1", 0), partial(DashboardHandler, store=self.store, web_dir=web))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        client = http.client.HTTPConnection("127.0.0.1", server.server_port)
        try:
            client.request("GET", "/api/contract")
            response = client.getresponse()
            self.assertEqual(response.status, 200)
            contract = json.loads(response.read())
            self.assertEqual(contract, api_contract())
            self.assertEqual(set(contract["actions"]), set(ACTION_FIELDS))
            self.assertEqual(contract["version"], VERSION)
            for action in contract["actions"]:
                with self.assertRaises(APIError) as recognized:
                    self.store.apply_action("absent-project", action, {}, "agent")
                self.assertEqual(recognized.exception.status, 404, action)
            before = self.store.get_project(self.project_id)
            client.request("POST", "/api/projects/%s/actions" % self.project_id,
                           body=json.dumps({"action": "node.archive", "data": {"id": "#1"}, "unknown": True}),
                           headers={"Content-Type": "application/json"})
            response = client.getresponse()
            self.assertEqual(response.status, 400)
            response.read()
            self.assertEqual(self.store.get_project(self.project_id), before)
        finally:
            client.close()
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
