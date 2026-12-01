"""Publication recovery, bounded history and safe concurrent card updates."""

from concurrent.futures import ThreadPoolExecutor
from functools import partial
import http.client
import io
import json
from pathlib import Path
import random
import tempfile
import threading
import unittest
from unittest.mock import patch

import autoresearch
from app.archives import export_project, import_project
from app.server import DashboardHandler, LocalHTTPServer
from app.placement import nearest_origin, place_node
from app.store import APIError, Store
from app.workflow import event_page, get_event, node_inputs, search_nodes


TEST_ROOT = Path(__file__).resolve().parents[1] / "local" / "revision7"


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        TEST_ROOT.mkdir(parents=True, exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(prefix="workflow-", dir=TEST_ROOT)
        self.root = Path(self.temporary.name)
        self.store = Store(self.root / "runtime")
        self.project_id = self.store.create_project("Research workflow")["id"]

    def tearDown(self):
        self.temporary.cleanup()

    def act(self, action, data, **options):
        return self.store.apply_action(self.project_id, action, data, "agent", **options)

    def node(self, title, **fields):
        return self.act("node.create", {"title": title, **fields}, receipt_only=True)["entity"]

    def publication(self):
        inputs = [self.node("Input %d" % index) for index in range(4)]
        return {"run_key": "benchmark:731", "title": "Verified construction", "evidence_folder": "experiments/731",
                "sources": [{"source": "#%d" % item["number"], "relation": "input", "label": "uses"} for item in inputs],
                "node": {"status": "completed", "metrics": [{"label": "Score", "value": 136655, "unit": "instructions"}]}}

    def test_publication_retry_recovers_original_receipt_after_restart_and_later_edit(self):
        request = self.publication()
        receipt = self.act("run.publish", request, receipt_only=True)
        self.assertEqual(len(receipt["edge_ids"]), 4)
        node_id = receipt["entity"]["id"]
        self.act("node.update", {"id": node_id, "body": "Later interpretation"})
        self.store = Store(self.store.runtime_dir)
        # The client discarded the committed response. Its identical retry must
        # recover the original receipt even after another writer edits the card.
        retry = self.act("run.publish", request, receipt_only=True)
        self.assertEqual(retry, receipt)
        full = self.act("run.publish", request)
        self.assertEqual(full["receipt"], receipt)
        graph = full["project"]
        self.assertEqual(len([node for node in graph["nodes"] if node.get("run_key") == request["run_key"]]), 1)
        self.assertEqual(len([edge for edge in graph["edges"] if edge["target"] == node_id]), 4)
        self.assertEqual(len([event for event in graph["events"] if event["kind"] == "run.publish"]), 1)
        with self.assertRaises(APIError) as conflict:
            self.act("run.publish", {**request, "title": "Different request"}, receipt_only=True)
        self.assertEqual(conflict.exception.status, 409)
        self.assertEqual(conflict.exception.details["receipt"], receipt)
        self.assertEqual(self.store.get_project(self.project_id), graph)

    def test_concurrent_duplicate_publish_produces_one_atomic_card(self):
        request = self.publication()
        barrier = threading.Barrier(2)
        def publish():
            barrier.wait()
            return self.act("run.publish", request, receipt_only=True)
        with ThreadPoolExecutor(max_workers=2) as pool:
            receipts = list(pool.map(lambda _: publish(), range(2)))
        self.assertEqual(receipts[0], receipts[1])
        self.assertEqual(len(self.store.get_project(self.project_id)["edges"]), 4)

    def test_demo_reset_preserves_original_receipt_history_and_allows_fresh_publication(self):
        self.store.ensure_demo_projects()
        project_id = next(project["id"] for project in self.store.list_projects() if project.get("demo"))
        data = {"run_key": "demo-trial", "title": "A demo publication", "evidence_folder": "local/demo-trial"}
        first = self.store.apply_action(project_id, "run.publish", data, "agent", receipt_only=True)
        reset = self.store.reset_demo(project_id)
        history = json.loads((Path(reset["history_path"]) / "workspace.json").read_text())
        self.assertEqual(history["run_publications"][0]["receipt"], first)
        second = self.store.apply_action(project_id, "run.publish", data, "agent", receipt_only=True)
        self.assertNotEqual(second["entity"]["id"], first["entity"]["id"])
        self.assertNotEqual(second["event_ids"], first["event_ids"])

    def test_invalid_or_paused_source_rolls_back_card_number_and_all_edges(self):
        request = self.publication()
        self.act("node.set_paused", {"id": request["sources"][-1]["source"], "paused": True})
        before = self.store.get_project(self.project_id)
        with self.assertRaises(APIError) as paused:
            self.act("run.publish", request, receipt_only=True)
        self.assertEqual(paused.exception.status, 409)
        self.assertEqual(self.store.get_project(self.project_id), before)
        self.act("node.set_paused", {"id": request["sources"][-1]["source"], "paused": False})
        before = self.store.get_project(self.project_id)
        for bad in ({"relation": []}, {"source": "missing"}, {"proposed": "yes"}):
            candidate = {**request, "sources": [*request["sources"][:-1], {**request["sources"][-1], **bad}]}
            with self.subTest(bad=bad), self.assertRaises(APIError):
                self.act("run.publish", candidate, receipt_only=True)
            self.assertEqual(self.store.get_project(self.project_id), before)

    def test_new_cards_place_without_collisions_and_preserve_explicit_coordinates(self):
        existing = self.store.get_project(self.project_id)["nodes"][0]
        for index in range(12):
            self.node("Automatic %d" % index)
        graph = self.store.get_project(self.project_id)
        self.assertEqual(graph["nodes"][0], existing)
        for index, node in enumerate(graph["nodes"]):
            for other in graph["nodes"][index + 1:]:
                self.assertTrue(node["x"] + node["width"] <= other["x"] or other["x"] + other["width"] <= node["x"] or
                                node["y"] + node["height"] <= other["y"] or other["y"] + other["height"] <= node["y"])
        item = self.node("Explicit", x=100, y=100)
        self.assertEqual(self.store.get_node(self.project_id, item["id"])["x"], 100)

    def test_search_and_inputs_find_run_and_verification_without_full_graph(self):
        request = self.publication()
        request["node"]["paths"] = [{"label": "Verification manifest", "path": "experiments/731/scored/result.json"}]
        receipt = self.act("run.publish", request, receipt_only=True)
        with patch.object(self.store, "get_project", side_effect=AssertionError("Full graph response not needed")):
            search = search_nodes(self.store, self.project_id, evidence_path="731", status="completed", limit=1)
            self.assertEqual(search["nodes"][0]["id"], receipt["entity"]["id"])
            self.assertEqual(search["nodes"][0]["match"]["field"], "paths")
            details = node_inputs(self.store, self.project_id, "#%s" % receipt["entity"]["number"])
            self.assertEqual(len(details["inputs"]), 4)
            self.assertIn("experiments/731/scored/result.json", [item["path"] for item in details["node"]["paths"]])
        self.assertLess(len(json.dumps(search)) + len(json.dumps(details)), 5000)
        self.act("node.set_paused", {"id": request["sources"][0]["source"], "paused": True})
        self.assertEqual(node_inputs(self.store, self.project_id, receipt["entity"]["id"])["inputs"][0]["ineligible_reason"], "paused")
        found = search_nodes(self.store, self.project_id, source=request["sources"][0]["source"], run_key=request["run_key"])
        self.assertEqual(len(found["nodes"]), 1)

    def test_search_paginates_grouped_negative_results_and_archived_cards(self):
        group = self.act("group.create", {"title": "Bounded negative comparisons"}, receipt_only=True)["entity"]
        nodes = [self.node("No improvement %d" % i, group_id=group["id"], x=100, y=100, status="completed", metrics=[{"label": "Fresh gain", "value": 0}]) for i in range(5)]
        cursor, seen = 0, []
        while True:
            page = search_nodes(self.store, self.project_id, q="Bounded negative", after=cursor, limit=2)
            seen += [item["id"] for item in page["nodes"]]
            cursor = page["next_cursor"]
            if not page["has_more"]:
                break
        self.assertEqual(seen, [item["id"] for item in nodes])
        self.assertEqual(len(search_nodes(self.store, self.project_id, q="Fresh gain 0")["nodes"]), 5)
        self.act("node.archive", {"id": nodes[0]["id"]})
        self.assertEqual(len(search_nodes(self.store, self.project_id, q="No improvement")["nodes"]), 4)
        self.assertEqual(len(search_nodes(self.store, self.project_id, q="No improvement", include_archived=True)["nodes"]), 5)

    def test_progress_preserves_evidence_and_revision_checked_union_preserves_attachment(self):
        item = self.node("Running comparison", paths={"Log": "run/train.log", "Manifest": "run/manifest.json"}, links=[{"label": "Paper", "url": "https://example.org/paper"}])
        upload = self.store.add_attachment(self.project_id, "owner.txt", b"Owner guidance", "text/plain", item["id"], actor="user")
        attachment = upload["attachment"]
        self.act("node.progress", {"id": item["id"], "progress": {"current": 2, "total": 5}, "observed_at": "2026-11-19T10:00:00Z"})
        node = self.store.get_node(self.project_id, item["id"])
        self.assertEqual(node["paths"], {"Log": "run/train.log", "Manifest": "run/manifest.json"})
        self.assertEqual(node["attachments"], [attachment])
        self.act("node.evidence.add", {"id": item["id"], "paths": [{"label": "Figure", "path": "run/figure.png"}, {"path": "run/train.log"}],
                                       "links": [{"label": "New label should not overwrite", "url": "https://example.org/paper"}]}, expected_revision=node["revision"])
        merged = self.store.get_node(self.project_id, item["id"])
        self.assertEqual(len(merged["paths"]), 3)
        self.assertEqual(merged["links"], node["links"])
        self.assertEqual(merged["attachments"], [attachment])
        with self.assertRaises(APIError) as stale:
            self.act("node.evidence.add", {"id": item["id"], "paths": ["stale"]}, expected_revision=node["revision"])
        self.assertEqual(stale.exception.status, 409)
        self.assertIn("paths", stale.exception.details["changed_fields"])
        for invalid in ({"paths": ["would overwrite"]}, {"observed_at": "2026-11-19T09:00:00Z"}):
            with self.assertRaises(APIError):
                self.act("node.progress", {"id": item["id"], "progress": {"current": 1, "total": 5}, "observed_at": "2026-11-19T10:01:00Z", **invalid})
        self.assertEqual(self.store.get_node(self.project_id, item["id"]), merged)

    def test_compact_events_preserve_exact_ids_and_old_unresolved_guidance(self):
        item = self.node("Tactics")
        guide = self.store.apply_action(self.project_id, "comment.add", {"node_id": item["id"], "body": "Compare equal budgets"}, "user")["event"]
        self.act("event.ack", {"ids": [guide["id"]], "status": "read"}, receipt_only=True)
        for index in range(7):
            self.act("node.update", {"id": item["id"], "body": "Observation %d" % index}, receipt_only=True)
        expected = sorted(event["id"] for event in self.store.events(self.project_id) if event["actor"] == "agent")
        cursor, through, seen = 0, None, []
        while True:
            page = event_page(self.store, self.project_id, after=cursor, through=through, actor="agent", limit=2)
            seen.extend(event["id"] for event in page["events"])
            through, cursor = page["through"], page["next_cursor"]
            if len(seen) == 2:
                self.act("node.update", {"id": item["id"], "body": "Arrived during paging"}, receipt_only=True)
            if not page["has_more"]:
                break
        self.assertEqual(seen, expected)
        next_page = event_page(self.store, self.project_id, after=cursor)
        self.assertEqual(len(next_page["events"]), 1)
        unresolved = event_page(self.store, self.project_id, unresolved=True, node=item["id"])
        self.assertEqual([event["id"] for event in unresolved["events"]], [guide["id"]])
        self.assertEqual(event_page(self.store, self.project_id, pending=True, node=item["id"])["events"], [])
        self.assertIsNone(get_event(self.store, self.project_id, guide["id"])["acted_at"])
        before = self.store.get_node(self.project_id, item["id"])
        with patch("app.store.timestamp", return_value="2026-11-20T10:00:00Z"):
            self.act("event.ack", {"ids": [guide["id"]], "status": "acted", "response": "Linked the paired comparison"}, receipt_only=True)
        after = self.store.get_node(self.project_id, item["id"])
        self.assertEqual(after["updated_at"], before["updated_at"])
        self.assertEqual(after["field_revisions"]["comments"], after["revision"])
        self.assertEqual(event_page(self.store, self.project_id, unresolved=True, node=item["id"])["events"], [])

    def test_large_legacy_audit_remains_available_but_summary_and_receipt_are_small(self):
        item = self.node("Large tactics record")
        with self.store.connect() as connection:
            audit = self.store._event(connection, self.project_id, item["id"], "node.update", "agent", "Updated tactics",
                                      {"node_ids": [item["id"]], "data": {"body": "x" * 400000}, "previous": {"body": "y" * 400000}})
        with patch.object(self.store, "_load", side_effect=AssertionError("No project decode for unfiltered events")):
            page = event_page(self.store, self.project_id, after=audit["id"] - 1)
            original = get_event(self.store, self.project_id, audit["id"])
        self.assertLess(len(json.dumps(page)), 1500)
        self.assertEqual(page["events"][0]["changed_fields"], ["body"])
        self.assertEqual(original["payload"], audit["payload"])
        with patch.object(self.store, "_with_events", side_effect=AssertionError("No embedded history for compact writes")):
            receipt = self.act("node.update", {"id": item["id"], "body": "Short update"}, receipt_only=True)
        self.assertNotIn("project", receipt)
        self.assertLess(len(json.dumps(receipt)), 1500)

    def test_timestamps_track_content_without_relabeling_old_creation_or_layout(self):
        with patch("app.store.timestamp", return_value="2026-11-19T10:00:00Z"):
            item = self.node("Tracked card")
        first = self.store.get_node(self.project_id, item["id"])
        self.assertEqual(first["created_at"], "2026-11-19T10:00:00Z")
        with patch("app.store.timestamp", return_value="2026-11-19T11:00:00Z"):
            self.act("node.update", {"id": item["id"], "x": 900})
        moved = self.store.get_node(self.project_id, item["id"])
        self.assertEqual(moved["updated_at"], first["updated_at"])
        with self.assertRaises(APIError) as conflict:
            self.act("node.update", {"id": item["id"], "body": "Concurrent edit"}, expected_revision=first["revision"])
        self.assertEqual(conflict.exception.details["changed_fields"], ["x"])
        self.assertTrue(conflict.exception.details["changes_complete"])
        with self.store.connect() as connection:
            graph = self.store._load(connection, self.project_id)
            legacy = next(node for node in graph["nodes"] if node["id"] == item["id"])
            for key in ("created_at", "updated_at", "field_revisions", "field_revision_base"):
                legacy.pop(key, None)
            self.store._save(connection, graph)
            # Simulate a legacy observation with no recorded creation evidence.
            # Ordinary missing dates may now be recovered from real create events.
            connection.execute("UPDATE events SET kind = 'legacy.observation' WHERE project_id = ? AND entity_id = ? AND kind = 'node.create'",
                               (self.project_id, item["id"]))
        with patch("app.store.timestamp", return_value="2026-11-19T12:00:00Z"):
            self.act("comment.add", {"node_id": item["id"], "body": "New interpretation"})
        legacy = self.store.get_node(self.project_id, item["id"])
        self.assertNotIn("created_at", legacy)
        self.assertEqual(legacy["updated_at"], "2026-11-19T12:00:00Z")
        self.assertEqual(self.store.get_project(self.project_id)["latest_research_activity"]["node_id"], item["id"])

    def test_imported_run_key_reserves_identity_without_invalid_original_receipt(self):
        request = self.publication()
        self.act("run.publish", request, receipt_only=True)
        restored = import_project(self.store, export_project(self.store, self.project_id))["project"]
        with self.assertRaises(APIError) as conflict:
            self.store.apply_action(restored["id"], "run.publish", request, "agent", receipt_only=True)
        self.assertEqual(conflict.exception.status, 409)
        self.assertEqual(conflict.exception.details["run_key"], request["run_key"])

    def test_http_and_cli_expose_bounded_queries_and_opt_in_receipts(self):
        server = LocalHTTPServer(("127.0.0.1", 0), partial(DashboardHandler, store=self.store, web_dir=TEST_ROOT.parents[1] / "web"))
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        client = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
        prefix = "/api/projects/" + self.project_id
        try:
            payload = json.dumps({"action": "node.create", "actor": "agent", "data": {"title": "HTTP card"}})
            client.request("POST", prefix + "/actions?receipt=1", payload, {"Content-Type": "application/json"})
            response = client.getresponse()
            self.assertEqual(response.status, 200)
            receipt = json.loads(response.read())
            self.assertNotIn("project", receipt)
            for path in ("/nodes/search?q=HTTP&limit=1", "/nodes/%%23%d/inputs" % receipt["entity"]["number"],
                         "/events?summary=1&limit=1", "/events/%d" % receipt["event_ids"][0]):
                client.request("GET", prefix + path)
                response = client.getresponse()
                self.assertEqual(response.status, 200)
                self.assertLess(len(response.read()), 5000)
            for bad in ("/events?limit=201", "/events?after=-1", "/nodes/search?limit=0", "/nodes/search?after=1.5"):
                client.request("GET", prefix + bad)
                response = client.getresponse()
                self.assertEqual(response.status, 400)
                response.read()
            output = io.StringIO()
            with patch("sys.stdout", output):
                code = autoresearch.main(["--url", "http://127.0.0.1:%d" % server.server_port, "events", self.project_id,
                                          "--summary", "--actor", "agent", "--limit", "1"])
            self.assertEqual(code, 0)
            self.assertIn("next_cursor", json.loads(output.getvalue()))
        finally:
            client.close()
            server.shutdown()
            server.server_close()
            worker.join(2)

    def test_placement_sweep_matches_exhaustive_small_canvas_and_finds_left_or_lower_gap(self):
        rng = random.Random(731)
        for _ in range(60):
            boxes = [(rng.randrange(0, 10), rng.randrange(0, 10), rng.randrange(1, 5), rng.randrange(1, 5)) for _ in range(6)]
            preferred = (rng.randrange(0, 10), rng.randrange(0, 10))
            feasible = [(abs(x - preferred[0]) + 1.5 * abs(y - preferred[1]), abs(y - preferred[1]), abs(x - preferred[0]), x, y)
                        for x in range(11) for y in range(11)
                        if all(x + 2 <= bx or bx + bw <= x or y + 2 <= by or by + bh <= y for bx, by, bw, bh in boxes)]
            expected = min(feasible)[-2:] if feasible else None
            self.assertEqual(nearest_origin(boxes, 2, 2, preferred, (0, 0, 12, 12), margin=0), expected)
        self.assertEqual(nearest_origin([(3, 0, 7, 10)], 2, 2, (9, 5), (0, 0, 10, 10), margin=0), (1, 5))
        self.assertEqual(nearest_origin([(0, 0, 10, 6)], 2, 2, (4, 4), (0, 0, 10, 10), margin=0), (4, 6))

    def test_placement_accounts_for_expanded_and_collapsed_groups_and_dense_history(self):
        graph = {"nodes": [{"id": str(i), "x": (i % 100) * 100, "y": (i // 100) * 100,
                            "width": 76, "height": 76} for i in range(5000)], "groups": []}
        node = {"width": 50, "height": 50}
        place_node(graph, node, ["0"])
        self.assertTrue(all(node["x"] + 74 <= card["x"] or card["x"] + 100 <= node["x"] or
                            node["y"] + 74 <= card["y"] or card["y"] + 100 <= node["y"] for card in graph["nodes"]))
        graph = {"nodes": [], "groups": [{"id": "folder", "x": 0, "y": 0, "width": 600, "height": 500}]}
        outside = {"width": 100, "height": 100}
        place_node(graph, outside)
        self.assertTrue(outside["x"] + 124 <= 0 or outside["x"] >= 624 or outside["y"] + 124 <= 0 or outside["y"] >= 524)
        inside = {"width": 100, "height": 100, "group_id": "folder"}
        place_node(graph, inside)
        self.assertEqual((inside["x"], inside["y"]), (24, 60))
        graph["groups"][0]["collapsed"] = True
        collapsed = {"width": 100, "height": 100}
        place_node(graph, collapsed)
        self.assertEqual((collapsed["x"], collapsed["y"]), (100, 129))


if __name__ == "__main__":
    unittest.main()
