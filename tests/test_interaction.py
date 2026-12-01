"""Check edition feedback, conversation receipts and separate preference memory."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from app.archives import export_project, import_project
from app.guidance import read_memory, write_rule
from app.interaction import inbox, mark_inbox_read
from app.store import APIError, Store, timestamp
from app.workflow import get_event


class InteractionTests(unittest.TestCase):
    def setUp(self):
        fixtures = Path(__file__).resolve().parents[1] / "local" / "tests"
        fixtures.mkdir(parents=True, exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(dir=fixtures)
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.store = Store(self.root / ".autoresearch" / "local")
        project = self.store.create_project("Research")
        self.pid = project["id"]
        self.node_id = project["nodes"][0]["id"]
        (self.store.runtime_dir / "instance.json").write_text(
            json.dumps({"project_id": self.pid, "project_root": str(self.root)}), encoding="utf-8"
        )

    def act(self, action, data, actor="agent", expected=None):
        return self.store.apply_action(self.pid, action, data, actor, expected)

    def acknowledge(self, event_id, status):
        self.act("event.ack", {"ids": [event_id], "status": status})

    def test_ratings_reopen_only_after_substantive_edits(self):
        node = self.store.get_node(self.pid, self.node_id)
        rating = {"id": self.node_id, "rating": "dislike"}
        with self.assertRaises(APIError):
            self.act("node.rate", rating, expected=node["revision"])
        record = self.act("node.rate", rating, "user", node["revision"])["event"]
        self.assertIsNone(record["read_at"])
        self.acknowledge(record["id"], "read")
        self.act("node.progress", {"id": self.node_id, "observed_at": timestamp(), "status": "running"})
        self.act("node.update", {"id": self.node_id, "x": 300}, "user")
        self.act("node.update", {"id": self.node_id, "title": node["title"]})
        active = self.store.get_node(self.pid, self.node_id)
        self.assertEqual(active["rating"]["value"], "dislike")
        self.assertTrue(active["rating"]["read_at"])
        self.assertIsNone(active["rating"]["acted_at"])
        self.act("node.update", {"id": self.node_id, "body": "Explain the comparison with a small example."})
        self.acknowledge(record["id"], "acted")
        self.assertTrue(get_event(self.store, self.pid, record["id"])["acted_at"])
        revised = self.store.get_node(self.pid, self.node_id)
        self.assertNotIn("rating", revised)
        self.act("node.rate", {**rating, "rating": "like"}, "user", revised["revision"])

    def test_inbox_and_global_answer_receipts_survive_snapshot_round_trip(self):
        message = self.act("comment.add", {"node_id": self.node_id, "body": "The comparison is ready."})["event"]
        question = self.act("question.create", {"prompt": "Should we verify the comparison?"})
        question_id = question["event"]["entity_id"]
        self.assertEqual(question["project"]["questions"][0]["options"], ["Yes", "No", "Not sure"])
        self.assertEqual(inbox(self.store, self.pid)["unread_count"], 2)
        self.assertEqual(mark_inbox_read(self.store, self.pid, {"ids": [message["id"]]})["unread_count"], 1)
        answer = self.act("question.answer", {"id": question_id, "answer": "Not sure"}, "user")["event"]
        self.assertEqual(inbox(self.store, self.pid)["unread_count"], 0)
        with self.assertRaises(APIError):
            mark_inbox_read(self.store, self.pid, {"ids": [answer["id"]]})
        self.acknowledge(answer["id"], "read")
        self.assertTrue(self.store.get_project(self.pid)["questions"][0]["answer_receipt"]["read_at"])
        self.acknowledge(answer["id"], "acted")
        copy_id = import_project(self.store, export_project(self.store, self.pid))["project"]["id"]
        copied = self.store.get_project(copy_id)["questions"][0]["answer_receipt"]
        event = get_event(self.store, copy_id, copied["event_id"])
        self.assertEqual(event["kind"], "question.answer")
        self.assertTrue(copied["acted_at"])
        self.assertEqual(inbox(self.store, copy_id)["unread_count"], 0)

    def test_working_copy_compaction_preserves_audit_and_unresolved_input(self):
        first = self.act("comment.add", {"node_id": self.node_id, "body": "First message"}, "user")["event"]
        second = self.act("comment.add", {"node_id": self.node_id, "body": "Second message"}, "user")["event"]
        pending = self.act("comment.add", {"node_id": self.node_id, "body": "Still pending"}, "user")["event"]
        with patch("app.interaction.RECENT_MESSAGES", 1):
            self.acknowledge(first["id"], "acted")
            self.acknowledge(second["id"], "acted")
        node = self.store.get_node(self.pid, self.node_id)
        self.assertEqual([message["event_id"] for message in node["comments"]], [second["id"], pending["id"]])
        self.assertEqual(get_event(self.store, self.pid, first["id"])["payload"]["data"]["body"], "First message")

    def test_memory_is_a_bounded_markdown_file_with_event_provenance(self):
        event = self.act("comment.add", {"node_id": self.node_id, "body": "Explain charts in plain words."}, "user")["event"]
        data = {"key": "chart-style", "instruction": "Label the axes in plain words.", "source_event_id": event["id"]}
        rule = write_rule(self.store, self.pid, data)
        memory = read_memory(self.store, self.pid)
        path = self.root / ".autoresearch" / "local" / "interaction-memory.md"
        self.assertEqual(rule["path"], str(path))
        self.assertEqual(path.read_text(encoding="utf-8"), memory["content"])
        self.assertIn(data["instruction"], memory["content"])
        self.assertEqual(memory["max_bytes"], 10_000_000)
        self.assertEqual(len(self.store.get_project(self.pid)["nodes"]), 1)
        copy_id = import_project(self.store, export_project(self.store, self.pid))["project"]["id"]
        self.assertEqual(read_memory(self.store, copy_id)["content"], memory["content"])
        copied_rule = self.store.get_project(copy_id)["interaction_memory"]["guidance_rules"][0]
        self.assertEqual(get_event(self.store, copy_id, copied_rule["event_id"])["kind"], "comment.add")
        with patch("app.guidance.MAX_MEMORY_BYTES", memory["bytes"]):
            with self.assertRaises(APIError):
                write_rule(self.store, self.pid, {**data, "key": "more"})
        self.assertEqual(path.read_text(encoding="utf-8"), memory["content"])


if __name__ == "__main__":
    unittest.main()
