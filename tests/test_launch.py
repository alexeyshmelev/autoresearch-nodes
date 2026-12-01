"""Launch regressions for resuming a workspace and keeping API traffic local."""

from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from app.store import Store
from app.demo import build_projects


MASTER = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("launch_entry", MASTER / "autoresearch.py")
ENTRY = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ENTRY)


class LaunchTests(unittest.TestCase):
    def setUp(self):
        test_root = MASTER / "local" / "tests"
        test_root.mkdir(parents=True, exist_ok=True)
        self.directory = tempfile.TemporaryDirectory(prefix="launch-", dir=str(test_root))
        self.runtime = Path(self.directory.name)
        self.processes = []
        popen = ENTRY.subprocess.Popen

        def retain_process(*args, **kwargs):
            process = popen(*args, **kwargs)
            self.processes.append(process)
            return process

        self.process_patch = patch.object(ENTRY.subprocess, "Popen", side_effect=retain_process)
        self.process_patch.start()

    def tearDown(self):
        try:
            ENTRY.stop_server(self.runtime)
            for process in self.processes:
                process.wait(timeout=5)
        finally:
            self.process_patch.stop()
            self.directory.cleanup()

    def start(self, demo=False):
        record = ENTRY.start_server(self.runtime, demo=demo)
        return record

    def test_existing_server_can_enable_demos_and_preserve_project_data(self):
        store = Store(self.runtime)
        original = store.create_project("Existing local investigation")
        first = self.start()
        self.assertEqual(len(ENTRY.request(first["url"], "/api/projects")["projects"]), 1)

        resumed = self.start(demo=True)

        self.assertEqual(first["pid"], resumed["pid"])
        self.assertEqual(first["url"], resumed["url"])
        projects = ENTRY.request(resumed["url"], "/api/projects")["projects"]
        self.assertEqual({project["id"] for project in projects},
                         {original["id"]} | {project["id"] for project in build_projects()})
        restored = ENTRY.request(resumed["url"], "/api/projects/" + original["id"])
        self.assertEqual(restored["name"], "Existing local investigation")
        self.assertFalse(restored["demo"])

    def test_concurrent_launches_resume_one_server(self):
        with ThreadPoolExecutor(max_workers=3) as workers:
            records = list(workers.map(lambda unused: self.start(), range(3)))
        self.assertEqual(len({record["pid"] for record in records}), 1)
        self.assertEqual(len({record["url"] for record in records}), 1)
        self.assertEqual(ENTRY.running_server(self.runtime)["pid"], records[0]["pid"])

    def test_pid_mismatch_does_not_claim_an_existing_server(self):
        record = self.start()
        health = ENTRY.request(record["url"], "/api/health")
        health["pid"] += 1
        with patch.object(ENTRY, "request", return_value=health):
            self.assertIsNone(ENTRY.running_server(self.runtime))


class RedirectTests(unittest.TestCase):
    def test_redirect_is_rejected_before_following_its_destination(self):
        reached_paths = []

        class RedirectHandler(BaseHTTPRequestHandler):
            def do_GET(self):
                reached_paths.append(self.path)
                self.send_response(302)
                self.send_header("Location", "/redirect-destination")
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), RedirectHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base_url = "http://127.0.0.1:%d" % server.server_port
            with self.assertRaisesRegex(ValueError, "Redirects are blocked"):
                ENTRY.request(base_url, "/api/projects")
            self.assertEqual(reached_paths, ["/api/projects"])
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == "__main__":
    unittest.main()
