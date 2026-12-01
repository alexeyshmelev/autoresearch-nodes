"""Verify adoption preserves project files and protects the local wrapper."""

import argparse
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch


MASTER = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("workspace_entry", MASTER / "autoresearch.py")
ENTRY = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ENTRY)


class BootstrapTests(unittest.TestCase):
    def setUp(self):
        test_root = MASTER / "local" / "tests"
        test_root.mkdir(parents=True, exist_ok=True)
        # Test projects must not inherit the master repository's Git metadata.
        environment = patch.dict(os.environ, {"GIT_CEILING_DIRECTORIES": str(test_root)})
        environment.start()
        self.addCleanup(environment.stop)
        self.directory = tempfile.TemporaryDirectory(prefix="bootstrap-", dir=str(test_root))
        self.root = Path(self.directory.name)
        self.template = self.root / "template"
        self.template.mkdir()
        (self.template / "autoresearch.py").write_text("# Local template fixture\n", encoding="utf-8")
        self.project = self.root / "existing-project"
        self.project.mkdir()
        (self.project / "analysis.py").write_text("answer = 42\n", encoding="utf-8")

    def tearDown(self):
        self.directory.cleanup()

    def initialize(self):
        args = argparse.Namespace(directory=str(self.project), name="Existing investigation",
                                  kind="research", description="Preserve existing work", no_start=True)
        with patch.object(ENTRY, "ROOT", self.template), patch.object(ENTRY, "COPY_ITEMS", ("autoresearch.py",)):
            return ENTRY.initialize_project(args)

    def test_existing_git_project_is_preserved_and_instance_is_ignored(self):
        subprocess.run(["git", "init", str(self.project)], capture_output=True, check=True)
        originals = {"analysis.py": b"answer = 42\n", "config.json": b'{"seed": 42}\n',
                     "README.md": b"# Existing project\n", "src/model.py": b"class Model:\n    pass\n"}
        for name, content in originals.items():
            path = self.project / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        result = self.initialize()
        wrapper = self.project / ".autoresearch"
        ignored = subprocess.run(["git", "-C", str(self.project), "check-ignore", ".autoresearch/autoresearch.py"],
                                 capture_output=True, text=True, check=False)
        self.assertEqual(ignored.returncode, 0)
        self.assertEqual((self.project / "analysis.py").read_text(), "answer = 42\n")
        self.assertFalse((self.project / ".gitignore").exists())
        for name, content in originals.items():
            self.assertEqual((self.project / name).read_bytes(), content)
        metadata = json.loads((wrapper / "local/instance.json").read_text())
        self.assertEqual(metadata["project_id"], result["project_id"])
        self.assertEqual(metadata["project_root"], str(self.project))
        from app.store import Store
        projects = Store(wrapper / "local").list_projects()
        self.assertEqual(len(projects), 1)
        self.assertFalse(projects[0]["demo"])

    def test_future_repository_excludes_wrapper_and_preserves_root_ignore(self):
        (self.project / ".gitignore").write_text("*.pyc\n", encoding="utf-8")
        result = self.initialize()
        self.assertEqual((self.project / ".gitignore").read_text(), "*.pyc\n")
        self.assertEqual(result["git_exclusion"], str(self.project / ".autoresearch/.gitignore"))
        subprocess.run(["git", "init", str(self.project)], capture_output=True, check=True)
        ignored = subprocess.run(["git", "-C", str(self.project), "check-ignore", ".autoresearch/autoresearch.py"],
                                 capture_output=True, text=True, check=False)
        self.assertEqual(ignored.returncode, 0)

    def test_repeat_setup_resumes_without_overwriting_history(self):
        first = self.initialize()
        marker = self.project / ".autoresearch/local/keep.txt"
        marker.write_text("preserve this evidence", encoding="utf-8")
        resumed = self.initialize()
        self.assertEqual(first["project_id"], resumed["project_id"])
        self.assertEqual(resumed["upgrade"]["status"], "resumed")
        self.assertEqual(resumed["upgrade"]["changed_files"], [])
        self.assertEqual(marker.read_text(), "preserve this evidence")

    def test_template_symlink_is_rejected(self):
        entry = self.template / "autoresearch.py"
        entry.unlink()
        entry.symlink_to(self.project / "analysis.py")
        with self.assertRaisesRegex(ValueError, "symbolic links"):
            self.initialize()
        self.assertFalse((self.project / ".autoresearch").exists())

    def test_interrupted_copy_can_be_retried(self):
        with patch.object(ENTRY.shutil, "copy2", side_effect=OSError("Interrupted copy")):
            with self.assertRaisesRegex(OSError, "Interrupted"):
                self.initialize()
        self.assertFalse((self.project / ".autoresearch").exists())
        self.assertEqual(list(self.project.glob(".autoresearch-setup-*")), [])
        self.initialize()
        self.assertTrue((self.project / ".autoresearch/local/instance.json").is_file())

    def test_git_exclusion_escapes_literal_glob_characters(self):
        subprocess.run(["git", "init", str(self.project)], capture_output=True, check=True)
        self.project = self.project / "analysis [draft]"
        self.project.mkdir()
        self.initialize()
        ignored = subprocess.run(["git", "-C", str(self.project), "check-ignore", ".autoresearch/autoresearch.py"],
                                 capture_output=True, text=True, check=False)
        self.assertEqual(ignored.returncode, 0)

    def test_agent_url_stays_on_loopback(self):
        self.assertEqual(ENTRY.local_url("http://127.0.0.1:8765/"), "http://127.0.0.1:8765")
        for url in ("https://example.com", "http://127.0.0.1.example.com", "http://name:secret@localhost",
                    "http://localhost/path", "file:///tmp/example"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                ENTRY.local_url(url)


if __name__ == "__main__":
    unittest.main()
