"""Atomic enclosure-based collection when a group grows or reopens."""

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import tempfile
import unittest

from app.archives import export_project, import_project
from app import VERSION
from app.contracts import CARD_DEFAULT_DIMENSIONS, api_contract
from app.store import APIError, Store


TEST_ROOT = Path(__file__).resolve().parents[1] / "local" / "revision5"


class GroupCollectionTests(unittest.TestCase):
    def setUp(self):
        TEST_ROOT.mkdir(parents=True, exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(prefix="backend-", dir=TEST_ROOT)
        self.store = Store(self.temporary.name)
        self.project_id = self.store.create_project("Group enclosure")["id"]
        self.act("node.update", {"id": "#1", "x": -1000, "y": -1000})
        self.act("group.create", {"id": "group", "title": "Direction", "x": 0, "y": 0, "width": 100, "height": 100})

    def tearDown(self):
        self.temporary.cleanup()

    def act(self, action, data, actor="user", expected=None):
        return self.store.apply_action(self.project_id, action, data, actor, expected)

    def card(self, identifier, x=200, y=200, **extra):
        self.act("node.create", {"id": identifier, "title": identifier, "x": x, "y": y,
                                 "width": 50, "height": 50, **extra}, "agent")
        return self.store.get_node(self.project_id, identifier)

    def grow(self, **extra):
        return self.act("group.update", {"id": "group", "width": 300, "height": 300, "collect_enclosed": True, **extra})

    def test_saved_owner_positions_survive_repacking_and_historical_layout_edits(self):
        self.act("group.create", {"id": "archive", "title": "Prior work", "x": 1100, "y": 9000,
                                  "collapsed": True}, "agent")
        with self.store.connect() as connection:
            document = self.store._load(connection, self.project_id)
            self.assertNotIn("owner_positioned", document["groups"][-1])
            self.store._event(connection, self.project_id, "archive", "layout.update", "user",
                              "Moved a folder before placement metadata",
                              {"data": {"groups": [{"id": "archive", "x": 1100, "y": 9000}]}})
        project = self.store.get_project(self.project_id)
        self.assertEqual(project["owner_positioned_groups"], ["archive"])
        result = self.act("layout.update", {"groups": [{"id": "archive", "x": 170, "y": 450,
                                                        "expected_revision": 1}]})
        folder = next(group for group in result["project"]["groups"] if group["id"] == "archive")
        self.assertEqual((folder["x"], folder["y"]), (170, 450))
        self.assertTrue(folder["owner_positioned"])

    def test_growth_collects_full_enclosure_and_preserves_other_memberships(self):
        inside = self.card("inside")
        boundary = self.card("boundary", x=250, y=250)
        self.card("partial", x=275, y=275)
        self.card("outside", x=400)
        self.card("archived")
        self.act("node.archive", {"id": "archived"})
        self.act("group.create", {"id": "other", "title": "Other"})
        assigned = self.card("assigned", group_id="other")
        member = self.card("member", x=500, group_id="group")
        result = self.grow()
        for original in (inside, boundary):
            self.assertEqual(self.store.get_node(self.project_id, original["id"]),
                             {**original, "group_id": "group", "revision": original["revision"] + 1,
                              "field_revisions": {**original["field_revisions"], "group_id": original["revision"] + 1}})
        for identifier in ("partial", "outside", "archived"):
            self.assertIsNone(self.store.get_node(self.project_id, identifier).get("group_id"))
        self.assertEqual(self.store.get_node(self.project_id, "assigned"), assigned)
        self.assertEqual(self.store.get_node(self.project_id, "member"), member)
        self.assertEqual(result["event"]["payload"]["previous"]["members"], [
            {"id": "inside", "group_id": None, "revision": 1},
            {"id": "boundary", "group_id": None, "revision": 1}])
        self.assertEqual(result["event"]["payload"]["node_ids"], ["inside", "boundary", "member"])
        self.assertIn("collected 2 cards", result["event"]["summary"])
        self.assertNotIn("collect_enclosed", result["project"]["groups"][0])

    def test_growth_from_left_and_top_uses_updated_rectangle(self):
        self.card("left-top", x=-50, y=-50)
        self.card("left-partial", x=-51, y=-50)
        self.act("group.update", {"id": "group", "x": -50, "y": -50,
                                  "width": 150, "height": 150, "collect_enclosed": True})
        self.assertEqual(self.store.get_node(self.project_id, "left-top")["group_id"], "group")
        self.assertIsNone(self.store.get_node(self.project_id, "left-partial").get("group_id"))

    def test_omission_false_shrink_move_rename_and_unchanged_size_do_not_collect(self):
        original = self.card("inside", x=10, y=10)
        for patch in ({"width": 300, "height": 300},
                      {"width": 400, "collect_enclosed": False},
                      {"width": 200, "height": 200, "collect_enclosed": True},
                      {"width": 200, "height": 200, "collect_enclosed": True},
                      {"x": -10, "y": -10, "collect_enclosed": True},
                      {"title": "Renamed", "collect_enclosed": True}):
            with self.subTest(patch=patch):
                self.act("group.update", {"id": "group", **patch})
                self.assertEqual(self.store.get_node(self.project_id, "inside"), original)

    def test_reopening_collects_once_and_shrinking_retains_members(self):
        self.card("inside", x=10, y=10)
        self.act("group.update", {"id": "group", "collapsed": True, "collect_enclosed": True})
        self.act("group.update", {"id": "group", "width": 300, "height": 300, "collect_enclosed": True})
        self.assertIsNone(self.store.get_node(self.project_id, "inside").get("group_id"))
        result = self.act("group.update", {"id": "group", "collapsed": False, "collect_enclosed": True})
        member = self.store.get_node(self.project_id, "inside")
        self.assertEqual(member["group_id"], "group")
        self.assertEqual(result["event"]["payload"]["previous"]["members"][0]["id"], "inside")
        self.act("group.update", {"id": "group", "collapsed": False, "collect_enclosed": True})
        self.act("group.update", {"id": "group", "width": 20, "height": 20, "collect_enclosed": True})
        self.assertEqual(self.store.get_node(self.project_id, "inside"), member)

    def test_invalid_and_stale_requests_leave_group_cards_and_events_exact(self):
        self.card("inside")
        self.act("group.update", {"id": "group", "title": "Current"})
        before = self.store.get_project(self.project_id)
        cases = [({"collect_enclosed": "yes"}, None, 400),
                 ({"width": 0, "collect_enclosed": True}, None, 400),
                 ({"width": 300, "height": 300, "collect_enclosed": True}, 1, 409)]
        for patch, expected, status in cases:
            with self.subTest(patch=patch), self.assertRaises(APIError) as failure:
                self.act("group.update", {"id": "group", **patch}, expected=expected)
            self.assertEqual(failure.exception.status, status)
            self.assertEqual(self.store.get_project(self.project_id), before)

    def test_collection_uses_current_card_geometry_membership_and_content(self):
        self.card("moved")
        self.card("assigned")
        self.card("edited")
        self.act("group.create", {"id": "other", "title": "Other"})
        self.act("node.update", {"id": "moved", "x": 700})
        self.act("node.update", {"id": "assigned", "group_id": "other"})
        self.act("node.update", {"id": "edited", "body": "Latest agent evidence"}, "agent")
        self.grow()
        self.assertIsNone(self.store.get_node(self.project_id, "moved").get("group_id"))
        self.assertEqual(self.store.get_node(self.project_id, "assigned")["group_id"], "other")
        edited = self.store.get_node(self.project_id, "edited")
        self.assertEqual((edited["group_id"], edited["body"], edited["revision"]), ("group", "Latest agent evidence", 3))

    def test_competing_groups_collect_each_card_once(self):
        self.card("inside")
        self.act("group.create", {"id": "other", "title": "Other", "x": 0, "y": 0, "width": 100, "height": 100})
        def expand(identifier):
            return self.act("group.update", {"id": identifier, "width": 300, "height": 300, "collect_enclosed": True}, expected=1)
        with ThreadPoolExecutor(max_workers=2) as workers:
            results = list(workers.map(expand, ("group", "other")))
        collected = [member for result in results for member in result["event"]["payload"]["previous"].get("members", [])]
        self.assertEqual([member["id"] for member in collected], ["inside"])
        self.assertEqual(self.store.get_node(self.project_id, "inside")["revision"], 2)

    def test_legacy_card_bounds_match_renderer_defaults_and_explicit_overrides(self):
        for size in CARD_DEFAULT_DIMENSIONS:
            self.card(size, x=0, y=0, size=size)
        self.card("override", x=0, y=0, size="large", width=50)
        with self.store.connect() as connection:
            project = self.store._load(connection, self.project_id)
            for node in project["nodes"]:
                if node["id"] in CARD_DEFAULT_DIMENSIONS:
                    node.pop("width")
                    node.pop("height")
                elif node["id"] == "override":
                    node.pop("height")
            connection.execute("UPDATE projects SET document = ? WHERE id = ?", (json.dumps(project), self.project_id))
        self.act("group.update", {"id": "group", "width": 300, "height": 280, "collect_enclosed": True})
        for identifier in ("compact", "medium"):
            self.assertEqual(self.store.get_node(self.project_id, identifier)["group_id"], "group")
        for identifier in ("large", "override"):
            self.assertIsNone(self.store.get_node(self.project_id, identifier).get("group_id"))
        self.act("group.update", {"id": "group", "width": 300, "height": 410, "collect_enclosed": True})
        self.assertEqual(self.store.get_node(self.project_id, "override")["group_id"], "group")
        self.assertIsNone(self.store.get_node(self.project_id, "large").get("group_id"))

    def test_agent_visual_collection_preserves_planning_pause_and_execution(self):
        self.card("paused", status="running")
        self.act("node.set_paused", {"id": "paused", "paused": True})
        before = self.store.get_node(self.project_id, "paused")
        self.act("group.update", {"id": "group", "width": 300, "height": 300, "collect_enclosed": True}, "agent")
        self.assertEqual(self.store.get_node(self.project_id, "paused"), {**before, "group_id": "group", "revision": before["revision"] + 1,
                         "field_revisions": {**before["field_revisions"], "group_id": before["revision"] + 1}})
        with self.assertRaises(APIError) as failure:
            self.act("edge.create", {"source": "paused", "target": "#1"}, "agent")
        self.assertEqual(failure.exception.status, 409)

    def test_legacy_deleted_cards_are_preserved_without_collection(self):
        self.card("deleted")
        with self.store.connect() as connection:
            project = self.store._load(connection, self.project_id)
            node = next(node for node in project["nodes"] if node["id"] == "deleted")
            node["deleted"] = True
            connection.execute("UPDATE projects SET document = ? WHERE id = ?", (json.dumps(project), self.project_id))
        before = self.store.get_node(self.project_id, "deleted")
        result = self.grow()
        self.assertEqual(self.store.get_node(self.project_id, "deleted"), before)
        self.assertNotIn("deleted", result["event"]["payload"]["node_ids"])

    def test_membership_and_collection_history_survive_snapshot_and_restart(self):
        self.card("inside")
        result = self.grow()
        reopened = Store(self.temporary.name)
        self.assertEqual(reopened.get_project(self.project_id), result["project"])
        imported = import_project(self.store, export_project(self.store, self.project_id))["project"]
        self.assertEqual(imported["nodes"], result["project"]["nodes"])
        self.assertEqual(imported["groups"], result["project"]["groups"])
        event = next(event for event in imported["events"] if event["kind"] == "group.update")
        self.assertEqual(event["payload"], result["event"]["payload"])
        contract = api_contract()
        self.assertEqual(contract["version"], VERSION)
        self.assertIn("collect_enclosed", contract["actions"]["group.update"]["fields"])
        self.assertNotIn("collect_enclosed", contract["actions"]["group.create"]["fields"])


if __name__ == "__main__":
    unittest.main()
