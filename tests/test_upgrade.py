"""Framework upgrades preserve research state, preferences and local additions."""

import argparse
import importlib.util
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from app import upgrade
from app.store import Store


ROOT = Path(__file__).resolve().parents[1]
ITEMS = ("autoresearch.py", "AGENTS.md", "README.md", "app", "web", "skills")

ENTRY_SPEC = importlib.util.spec_from_file_location("upgrade_entry", ROOT / "autoresearch.py")
ENTRY = importlib.util.module_from_spec(ENTRY_SPEC)
ENTRY_SPEC.loader.exec_module(ENTRY)


class UpgradeTests(unittest.TestCase):
    def setUp(self):
        test_root = ROOT / "local" / "tests"
        test_root.mkdir(parents=True, exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(prefix="upgrade-", dir=test_root)
        self.root = Path(self.temporary.name)
        self.source = self.root / "master"
        self.destination = self.root / "project" / ".autoresearch"
        self.source.mkdir()
        files = {"autoresearch.py": "# Plaintext entry\n", "app/__init__.py": 'VERSION = "0.6"\n',
                 "app/engine.py": "value = 1\n", "web/app.js": "const value = 1;\n",
                 "skills/research/SKILL.md": "General investigation guidance.\n",
                 "AGENTS.md": "Local instructions.\n", "README.md": "Local framework.\n"}
        for name, value in files.items():
            path = self.source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(value)
        shutil.copytree(self.source, self.destination)
        self.runtime = self.destination / "local"
        self.store = Store(self.runtime)
        self.project = self.store.create_project("Preserved research")
        self.store.apply_action(self.project["id"], "node.create", {"id": "kept", "title": "Measured run",
                                "status": "running", "body": "Do not relaunch the existing job."}, actor="agent")
        self.store.apply_action(self.project["id"], "comment.add", {"node_id": "kept", "body": "Preserve my guidance"}, actor="user")
        self.store.apply_action(self.project["id"], "adoption.ready", {"summary": "Evidence recovered"}, actor="agent")
        self.store.apply_action(self.project["id"], "project.update", {"settings": {"codebase_optimization_enabled": True}}, actor="user")
        upgrade.write_json(self.runtime / "instance.json", {"project_id": self.project["id"],
                           "project_root": str(self.destination.parent), "template_source": str(self.source), "local_only": True})
        upgrade.record_install(self.destination, ITEMS)
        (self.runtime / "job.log").write_text("Existing execution history\n")
        (self.runtime / "attachments").mkdir(exist_ok=True)
        (self.runtime / "attachments" / "figure.png").write_bytes(b"preserved fixture attachment")
        (self.destination.parent / "analysis.py").write_text("research_code = True\n")
        self.before_database = self.database_dump()
        self.active = None
        self.stopped = []

    def tearDown(self):
        self.temporary.cleanup()

    def database_dump(self):
        connection = sqlite3.connect(self.runtime / "autoresearch.sqlite3")
        try:
            return "\n".join(connection.iterdump())
        finally:
            connection.close()

    def change_master(self):
        (self.source / "app/__init__.py").write_text('VERSION = "0.7"\n')
        (self.source / "app/engine.py").write_text("value = 2\n")

    def resume(self, no_start=True):
        def stop(runtime):
            self.stopped.append(runtime)
            self.active = None
        return upgrade.resume_instance(self.source, self.destination, ITEMS,
                                       lambda *args: None, lambda runtime: self.active, stop, no_start=no_start)

    def assert_preserved(self):
        self.assertEqual(self.database_dump(), self.before_database)
        self.assertEqual((self.runtime / "job.log").read_text(), "Existing execution history\n")
        self.assertEqual((self.runtime / "attachments/figure.png").read_bytes(), b"preserved fixture attachment")
        self.assertEqual((self.destination.parent / "analysis.py").read_text(), "research_code = True\n")
        self.assertEqual(upgrade.read_json(self.runtime / "instance.json")["project_id"], self.project["id"])

    def test_upgrade_is_framework_only_versioned_and_repeatable(self):
        self.change_master()
        first = self.resume()
        self.assertEqual(first["version"], "0.7")
        self.assertEqual(first["status"], "upgraded")
        self.assertEqual((self.destination / "app/engine.py").read_text(), "value = 2\n")
        backup = Path(first["backup"])
        self.assertEqual((backup / "previous/app/engine.py").read_text(), "value = 1\n")
        self.assertTrue((backup / "autoresearch.sqlite3").is_file())
        repeat = self.resume()
        self.assertEqual(repeat["changed_files"], [])
        self.assertNotIn("backup", repeat)
        self.assert_preserved()

    def test_local_skills_preferences_and_unmanaged_assets_stay_active(self):
        self.change_master()
        for root, text in ((self.source, "Updated general guidance\n"), (self.destination, "Local preference\n")):
            (root / "skills/research/SKILL.md").write_text(text)
            (root / "AGENTS.md").write_text(text)
        asset = self.destination / "web/demo-assets/custom.svg"
        asset.parent.mkdir()
        asset.write_text("<svg/>\n")
        custom_skill = self.destination / "skills/custom/SKILL.md"
        custom_skill.parent.mkdir()
        custom_skill.write_text("Project-only guidance\n")
        result = self.resume()
        self.assertEqual((self.destination / "skills/research/SKILL.md").read_text(), "Local preference\n")
        self.assertEqual((self.destination / "AGENTS.md").read_text(), "Local preference\n")
        self.assertEqual(asset.read_text(), "<svg/>\n")
        self.assertEqual(custom_skill.read_text(), "Project-only guidance\n")
        self.assertEqual((Path(result["backup"]) / "incoming/skills/research/SKILL.md").read_text(), "Updated general guidance\n")
        self.assert_preserved()

    def test_conflicting_code_preserves_everything_for_reconciliation(self):
        self.change_master()
        (self.destination / "app/engine.py").write_text("value = 'local customization'\n")
        with self.assertRaisesRegex(ValueError, "reconciliation"):
            self.resume()
        self.assertEqual((self.destination / "app/__init__.py").read_text(), 'VERSION = "0.6"\n')
        self.assertEqual((self.destination / "app/engine.py").read_text(), "value = 'local customization'\n")
        self.assert_preserved()

    def test_skill_refresh_same_version_preserves_preferences_and_saves_new_guidance(self):
        (self.source / "skills/research/SKILL.md").write_text("New reusable lesson\n")
        (self.destination / "skills/research/SKILL.md").write_text("Local confirmed preference\n")
        result = self.resume()
        self.assertEqual(result["changed_files"], [])
        self.assertEqual((Path(result["backup"]) / "incoming/skills/research/SKILL.md").read_text(), "New reusable lesson\n")
        self.assertEqual((self.destination / "skills/research/SKILL.md").read_text(), "Local confirmed preference\n")
        self.assertNotIn("backup", self.resume())
        self.assert_preserved()

    def test_unchanged_upstream_keeps_local_code_and_removed_files_are_backed_up(self):
        (self.destination / "web/app.js").write_text("const localValue = 1;\n")
        (self.source / "app/engine.py").unlink()
        result = self.resume()
        self.assertIn("web/app.js", result["preserved_customizations"])
        self.assertFalse((self.destination / "app/engine.py").exists())
        self.assertTrue((Path(result["backup"]) / "previous/app/engine.py").is_file())
        self.assert_preserved()

    def test_interrupted_upgrade_rolls_back_then_retries_from_saved_evidence(self):
        self.change_master()
        original_replace = upgrade.replace_file
        calls = []
        def interrupt(source, destination, scratch):
            original_replace(source, destination, scratch)
            calls.append(destination)
            if len(calls) == 1:
                raise KeyboardInterrupt("Simulated interrupted process")
        with patch.object(upgrade, "replace_file", side_effect=interrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.resume()
        self.assertEqual(upgrade.read_json(self.runtime / upgrade.JOURNAL)["status"], "applying")
        result = self.resume()
        self.assertTrue(result["recovered_interruption"])
        self.assertEqual((self.destination / "app/engine.py").read_text(), "value = 2\n")
        self.assertEqual(len(list((self.runtime / "upgrades").iterdir())), 2)
        self.assert_preserved()

    def test_recovery_does_not_overwrite_a_later_manual_edit(self):
        self.change_master()
        with patch.object(upgrade, "replace_file", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.resume()
        (self.destination / "app/engine.py").write_text("later_edit = True\n")
        with self.assertRaisesRegex(ValueError, "later edit"):
            self.resume()
        self.assertEqual((self.destination / "app/engine.py").read_text(), "later_edit = True\n")
        self.assert_preserved()

    def test_moved_inactive_instance_keeps_identity_and_updates_owning_path(self):
        moved = self.root / "moved-project"
        self.destination.parent.rename(moved)
        self.destination = moved / ".autoresearch"
        self.runtime = self.destination / "local"
        result = self.resume()
        self.assertTrue(result["relocated"])
        self.assertEqual(upgrade.read_json(self.runtime / "instance.json")["project_root"], str(moved))
        self.assert_preserved()

    def test_active_upgrade_stops_only_verified_dashboard_and_no_start_refuses(self):
        self.change_master()
        self.active = {"pid": 12345, "url": "http://127.0.0.1:34567"}
        with self.assertRaisesRegex(ValueError, "--no-start"):
            self.resume()
        self.assertEqual(self.stopped, [])
        result = self.resume(no_start=False)
        self.assertEqual(self.stopped, [self.runtime])
        self.assertTrue(result["restart_required"])
        self.assertEqual(result["previous_server"]["pid"], 12345)
        self.assert_preserved()

    def test_unverified_live_process_and_symlinks_block_mutation(self):
        upgrade.write_json(self.runtime / "server.json", {"pid": os.getpid(), "url": "http://127.0.0.1:1"})
        self.change_master()
        with self.assertRaisesRegex(ValueError, "identity cannot be verified"):
            self.resume()
        (self.runtime / "server.json").unlink()
        (self.destination / "web/app.js").unlink()
        (self.destination / "web/app.js").symlink_to(self.destination.parent / "analysis.py")
        with self.assertRaisesRegex(ValueError, "symbolic links"):
            self.resume()
        self.assert_preserved()

    def test_newer_instance_is_not_downgraded(self):
        (self.source / "app/__init__.py").write_text('VERSION = "0.5"\n')
        with self.assertRaisesRegex(ValueError, "downgrade"):
            self.resume()
        self.assert_preserved()

    def test_legacy_inventory_matches_shipped_version_and_keeps_custom_additions(self):
        catalog = {"0.6": upgrade.inventory(self.source, ITEMS)["files"]}
        (self.runtime / upgrade.MANIFEST).unlink()
        custom = self.destination / "web/local-study.svg"
        custom.write_text("<svg/>\n")
        original_read = upgrade.read_json
        def read(path):
            return catalog if path.name == "framework_baselines.json" else original_read(path)
        self.change_master()
        with patch.object(upgrade, "read_json", side_effect=read):
            result = self.resume()
        self.assertEqual(result["from_version"], "0.6")
        self.assertEqual(result["version"], "0.7")
        self.assertEqual(custom.read_text(), "<svg/>\n")
        self.assert_preserved()


class UpgradeLifecycleTests(unittest.TestCase):
    def test_real_local_server_restarts_on_its_port_with_the_same_project(self):
        test_root = ROOT / "local" / "tests"
        test_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="upgrade-lifecycle-", dir=test_root) as folder:
            directory = Path(folder)
            source = directory / "template"
            source.mkdir()
            shutil.copy2(ROOT / "autoresearch.py", source / "autoresearch.py")
            shutil.copytree(ROOT / "app", source / "app", ignore=shutil.ignore_patterns("__pycache__"))
            (source / "app/__init__.py").write_text('VERSION = "0.6"\n')
            for name in ("web", "skills"):
                (source / name).mkdir()
            for name in ("AGENTS.md", "README.md"):
                (source / name).write_text("Local test fixture\n")
            project_root = directory / "project"
            args = argparse.Namespace(directory=str(project_root), name="Lifecycle fixture", kind="research",
                                      description="Preserve server identity and records", no_start=False)
            runtime = project_root / ".autoresearch/local"
            try:
                with patch.object(ENTRY, "ROOT", source):
                    first = ENTRY.initialize_project(args)
                first_graph = ENTRY.request(first["server"]["url"], "/api/projects/" + first["project_id"])
                (source / "app/__init__.py").write_text('VERSION = "0.7"\n')
                (source / "web/release.txt").write_text("New framework asset\n")
                with patch.object(ENTRY, "ROOT", source):
                    second = ENTRY.initialize_project(args)
                self.assertEqual(second["server"]["url"], first["server"]["url"])
                self.assertNotEqual(second["server"]["pid"], first["server"]["pid"])
                self.assertEqual(second["project_id"], first["project_id"])
                self.assertTrue(second["upgrade"]["restart_required"])
                self.assertEqual(ENTRY.request(second["server"]["url"], "/api/health")["version"], "0.7")
                self.assertEqual(ENTRY.request(second["server"]["url"], "/api/projects/" + second["project_id"]), first_graph)
                self.assertEqual((project_root / ".autoresearch/web/release.txt").read_text(), "New framework asset\n")
                self.assertFalse(first_graph["settings"]["codebase_optimization_enabled"])
                with patch.object(ENTRY, "ROOT", source):
                    third = ENTRY.initialize_project(args)
                self.assertEqual(third["server"]["pid"], second["server"]["pid"])
                self.assertEqual(third["upgrade"]["changed_files"], [])
            finally:
                ENTRY.stop_server(runtime)


if __name__ == "__main__":
    unittest.main()
