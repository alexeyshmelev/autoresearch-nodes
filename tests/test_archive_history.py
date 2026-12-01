"""Streaming history snapshots retain audit records and reject partial imports."""

import copy
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from app import archives
from app.store import APIError, Store


class HistoryArchiveTests(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).resolve().parents[1] / "local" / "revision7"
        root.mkdir(parents=True, exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(prefix="archive-", dir=root)
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.store = Store(self.root / "runtime")
        self.project = self.store.create_project("Preserved history")
        self.pid = self.project["id"]
        self.node_id = self.project["nodes"][0]["id"]

    def seed(self):
        upload = self.store.add_attachment(self.pid, "owner.txt", b"Original owner evidence", "text/plain", self.node_id)
        comment = self.store.apply_action(self.pid, "comment.add", {"node_id": self.node_id, "body": "Use the measured result"}, "user")["event"]
        self.store.apply_action(self.pid, "event.ack", {"ids": [comment["id"]], "status": "acted",
                              "response": "Linked [the verified comparison](%s)" % upload["attachment"]["url"]}, "agent")
        with self.store.connect() as connection:
            for index in range(12):
                self.store._event(connection, self.pid, self.node_id, "node.update", "agent", "Recorded comparison %d" % index,
                                  {"node_ids": [self.node_id], "data": {"body": "Measured detail. " * 600},
                                   "source": upload["attachment"]["url"], "source_event_id": comment["id"],
                                   "previous": {"body": "Earlier measurement. " * 600}})
        return upload["attachment"], comment

    def export_v2(self):
        path = self.root / "history.zip"
        with patch.object(archives, "V1_HISTORY_THRESHOLD", 1), patch.object(archives, "HISTORY_CHUNK_TARGET", 5000):
            archives.export_project(self.store, self.pid, destination=path)
        return path

    def rewrite_archive(self, path, change):
        with zipfile.ZipFile(path) as archive:
            entries = {name: archive.read(name) for name in archive.namelist()}
        manifest = json.loads(entries["manifest.json"])
        change(entries, manifest)
        entries["manifest.json"] = json.dumps(manifest).encode()
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name, content in entries.items():
                archive.writestr(name, content)
        return output.getvalue()

    def test_small_exports_remain_version_one_and_legacy_return_shape(self):
        result = archives.export_project(self.store, self.pid)
        with zipfile.ZipFile(io.BytesIO(result)) as archive:
            self.assertEqual(json.loads(archive.read("manifest.json"))["version"], 1)
        restored = archives.import_project(self.store, result)
        self.assertIn("project", restored)
        self.assertEqual(restored["project"]["nodes"][0]["title"], "Preserved history")
        invalid = self.rewrite_archive(io.BytesIO(result), lambda entries, manifest: manifest.pop("events"))
        with self.assertRaisesRegex(APIError, "history array"):
            archives.import_project(self.store, invalid, receipt_only=True)

    def test_version_two_streams_history_beyond_manifest_limit_and_remaps_receipts(self):
        attachment, comment = self.seed()
        path = self.export_v2()
        original = sorted(self.store.events(self.pid), key=lambda event: event["id"])
        with zipfile.ZipFile(path) as archive:
            manifest = json.loads(archive.read("manifest.json"))
            self.assertEqual(manifest["version"], 2)
            self.assertNotIn("events", manifest)
            self.assertGreater(len(manifest["history"]), 2)
            self.assertEqual(sum(chunk["count"] for chunk in manifest["history"]), len(original))
            self.assertLess(len(archive.read("manifest.json")), 12000)
            for chunk in manifest["history"]:
                content = archive.read(chunk["path"])
                self.assertEqual(hashlib.sha256(content).hexdigest(), chunk["sha256"])
        with patch.object(archives, "MAX_MANIFEST", 12000), patch.object(self.store, "get_project", side_effect=AssertionError("Compact import must not serialize graph")):
            receipt = archives.import_project(self.store, path, receipt_only=True)
        self.assertEqual(receipt["event_count"], len(original))
        copied = self.store.get_project(receipt["project_id"])
        restored = sorted(self.store.events(copied["id"]), key=lambda event: event["id"])
        new_attachment = copied["nodes"][0]["attachments"][0]
        self.assertEqual(self.store.attachment(copied["id"], new_attachment["id"])["path"].read_bytes(), b"Original owner evidence")
        mapping = {old["id"]: new["id"] for old, new in zip(original, restored)}
        for old, new in zip(original, restored):
            for field in ("kind", "actor", "summary", "created_at", "read_at", "acted_at"):
                self.assertEqual(new[field], old[field])
            self.assertEqual(new["response"], old["response"].replace(attachment["url"], new_attachment["url"]) if old["response"] else old["response"])
            if old["kind"] == "event.ack":
                self.assertEqual(new["payload"]["ids"], [mapping[comment["id"]]])
            if old["payload"].get("source"):
                self.assertEqual(new["payload"]["source"], new_attachment["url"])
                self.assertEqual(new["payload"]["source_event_id"], old["payload"]["source_event_id"])
                self.assertEqual(new["payload"]["data"], old["payload"]["data"])
                self.assertEqual(new["payload"]["previous"], old["payload"]["previous"])
        self.assertEqual(copied["nodes"][0]["comments"][0]["event_id"], mapping[comment["id"]])

    def test_corrupt_late_chunk_rolls_back_every_event_project_and_staged_attachment(self):
        self.seed()
        path = self.export_v2()
        before = self.store.list_projects()
        files = sorted(self.store.attachments_dir.iterdir())
        def corrupt(entries, manifest):
            manifest["history"][-1]["sha256"] = "0" * 64
        with self.assertRaisesRegex(APIError, "digest"):
            archives.import_project(self.store, self.rewrite_archive(path, corrupt), receipt_only=True)
        self.assertEqual(self.store.list_projects(), before)
        self.assertEqual(sorted(self.store.attachments_dir.iterdir()), files)
        self.assertFalse(list(self.store.runtime_dir.glob("snapshot-import-*")))
        with self.store.connect() as connection:
            self.assertEqual(connection.execute("SELECT COUNT(DISTINCT project_id) FROM events").fetchone()[0], 1)

    def test_chunk_order_count_references_and_traversal_are_validated(self):
        self.seed()
        path = self.export_v2()
        def reorder(entries, manifest):
            manifest["history"].reverse()
        def count(entries, manifest):
            manifest["history"][0]["count"] += 1
        def missing_reference(entries, manifest):
            chunk = manifest["history"][-1]
            events = [json.loads(line) for line in entries[chunk["path"]].splitlines()]
            events[-1]["payload"]["data"]["image_url"] = "/files/missing/blob"
            content = b"".join(json.dumps(event).encode() + b"\n" for event in events)
            entries[chunk["path"]] = content
            chunk.update(size=len(content), sha256=hashlib.sha256(content).hexdigest())
        def traverse(entries, manifest):
            chunk = manifest["history"][0]
            entries["history/../escape.jsonl"] = entries.pop(chunk["path"])
            chunk["path"] = "history/../escape.jsonl"
        for mutation in (reorder, count, missing_reference, traverse):
            with self.subTest(mutation=mutation.__name__), self.assertRaises(APIError):
                archives.import_project(self.store, self.rewrite_archive(path, mutation), receipt_only=True)
            self.assertEqual(len(self.store.list_projects()), 1)

    def test_snapshot_supports_more_than_ten_thousand_edges_without_losing_history(self):
        with self.store.connect() as connection:
            project = self.store._load(connection, self.pid)
            other = copy.deepcopy(project["nodes"][0])
            other.update(id="destination", number=2)
            project["nodes"].append(other)
            project["edges"] = [{"id": "edge-%d" % i, "source": self.node_id, "target": "destination", "relation": "input", "label": "uses"} for i in range(10020)]
            self.store._save(connection, project)
        restored = archives.import_project(self.store, archives.export_project(self.store, self.pid), receipt_only=True)
        self.assertEqual(len(self.store.get_project(restored["project_id"])["edges"]), 10020)

    def test_event_limit_rejects_before_decoding_history_and_chunk_lines_are_bounded(self):
        self.seed()
        with patch.object(archives, "MAX_EVENT", 1000), patch.object(archives, "MAX_MANIFEST", 12000), patch.object(self.store, "_event_dict", side_effect=AssertionError("Oversize event must fail before decode")):
            with self.assertRaises(APIError) as error:
                archives.export_project(self.store, self.pid)
        self.assertEqual(error.exception.status, 413)
        path = self.export_v2()
        with patch.object(archives, "MAX_EVENT", 1000), self.assertRaises(APIError):
            archives.import_project(self.store, path, receipt_only=True)
        self.assertEqual(len(self.store.list_projects()), 1)

    def test_single_legacy_large_record_keeps_version_one_manifest_allowance(self):
        self.seed()
        with patch.object(archives, "MAX_EVENT", 1000), patch.object(archives, "V1_HISTORY_THRESHOLD", 1):
            result = archives.export_project(self.store, self.pid)
            with zipfile.ZipFile(io.BytesIO(result)) as archive:
                self.assertEqual(json.loads(archive.read("manifest.json"))["version"], 1)
            restored = archives.import_project(self.store, result, receipt_only=True)
        self.assertEqual(restored["event_count"], len(self.store.events(self.pid)))

    def test_event_reference_rewrite_preserves_scientific_ids_in_v1_and_v2(self):
        attachment, comment = self.seed()
        sample = {"ids": comment["id"], "event_id": comment["id"], "source_event_id": comment["id"], "preview_event_id": comment["id"],
                  "attachment_identifier": attachment["id"], "project_identifier": self.pid,
                  "external_path": "/files/datasets/measurements.csv"}
        table = {"columns": [{"key": key, "label": key} for key in sample], "rows": [sample]}
        self.store.apply_action(self.pid, "node.update", {"id": self.node_id, "table": table}, "agent", receipt_only=True)
        with self.store.connect() as connection:
            project = self.store._load(connection, self.pid)
            node = project["nodes"][0]
            node["comprehension"] = {"answer": "Unsure", "event_id": comment["id"]}
            node["guidance_rules"] = [{"key": "explain", "event_id": comment["id"], "instruction": "Trace the inputs."}]
            node["attachments"][0]["preview_event_id"] = comment["id"]
            node["paths"] = ["/files/datasets/measurements.csv", {"label": "Dataset", "path": "/demo/data/samples.bin"}]
            node["body"] = "Artifact " + attachment["url"] + " belongs to study " + self.pid
            self.store._save(connection, project)
            self.store._event(connection, self.pid, self.node_id, "node.update", "agent", "Scientific metadata",
                              {"node_ids": [self.node_id], "data": {"table": table, "configuration": {**sample, "ids": [comment["id"]]}},
                               "previous": copy.deepcopy(node)})
        for version in (1, 2):
            with self.subTest(version=version), patch.object(archives, "V1_HISTORY_THRESHOLD", 10**9 if version == 1 else 1):
                receipt = archives.import_project(self.store, archives.export_project(self.store, self.pid), receipt_only=True)
                copied = self.store.get_project(receipt["project_id"])
                node = copied["nodes"][0]
                mapped = node["comments"][0]["event_id"]
                self.assertNotEqual(mapped, comment["id"])
                self.assertEqual(node["table"]["rows"][0], sample)
                self.assertEqual(node["paths"], ["/files/datasets/measurements.csv", {"label": "Dataset", "path": "/demo/data/samples.bin"}])
                self.assertIn(node["attachments"][0]["url"], node["body"])
                self.assertIn(self.pid, node["body"])
                self.assertEqual(node["comprehension"]["event_id"], mapped)
                self.assertEqual(node["guidance_rules"][0]["event_id"], mapped)
                self.assertEqual(node["attachments"][0]["preview_event_id"], mapped)
                audit = next(event for event in self.store.events(copied["id"]) if event["summary"] == "Scientific metadata")
                self.assertEqual(audit["payload"]["data"]["table"]["rows"][0], sample)
                self.assertEqual(audit["payload"]["data"]["configuration"], {**sample, "ids": [comment["id"]]})
                self.assertEqual(audit["payload"]["previous"]["comprehension"]["event_id"], mapped)

    def test_markdown_table_evidence_is_bundled_and_relocated_without_plain_text_rewrite(self):
        web = self.root / "web"
        (web / "demo-assets").mkdir(parents=True)
        (web / "demo-assets/measurement.png").write_bytes(b"measured figure fixture")
        source = "/demo-assets/measurement.png"
        table = {"columns": [{"key": "explanation", "label": "Evidence", "kind": "markdown"},
                              {"key": "literal", "label": "Literal", "kind": "text"}],
                 "rows": [{"explanation": "![Measured evidence](%s)" % source, "literal": source}]}
        self.store.apply_action(self.pid, "node.update", {"id": self.node_id, "table": table}, "agent", receipt_only=True)
        for version in (1, 2):
            with self.subTest(version=version), patch.object(archives, "V1_HISTORY_THRESHOLD", 10**9 if version == 1 else 1):
                receipt = archives.import_project(self.store, archives.export_project(self.store, self.pid, web_dir=web), receipt_only=True)
                row = self.store.get_node(receipt["project_id"], self.node_id)["table"]["rows"][0]
                self.assertIn("/files/" + receipt["project_id"] + "/", row["explanation"])
                self.assertEqual(row["literal"], source)
                with self.store.connect() as connection:
                    attachment_id = connection.execute("SELECT id FROM attachments WHERE project_id = ?", (receipt["project_id"],)).fetchone()[0]
                self.assertEqual(self.store.attachment(receipt["project_id"], attachment_id)["path"].read_bytes(), b"measured figure fixture")


if __name__ == "__main__":
    unittest.main()
