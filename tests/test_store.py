"""Regression coverage for durable collaboration and the loopback API boundary."""

from concurrent.futures import ThreadPoolExecutor
from functools import partial
import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest
from xml.etree import ElementTree

from app.server import DashboardHandler, LocalHTTPServer
from app.store import APIError, Store


TEST_ROOT = Path(__file__).resolve().parents[1] / "local" / "tests"


class StoreTests(unittest.TestCase):
    def setUp(self):
        TEST_ROOT.mkdir(parents=True, exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(dir=TEST_ROOT)
        self.store = Store(self.temporary.name)
        self.project = self.store.create_project("Regression investigation")
        self.project_id = self.project["id"]
        self.node_id = self.project["nodes"][0]["id"]

    def tearDown(self):
        self.temporary.cleanup()

    def test_receipts_apply_to_exact_events_and_survive_reopen(self):
        first = self.store.apply_action(self.project_id, "comment.add", {"node_id": self.node_id, "body": "First request"})
        event_id = first["event"]["id"]
        self.assertEqual(first["project"]["nodes"][0]["comments"][0]["event_id"], event_id)
        self.store.get_project(self.project_id)
        self.assertIsNone(self.store.events(self.project_id)[0]["read_at"])
        self.store.apply_action(self.project_id, "event.ack", {"ids": [event_id], "status": "read"}, "agent")
        second = self.store.apply_action(self.project_id, "comment.add", {"node_id": self.node_id, "body": "A later correction"})
        reopened = Store(self.temporary.name)
        pending_ids = {event["id"] for event in reopened.events(self.project_id, pending=True)}
        self.assertNotIn(event_id, pending_ids)
        self.assertIn(second["event"]["id"], pending_ids)
        comments = reopened.get_project(self.project_id)["nodes"][0]["comments"]
        self.assertIsNotNone(comments[0].get("read_at"))
        self.assertIsNone(comments[1].get("read_at"))
        unresolved_ids = {event["id"] for event in reopened.events(self.project_id, unresolved=True)}
        self.assertIn(event_id, unresolved_ids)
        completed = reopened.apply_action(self.project_id, "event.ack", {"ids": [event_id], "status": "acted"}, "agent")
        duplicate = reopened.apply_action(self.project_id, "event.ack", {"ids": [event_id], "status": "acted"}, "agent")
        self.assertEqual(completed["project"]["revision"], duplicate["project"]["revision"])
        self.assertNotIn(event_id, {event["id"] for event in reopened.events(self.project_id, unresolved=True)})

    def test_unresolved_read_events_outlive_recent_history_window(self):
        initial = self.store.events(self.project_id)[0]
        self.store.apply_action(self.project_id, "event.ack", {"ids": [initial["id"]], "status": "read"}, "agent")
        for index in range(105):
            self.store.apply_action(self.project_id, "node.update", {"id": self.node_id, "body": str(index)}, "agent")
        state = self.store.get_project(self.project_id)
        self.assertIn(initial["id"], {event["id"] for event in state["events"]})

    def test_concurrent_comments_are_preserved_with_atomic_events(self):
        def add_comment(index):
            self.store.apply_action(self.project_id, "comment.add", {"node_id": self.node_id, "body": "Comment %d" % index})
        with ThreadPoolExecutor(max_workers=6) as workers:
            list(workers.map(add_comment, range(18)))
        node = self.store.get_project(self.project_id)["nodes"][0]
        self.assertEqual(len(node["comments"]), 18)
        self.assertEqual(len({item["body"] for item in node["comments"]}), 18)
        self.assertEqual(len(self.store.events(self.project_id, pending=True)), 19)

    def test_stale_edit_and_invalid_coordinates_do_not_change_state(self):
        self.store.apply_action(self.project_id, "node.update", {"id": self.node_id, "title": "First edit"}, "agent", expected_revision=1)
        before = self.store.get_project(self.project_id)
        with self.assertRaises(APIError) as conflict:
            self.store.apply_action(self.project_id, "node.update", {"id": self.node_id, "title": "Stale edit"}, "agent", expected_revision=1)
        self.assertEqual(conflict.exception.status, 409)
        for value in (float("nan"), float("inf"), "bad", True):
            with self.assertRaises(APIError):
                self.store.apply_action(self.project_id, "node.update", {"id": self.node_id, "x": value})
        self.assertEqual(before, self.store.get_project(self.project_id))

    def test_hold_request_does_not_claim_job_stopped(self):
        self.store.apply_action(self.project_id, "node.update", {"id": self.node_id, "status": "running"}, "agent")
        result = self.store.apply_action(self.project_id, "hold.request", {"id": self.node_id})
        node = result["project"]["nodes"][0]
        self.assertEqual(node["status"], "running")
        self.assertTrue(node["hold_requested"])
        with self.assertRaises(APIError):
            self.store.apply_action(self.project_id, "node.update", {"id": self.node_id, "status": "held"})

    def test_navigation_is_quiet_but_layout_is_pending(self):
        previous_count = len(self.store.events(self.project_id, pending=True))
        self.store.apply_action(self.project_id, "project.update", {"viewport": {"x": 40, "zoom": .8}})
        self.assertEqual(len(self.store.events(self.project_id, pending=True)), previous_count)
        self.store.apply_action(self.project_id, "node.update", {"id": self.node_id, "x": 400})
        self.assertEqual(len(self.store.events(self.project_id, pending=True)), previous_count + 1)

    def test_uploads_are_local_attributed_and_safely_named(self):
        result = self.store.add_attachment(self.project_id, "../../sample.html", b"<script>bad()</script>", "text/html", actor="agent")
        attachment = self.store.attachment(self.project_id, result["attachment"]["id"])
        self.assertEqual(attachment["name"], "sample.html")
        self.assertEqual(attachment["mime"], "application/octet-stream")
        self.assertEqual(attachment["path"].parent, self.store.attachments_dir)
        self.assertEqual(result["event"]["actor"], "agent")
        before = list(self.store.attachments_dir.iterdir())
        with self.assertRaises(APIError):
            self.store.add_attachment(self.project_id, "orphan.txt", b"data", node_id="missing")
        self.assertEqual(before, list(self.store.attachments_dir.iterdir()))

    def test_acknowledgment_cannot_cross_projects(self):
        other = self.store.create_project("Other project")
        foreign_id = other["events"][0]["id"]
        with self.assertRaises(APIError):
            self.store.apply_action(self.project_id, "event.ack", {"ids": [foreign_id]}, "agent")
        self.assertIsNone(self.store.events(other["id"])[0]["read_at"])

    def test_common_fields_reject_records_that_cannot_render(self):
        for patch in ({"metrics": {}}, {"fields": "text"}, {"tags": [None]},
                      {"progress": {"current": "one", "total": 3}},
                      {"metrics": [{"label": "Accuracy", "trend": [1, "two"]}]},
                      {"type": []}, {"url": "http://["}):
            with self.assertRaises(APIError):
                self.store.apply_action(self.project_id, "node.update", dict(patch, id=self.node_id), "agent")
        reference = {"name": "Published evidence", "mime": "application/pdf", "url": "https://example.com/evidence.pdf"}
        created = self.store.apply_action(self.project_id, "node.create", {
            "type": "reference", "title": "Imported evidence", "attachments": [reference]
        }, "agent")
        self.assertEqual(created["project"]["nodes"][-1]["attachments"], [reference])

    def test_demo_reset_preserves_uploaded_evidence_and_prior_events(self):
        self.store.ensure_demo_projects()
        project_id = next(item["id"] for item in self.store.list_projects() if item["demo"] and item["kind"] == "research")
        upload = self.store.add_attachment(project_id, "retained.txt", b"Keep this evidence", "text/plain")
        reset = self.store.reset_demo(project_id)
        history_path = Path(reset["history_path"])
        history = json.loads((history_path / "workspace.json").read_text())
        self.assertIn(upload["event"]["id"], {event["id"] for event in history["events"]})
        self.assertEqual((history_path / history["attachments"][0]["storage_name"]).read_bytes(), b"Keep this evidence")
        self.assertTrue(reset["project"]["demo"])

    def test_group_layout_rejects_conflicts_as_a_single_transaction(self):
        group = self.store.apply_action(self.project_id, "group.create", {"id": "group", "title": "Related work"})
        extra = self.store.apply_action(self.project_id, "node.create", {"id": "second", "title": "Second card"})
        first = extra["project"]["nodes"][0]
        patches = {"nodes": [{"id": self.node_id, "x": 400, "y": 200, "expected_revision": first["revision"]},
                             {"id": "second", "x": 800, "y": 200, "expected_revision": 1}],
                   "groups": [{"id": "group", "x": 350, "y": 150, "expected_revision": 1}]}
        self.store.apply_action(self.project_id, "node.update", {"id": "second", "body": "Agent changed this card"}, "agent")
        before = self.store.get_project(self.project_id)
        with self.assertRaises(APIError) as conflict:
            self.store.apply_action(self.project_id, "layout.update", patches)
        self.assertEqual(conflict.exception.status, 409)
        self.assertEqual(before, self.store.get_project(self.project_id))
        patches["nodes"][1]["expected_revision"] = 2
        result = self.store.apply_action(self.project_id, "layout.update", patches)
        self.assertEqual(result["project"]["nodes"][0]["x"], 400)
        self.assertEqual(result["project"]["nodes"][1]["x"], 800)
        self.assertEqual(result["project"]["groups"][0]["x"], 350)
        self.assertEqual(result["project"]["nodes"][1]["body"], "Agent changed this card")
        self.assertEqual(len(result["project"]["events"]), len(before["events"]) + 1)

    def test_resource_and_question_inputs_preserve_renderable_shapes(self):
        for action, data in (("resource.upsert", {"name": "GPU", "gpu": {"free": "<script>", "total": 2}}),
                             ("resource.upsert", {"name": "GPU", "observed_at": "Yesterday"}),
                             ("question.create", {"prompt": "Question?", "options": {"answer": "Yes"}})):
            with self.assertRaises(APIError):
                self.store.apply_action(self.project_id, action, data, "agent")

    def test_group_creation_assigns_members_atomically_and_preserves_prior_membership(self):
        self.store.apply_action(self.project_id, "node.create", {"id": "second", "title": "Second card"})
        self.store.apply_action(self.project_id, "group.create", {
            "id": "original", "title": "Original direction", "members": [{"id": self.node_id, "expected_revision": 1}]
        })
        before = self.store.get_project(self.project_id)
        payload = {"id": "combined", "title": "Combined direction",
                   "members": [{"id": self.node_id, "expected_revision": 2},
                               {"id": "second", "expected_revision": 2, "x": 480, "y": 520}]}
        with self.assertRaises(APIError) as conflict:
            self.store.apply_action(self.project_id, "group.create", payload)
        self.assertEqual(conflict.exception.status, 409)
        self.assertEqual(before, self.store.get_project(self.project_id))
        payload["members"][1]["expected_revision"] = 1
        result = self.store.apply_action(self.project_id, "group.create", payload)
        self.assertEqual([node["group_id"] for node in result["project"]["nodes"]], ["combined", "combined"])
        self.assertEqual([node["revision"] for node in result["project"]["nodes"]], [3, 2])
        self.assertEqual((result["project"]["nodes"][1]["x"], result["project"]["nodes"][1]["y"]), (480, 520))
        self.assertEqual(result["event"]["payload"]["previous"]["members"], [
            {"id": self.node_id, "group_id": "original", "revision": 2},
            {"id": "second", "group_id": None, "revision": 1,
             "x": before["nodes"][1]["x"], "y": before["nodes"][1]["y"]}
        ])
        self.assertNotIn("members", result["project"]["groups"][-1])
        self.assertEqual(len(result["project"]["events"]), len(before["events"]) + 1)

    def test_project_type_change_is_validated_and_recorded_for_the_agent(self):
        before = self.store.get_project(self.project_id)
        for kind in ("unknown", [], None, 1):
            with self.assertRaises(APIError) as invalid:
                self.store.apply_action(self.project_id, "project.update", {"kind": kind})
            self.assertEqual(invalid.exception.status, 400)
        self.assertEqual(before, self.store.get_project(self.project_id))
        result = self.store.apply_action(self.project_id, "project.update", {"kind": "application"})
        self.assertEqual(result["project"]["kind"], "application")
        self.assertEqual(result["project"]["nodes"], before["nodes"])
        self.assertEqual(result["event"]["payload"]["previous"], {"kind": "research"})
        self.assertEqual(result["event"]["actor"], "user")
        self.assertIsNone(result["event"]["read_at"])
        self.assertIn(result["event"]["id"], {event["id"] for event in self.store.events(self.project_id, pending=True)})

    def test_user_contributions_cannot_claim_agent_content_or_execution(self):
        contribution = self.store.apply_action(self.project_id, "node.create", {
            "type": "card", "role": "Question", "title": "Try this direction", "body": "A supervisor suggestion"
        })
        node_id = contribution["event"]["entity_id"]
        for fields in ({"title": "Rewritten title"}, {"body": "Rewritten content"}, {"metrics": []},
                       {"agent_activity": {"state": "responding", "observed_at": "2026-11-06T10:00:00Z"}}):
            with self.assertRaises(APIError) as denied:
                self.store.apply_action(self.project_id, "node.update", {"id": node_id, **fields})
            self.assertEqual(denied.exception.status, 403)
        for fields in ({"metrics": [{"label": "Accuracy", "value": 99}]}, {"progress": {"current": 1, "total": 2}},
                       {"observed_at": "2026-11-06T10:00:00Z"},
                       {"agent_activity": {"state": "responding", "observed_at": "2026-11-06T10:00:00Z"}}):
            with self.assertRaises(APIError) as denied:
                self.store.apply_action(self.project_id, "node.create", {"title": "Claimed execution", **fields})
            self.assertEqual(denied.exception.status, 403)
        result = self.store.apply_action(self.project_id, "node.update", {"id": node_id, "x": 450, "size": "large"})
        self.assertEqual(result["event"]["payload"]["node_ids"], [node_id])
        self.store.apply_action(self.project_id, "comment.add", {"node_id": node_id, "body": "Please revise the title"})
        updated = self.store.apply_action(self.project_id, "node.update", {"id": node_id, "title": "Agent revision"}, "agent")
        self.assertEqual(updated["project"]["nodes"][-1]["title"], "Agent revision")

    def test_card_metadata_is_validated_and_parent_lineage_remains_acyclic(self):
        metadata = {"id": "child", "type": "card", "role": "Fine-tuning checkpoint", "title": "Candidate",
                    "baseline_id": self.node_id, "parent_id": self.node_id, "change_summary": "Changed the learning rate",
                    "observed_at": "2026-11-06T10:00:00Z", "agent_activity": {"state": "responding", "observed_at": "2026-11-06T10:00:00Z"},
                    "links": [{"label": "Reference", "url": "https://example.com/paper"}],
                    "metrics": [{"label": "Accuracy", "value": 81.8, "baseline_value": 79.4, "baseline_label": "Fixed policy"}]}
        result = self.store.apply_action(self.project_id, "node.create", metadata, "agent")
        child = result["project"]["nodes"][-1]
        for fields in ({"baseline_id": "missing"}, {"parent_id": "child"},
                       {"metrics": [{"baseline_value": True}]}, {"metrics": [{"baseline_value": float("inf")}]},
                       {"observed_at": "today"}, {"agent_activity": {"state": "running", "observed_at": "2026-11-06T10:00:00Z"}},
                       {"links": [{"label": "Bad link", "url": "javascript:alert(1)"}]}):
            with self.assertRaises(APIError):
                self.store.apply_action(self.project_id, "node.update", {"id": "child", **fields}, "agent")
        with self.assertRaises(APIError):
            self.store.apply_action(self.project_id, "node.update", {"id": self.node_id, "parent_id": "child"}, "agent")
        self.assertEqual(self.store.get_project(self.project_id)["nodes"][-1], child)
        summary = self.store.apply_action(self.project_id, "node.update", {"id": "child", "change_summary": "Learning rate reduced after the plateau"}, "agent")
        self.assertIn("Learning rate reduced", summary["event"]["summary"])

    def test_edges_validate_relations_and_arbitrary_anchor_positions(self):
        self.store.apply_action(self.project_id, "node.create", {"id": "other", "title": "Other card"})
        edge = {"source": self.node_id, "target": "other", "relation": "ancestry",
                "source_anchor": {"side": "bottom", "offset": .25}, "target_anchor": {"side": "left", "offset": .75}}
        result = self.store.apply_action(self.project_id, "edge.create", edge)
        self.assertEqual(result["project"]["edges"][-1]["source_anchor"], edge["source_anchor"])
        self.assertEqual(result["event"]["payload"]["node_ids"], [self.node_id, "other"])
        for patch in ({"relation": "invalid"}, {"source_anchor": {"side": "middle", "offset": .2}},
                      {"target_anchor": {"side": "top", "offset": 1.2}}, {"target_anchor": {"side": "top", "offset": True}}):
            with self.assertRaises(APIError):
                self.store.apply_action(self.project_id, "edge.create", {**edge, **patch})
        legacy = self.store.apply_action(self.project_id, "edge.create", {"source": "other", "target": self.node_id})
        self.assertEqual(legacy["project"]["edges"][-1]["relation"], "input")

    def test_node_question_answer_and_receipt_stay_attached_to_the_same_card(self):
        created = self.store.apply_action(self.project_id, "question.create", {
            "prompt": "Should we compare the stronger baseline?", "node_id": self.node_id, "options": ["Yes", "Unsure"]
        }, "agent")
        question_id = created["event"]["entity_id"]
        self.assertEqual(created["event"]["payload"]["node_ids"], [self.node_id])
        answered = self.store.apply_action(self.project_id, "question.answer", {"id": question_id, "answer": "Yes"}, expected_revision=1)
        comment = answered["project"]["nodes"][0]["comments"][-1]
        self.assertEqual(comment["question_id"], question_id)
        self.assertEqual(comment["event_id"], answered["event"]["id"])
        with self.assertRaises(APIError) as stale_answer:
            self.store.apply_action(self.project_id, "question.answer", {"id": question_id, "answer": "No"}, expected_revision=1)
        self.assertEqual(stale_answer.exception.status, 409)
        self.assertEqual(self.store.get_project(self.project_id), answered["project"])
        receipt = self.store.apply_action(self.project_id, "event.ack", {"ids": [answered["event"]["id"]], "status": "acted"}, "agent")
        self.assertEqual(receipt["event"]["payload"]["node_ids"], [self.node_id])
        self.assertIsNotNone(receipt["project"]["nodes"][0]["comments"][-1]["acted_at"])

    def test_generic_demo_progress_preserves_comparison_values(self):
        project_id = self.project_id
        with self.store.connect() as connection:
            project = self.store._load(connection, project_id)
            project["demo"] = True
            self.store._save(connection, project)
        self.store.apply_action(project_id, "node.create", {
            "id": "generic-run", "type": "card", "role": "Experiment", "title": "Generic execution", "status": "running",
            "progress": {"current": 2, "total": 10, "label": "steps"},
            "metrics": [{"label": "Score", "value": 3, "trend": [1, 2, 3], "baseline_value": 2.5}]
        }, "agent")
        result = self.store.demo_step(project_id)
        node = next(item for item in result["project"]["nodes"] if item["id"] == "generic-run")
        self.assertGreater(node["progress"]["current"], 2)
        self.assertEqual(node["metrics"][0]["baseline_value"], 2.5)
        self.assertTrue(node["observed_at"])
        self.assertEqual(node["agent_activity"]["state"], "idle")
        self.assertIn(node["id"], result["event"]["payload"]["node_ids"])


class HTTPTests(unittest.TestCase):
    def setUp(self):
        TEST_ROOT.mkdir(parents=True, exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(dir=TEST_ROOT)
        self.directory = Path(self.temporary.name)
        self.web = self.directory / "web"
        self.web.mkdir()
        (self.web / "index.html").write_text("<h1>Local test</h1>")
        (self.directory / "private.txt").write_text("private data")
        self.skills = self.directory / "skills"
        self.skill = self.skills / "example"
        (self.skill / "references").mkdir(parents=True)
        (self.skill / "SKILL.md").write_text("# Example skill\n\nComplete source text.\n", encoding="utf-8")
        (self.skill / "references" / "guide.md").write_text("# Supporting guide\n\nA second file.\n", encoding="utf-8")
        (self.skills / "VALIDATION.md").write_text("Library validation record.\n", encoding="utf-8")
        self.store = Store(self.directory / "runtime")
        self.project = self.store.create_project("HTTP test")
        self.server = LocalHTTPServer(("127.0.0.1", 0), partial(DashboardHandler, store=self.store, web_dir=self.web))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.port = self.server.server_port

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.temporary.cleanup()

    def request(self, path, method="GET", body=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port)
        connection.request(method, path, body=body, headers=headers or {})
        response = connection.getresponse()
        result = response.status, response.read(), dict(response.getheaders())
        connection.close()
        return result

    def test_host_and_origin_checks_prevent_foreign_access(self):
        self.assertEqual(self.request("/api/health")[0], 200)
        self.assertEqual(self.request("/api/health", headers={"Host": "attacker.invalid:%d" % self.port})[0], 403)
        self.assertEqual(self.request("/api/health", headers={"Origin": "https://attacker.invalid"})[0], 403)
        self.assertEqual(self.request("/api/health", headers={"Sec-Fetch-Site": "cross-site"})[0], 403)

    def test_favicon_serves_separate_logo_and_exact_unread_count(self):
        logo = (Path(__file__).resolve().parents[1] / "web" / "favicon.svg").read_bytes()
        (self.web / "favicon.svg").write_bytes(logo)
        self.assertEqual(self.request("/favicon.svg")[:2], (200, logo))
        status, badge, headers = self.request("/favicon.svg?unread=123")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "image/svg+xml")
        original = ElementTree.fromstring(logo)
        counter = ElementTree.fromstring(badge)
        self.assertEqual(counter.find("{*}text").text, "123")
        self.assertEqual(counter.find("{*}rect").attrib, original.find("{*}rect").attrib)
        self.assertIsNone(counter.find(".//{*}path"))
        self.assertEqual(self.request("/favicon.svg?unread=0")[0], 400)

    def test_canvas_sync_sends_changed_records_and_retains_full_history_for_event_reads(self):
        path = "/api/projects/" + self.project["id"]
        status, content, _ = self.request(path + "/sync")
        self.assertEqual(status, 200)
        first = json.loads(content)["project"]
        node = first["nodes"][0]
        published = self.store.apply_action(first["id"], "node.progress", {
            "id": node["id"], "status": "running", "observed_at": "2024-01-01T12:00:00+00:00"}, "agent")
        status, content, _ = self.request(path + "/sync?base=" + str(first["revision"]))
        self.assertEqual(status, 200)
        delta = json.loads(content)
        self.assertEqual(delta["base"], first["revision"])
        self.assertEqual(delta["collections"]["nodes"]["upsert"][0]["status"], "running")
        self.assertNotIn("edges", delta["collections"])
        changed = delta["collections"]["events"]["upsert"][0]
        self.assertNotIn("previous", changed["payload"])
        self.assertIn("previous", published["event"]["payload"])
        self.assertIn("project", json.loads(self.request(path + "/sync?base=0")[1]))

    def test_traversal_and_script_uploads_are_contained(self):
        self.assertEqual(self.request("/%2e%2e/private.txt")[0], 403)
        path = "/api/projects/%s/attachments?filename=figure.svg" % self.project["id"]
        status, content, _ = self.request(path, "POST", b"<svg onload='alert(1)'/>", {"Content-Type": "image/svg+xml"})
        self.assertEqual(status, 201)
        url = json.loads(content)["attachment"]["url"]
        status, _, headers = self.request(url)
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "application/octet-stream")
        self.assertTrue(headers["Content-Disposition"].startswith("attachment"))
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")

    def test_invalid_json_fails_without_a_partial_mutation(self):
        path = "/api/projects/%s/actions" % self.project["id"]
        body = '{"action":"node.update","data":{"x":NaN}}'
        self.assertEqual(self.request(path, "POST", body, {"Content-Type": "application/json"})[0], 400)
        self.assertEqual(self.store.get_project(self.project["id"])["revision"], self.project["revision"])

    def test_skills_api_lists_and_reads_the_complete_local_text_library(self):
        status, body, _ = self.request("/api/skills")
        self.assertEqual(status, 200)
        library = json.loads(body)
        self.assertEqual(library["root"], "skills")
        self.assertEqual(len(library["skills"]), 1)
        self.assertEqual(library["skills"][0]["name"], "example")
        self.assertEqual(library["skills"][0]["entrypoint"], "skills/example/SKILL.md")
        self.assertEqual(library["skills"][0]["description"], "Complete source text.")
        self.assertIn("skills/VALIDATION.md", {entry["path"] for entry in library["entries"]})
        for path, content in (("skills%2Fexample%2FSKILL.md", "# Example skill\n\nComplete source text.\n"),
                              ("example%2Freferences%2Fguide.md", "# Supporting guide\n\nA second file.\n"),
                              ("skills%2FVALIDATION.md", "Library validation record.\n")):
            status, body, _ = self.request("/api/skills/file?path=" + path)
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(body)["content"], content)

    def test_skills_api_refuses_traversal_hidden_files_and_symlink_escape(self):
        (self.skill / "outside.md").symlink_to(self.directory / "private.txt")
        (self.skill / "outside-directory").symlink_to(self.directory, target_is_directory=True)
        (self.skill / ".hidden.md").write_text("private library metadata")
        for path in ("..%2Fprivate.txt", "%2Fetc%2Fpasswd", "example%2Foutside.md",
                     "example%2Foutside-directory%2Fprivate.txt", "example%2F.hidden.md",
                     "skills%2Fexample%2F..%2F..%2Fprivate.txt"):
            self.assertEqual(self.request("/api/skills/file?path=" + path)[0], 403)
        status, body, _ = self.request("/api/skills")
        self.assertEqual(status, 200)
        self.assertNotIn("outside", body.decode())
        self.assertNotIn("hidden", body.decode())
        self.assertEqual(self.request("/api/skills/file?path=example%2FSKILL.md%2Fchild")[0], 404)
        self.assertEqual(self.request("/api/skills/file?path=example%2FSKILL.md", "POST", "{}", {"Content-Type": "application/json"})[0], 404)


if __name__ == "__main__":
    unittest.main()
