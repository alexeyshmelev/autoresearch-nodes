"""Measured storage scopes, bounded background scans and local pipeline information."""

from functools import partial
import http.client
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from app import VERSION
from app.archives import export_project, import_project
from app.resources import DirectoryUsageMonitor, LocalResourceMonitor, scan_directory_usage, workspace_root
from app.server import DashboardHandler, LocalHTTPServer
from app.store import APIError, Store


TEST_ROOT = Path(__file__).resolve().parents[1] / "local" / "revision6"


class StorageObservationTests(unittest.TestCase):
    def setUp(self):
        TEST_ROOT.mkdir(parents=True, exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(prefix="backend-", dir=TEST_ROOT)
        self.root = Path(self.temporary.name)

    def tearDown(self):
        self.temporary.cleanup()

    def test_project_scope_uses_installed_metadata_and_master_fallback(self):
        application = self.root / "template"
        runtime = self.root / "runtime"
        project = self.root / "working-project"
        for path in (application, runtime, project):
            path.mkdir()
        self.assertEqual(workspace_root(application, runtime), application)
        (runtime / "instance.json").write_text(json.dumps({"project_root": str(project)}))
        self.assertEqual(workspace_root(application, runtime), project)
        monitor = LocalResourceMonitor(application, runtime)
        self.assertEqual(monitor.project_root, project)
        for invalid in ({"project_root": "relative"}, {"project_root": str(self.root / "missing")}, [], None):
            (runtime / "instance.json").write_text(json.dumps(invalid))
            self.assertEqual(workspace_root(application, runtime), application)

    def test_scan_counts_allocated_blocks_and_hidden_files_without_following_links(self):
        project = self.root / "project"
        project.mkdir()
        private = self.root / "outside"
        private.mkdir()
        (private / "outside.bin").write_bytes(b"outside" * 1000)
        hidden = project / ".autoresearch"
        hidden.mkdir()
        evidence = hidden / "evidence.bin"
        evidence.write_bytes(b"measured evidence")
        source = project / "source.py"
        source.write_text("answer = 42\n")
        os.link(source, project / "source-hardlink.py")
        (project / "directory-link").symlink_to(private, target_is_directory=True)
        (project / "file-link").symlink_to(private / "outside.bin")
        result = scan_directory_usage(project)
        self.assertEqual(result["status"], "ready")
        self.assertEqual(result["allocated_bytes"], sum(path.stat().st_blocks * 512 for path in (project, hidden, evidence, source)))
        self.assertEqual(result["logical_bytes"], evidence.stat().st_size + source.stat().st_size)
        self.assertEqual(result["excluded_count"], 2)
        self.assertEqual(set(result["excluded_paths"]), {"directory-link", "file-link"})
        self.assertIsNotNone(result["observed_at"])
        self.assertIn("hidden files", result["scope"])
        self.assertEqual(scan_directory_usage(project / "directory-link")["status"], "unavailable")

    def test_budget_exhaustion_returns_explicit_partial_measurement(self):
        for index in range(5):
            (self.root / (str(index) + ".txt")).write_text("evidence")
        result = scan_directory_usage(self.root, max_entries=1)
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["scanned_entries"], 1)
        self.assertIn("lower bound", " ".join(result["limitations"]))
        self.assertLess(result["logical_bytes"], 5 * len("evidence"))
        missing = scan_directory_usage(self.root / "missing")
        self.assertEqual(missing["status"], "unavailable")
        self.assertIsNone(missing["allocated_bytes"])

    def test_background_scan_is_single_cached_and_retains_last_result_on_refresh(self):
        monitor = DirectoryUsageMonitor(self.root)
        entered, release = threading.Event(), threading.Event()
        scans = []

        def scan(path):
            scans.append(path)
            entered.set()
            release.wait(3)
            return {"path": str(path), "status": "ready", "allocated_bytes": 100 * len(scans), "observed_at": "2026-11-06T17:00:00Z"}

        with patch("app.resources.scan_directory_usage", side_effect=scan):
            try:
                first = monitor.sample()
                self.assertTrue(entered.wait(1))
                self.assertEqual(first["status"], "scanning")
                self.assertIsNone(first["allocated_bytes"])
                for _ in range(5):
                    self.assertTrue(monitor.sample()["scan_in_progress"])
                self.assertEqual(len(scans), 1)
                release.set()
                monitor.worker.join(2)
                cached = monitor.sample()
                self.assertEqual(cached["allocated_bytes"], 100)
                self.assertFalse(cached["scan_in_progress"])
                self.assertEqual(len(scans), 1)
                release.clear()
                entered.clear()
                monitor.last_scan -= 61
                refreshing = monitor.sample()
                self.assertTrue(entered.wait(1))
                self.assertEqual(refreshing["allocated_bytes"], 100)
                self.assertTrue(refreshing["scan_in_progress"])
                self.assertEqual(len(scans), 2)
            finally:
                release.set()
                monitor.worker.join(2)

    def test_remote_storage_contract_validates_and_survives_snapshot(self):
        store = Store(self.root / "runtime")
        project_id = store.create_project("Remote observations")["id"]
        disk = {"path": "/scratch", "scope": "Scratch filesystem", "observed_at": "2026-11-06T17:00:00Z",
                "total_bytes": 1000, "used_bytes": 400, "free_bytes": 600}
        repository = {"path": "/scratch/project", "scope": "Current project directory", "observed_at": "2026-11-06T17:00:00Z",
                      "allocated_bytes": 200, "logical_bytes": 150, "status": "partial", "limitations": ["Bounded scan"]}
        result = store.apply_action(project_id, "resource.upsert", {"id": "remote", "name": "Compute host", "disk": disk, "repository": repository}, "agent")
        before = result["project"]
        for invalid in ({**disk, "total_bytes": -1}, {**disk, "used_bytes": True}, {**disk, "free_bytes": 1001},
                        {**disk, "used_bytes": 1.5}, {**disk, "observed_at": None}, {**disk, "unrecognized": 1},
                        {"total_bytes": 1000}, {**disk, "path": ""}):
            with self.subTest(invalid=invalid), self.assertRaises(APIError):
                store.apply_action(project_id, "resource.upsert", {"id": "remote", "disk": invalid}, "agent")
            self.assertEqual(store.get_project(project_id), before)
        imported = import_project(store, export_project(store, project_id))["project"]
        self.assertEqual(imported["resources"], before["resources"])
        store.apply_action(project_id, "resource.upsert", {"id": "unknown", "disk": {
            "path": "/unknown", "scope": "Unavailable filesystem", "observed_at": None,
            "total_bytes": None, "used_bytes": None, "free_bytes": None}}, "agent")

    def test_info_is_read_only_and_resource_scan_does_not_block_http(self):
        application = self.root / "application"
        web = application / "web"
        web.mkdir(parents=True)
        skill = application / "skills" / "example"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text("---\nname: example\ndescription: Example\n---\n# Example\n")
        project = self.root / "project"
        project.mkdir()
        store = Store(self.root / "runtime")
        project_id = store.create_project("Read-only information")["id"]
        (store.runtime_dir / "instance.json").write_text(json.dumps({"project_root": str(project)}))
        before = store.get_project(project_id)
        server = LocalHTTPServer(("127.0.0.1", 0), partial(DashboardHandler, store=store, web_dir=web))
        server_thread = threading.Thread(target=server.serve_forever, daemon=True)
        server_thread.start()
        client = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=1)
        release = threading.Event()

        def scan(path):
            release.wait(3)
            return {"path": str(path), "status": "ready", "allocated_bytes": 20, "observed_at": "2026-11-06T17:00:00Z"}

        try:
            client.request("GET", "/api/info")
            response = client.getresponse()
            self.assertEqual(response.status, 200)
            info = json.loads(response.read())
            self.assertEqual(info["version"], VERSION)
            self.assertEqual(info["backend"]["database"], "SQLite")
            self.assertEqual(info["backend"]["http"], "Python standard library HTTP server")
            self.assertEqual(info["skill_count"], 1)
            self.assertEqual(info["paths"]["project_root"], str(project))
            self.assertTrue(info["local_only"])
            self.assertIsNone(server.resource_monitor)
            with patch("app.resources.scan_directory_usage", side_effect=scan), \
                    patch.object(LocalResourceMonitor, "_memory", return_value=(1000, 500, "Test scope")), \
                    patch.object(LocalResourceMonitor, "_resident_memory", return_value=100), \
                    patch.object(LocalResourceMonitor, "_cpu_ticks", return_value=(None, None)):
                client.request("GET", "/api/resources/local")
                response = client.getresponse()
                self.assertEqual(response.status, 200)
                data = json.loads(response.read())
                self.assertEqual(data["repository"]["status"], "scanning")
                self.assertTrue(data["repository"]["scan_in_progress"])
                self.assertEqual(data["repository"]["path"], str(project))
                self.assertGreater(data["machine"]["disk"]["total_bytes"], 0)
                self.assertEqual(data["machine"]["disk"]["path"], str(project))
                release.set()
                server.resource_monitor.directory_usage.worker.join(2)
            self.assertEqual(store.get_project(project_id), before)
        finally:
            release.set()
            if server.resource_monitor and server.resource_monitor.directory_usage.worker:
                server.resource_monitor.directory_usage.worker.join(2)
            client.close()
            server.shutdown()
            server.server_close()
            server_thread.join(2)


if __name__ == "__main__":
    unittest.main()
