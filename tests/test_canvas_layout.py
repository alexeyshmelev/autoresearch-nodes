from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from app.archives import export_project, import_project
from app.canvas_layout import organize_project
from app.store import APIError, Store


class DashboardLayoutTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory(dir=Path(__file__).resolve().parents[1] / "local")
        self.addCleanup(directory.cleanup)
        self.store = Store(directory.name)
        self.project = self.store.create_project("Canvas layout")
        self.pid = self.project["id"]

    def act(self, action, data, actor="agent", **options):
        return self.store.apply_action(self.pid, action, data, actor, **options)

    def card(self, key, **data):
        self.act("node.create", {"id": key, "title": key, **data})
        return self.store.get_node(self.pid, key)

    def test_agent_content_cannot_move_or_group_cards_through_the_dashboard(self):
        card = self.act("node.create", {"id": "trial", "title": "Trial", "x": 9000, "group_id": "unknown"},
                        dashboard_layout=True)["project"]["nodes"][-1]
        self.assertNotEqual(card["x"], 9000)
        self.assertFalse(card.get("group_id"))
        patch = {"id": card["id"], "body": "Measured the result", "x": 8000}
        updated = self.act("node.update", patch, dashboard_layout=True)["project"]["nodes"][-1]
        self.assertEqual((updated["x"], updated["body"]), (card["x"], patch["body"]))
        for action, data in (("layout.update", {"nodes": [{"id": card["id"], "x": 7000}]}),
                             ("group.create", {"title": "Folder"})):
            with self.assertRaises(APIError) as denied:
                self.act(action, data, dashboard_layout=True)
            self.assertEqual(denied.exception.status, 403)
        payload = {"title": "New experiment", "run_key": "trial-run", "evidence_folder": "/evidence/trial",
                   "node": {"x": 9000, "group_id": "unknown"}}
        receipt = self.act("run.publish", payload, dashboard_layout=True, receipt_only=True)
        node = self.store.get_node(self.pid, receipt["entity"]["id"])
        self.assertNotEqual(node["x"], 9000)
        self.assertEqual(receipt, self.act("run.publish", payload, dashboard_layout=True, receipt_only=True))

    def test_drop_moves_the_colliding_neighbor_and_keeps_fixed_and_distant_cards(self):
        cards = [self.card(key, x=x, y=600, width=200, height=120)
                 for key, x in (("dragged", 0), ("neighbor", 330), ("fixed", 630), ("distant", 950))]
        self.act("layout.update", {"nodes": [{"id": "fixed", "x": 630}]}, "user")
        cards[2] = self.store.get_node(self.pid, "fixed")
        result = self.act("layout.update", {"nodes": [{"id": "dragged", "x": 150, "expected_revision": 1}],
                         "drag_view": [{"id": card["id"], "x": card["x"], "y": card["y"],
                                        "expected_revision": card["revision"]} for card in cards]}, "user")
        by_id = {card["id"]: card for card in result["project"]["nodes"]}
        self.assertEqual(by_id["dragged"]["x"], 150)
        self.assertEqual(by_id["neighbor"]["x"], 364)
        self.assertEqual(by_id["fixed"]["x"], 630)
        self.assertEqual(by_id["distant"]["x"], 950)
        self.assertNotIn("drag_view", result["event"]["payload"]["data"])
        self.assertEqual(result["event"]["payload"]["node_ids"], ["dragged", "neighbor"])

    def test_periodic_grouping_respects_active_inputs_and_returns_a_reused_run(self):
        now = datetime.now(timezone.utc)
        for index in range(8):
            observed = now - timedelta(minutes=100 - index)
            self.card(f"old-{index}", role="Experiment", status="completed", observed_at=observed.isoformat())
        self.act("layout.update", {"nodes": [{"id": "old-0", "x": 4400}]}, "user")
        self.act("question.create", {"node_id": "old-1", "prompt": "Review this?"})
        self.card("running", status="running")
        self.act("edge.create", {"source": "old-2", "target": "running", "relation": "input"})
        self.assertEqual(organize_project(self.store, self.pid, now), 2)
        folder = self.store.get_node(self.pid, "old-3")["group_id"]
        self.assertEqual(self.store.get_node(self.pid, "old-4")["group_id"], folder)
        for key in ("old-0", "old-1", "old-2", "old-5", "old-6", "old-7"):
            self.assertFalse(self.store.get_node(self.pid, key).get("group_id"), key)
        self.act("edge.create", {"source": "old-3", "target": "running", "relation": "input"})
        self.assertEqual(organize_project(self.store, self.pid, now), 1)
        self.assertFalse(self.store.get_node(self.pid, "old-3")["group_id"])
        self.assertEqual(organize_project(self.store, self.pid, now), 0)
        snapshot = import_project(self.store, export_project(self.store, self.pid))["project"]
        self.assertTrue(any(event["actor"] == "dashboard" for event in snapshot["events"]))
