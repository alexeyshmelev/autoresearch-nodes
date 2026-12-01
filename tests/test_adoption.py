"""Exercise the copied instance through its public command-line entry point."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from test_bootstrap import ENTRY, MASTER


class AdoptionTests(unittest.TestCase):
    def test_copied_instance_starts_with_one_project_and_shared_agent_records(self):
        tests_root = MASTER / "local" / "tests"
        tests_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="adoption-", dir=str(tests_root)) as temporary:
            work = Path(temporary)
            template = work / "template"
            template.mkdir()
            for name in ENTRY.COPY_ITEMS:
                source, target = MASTER / name, template / name
                if source.is_dir():
                    shutil.copytree(source, target, ignore=shutil.ignore_patterns("__pycache__", ".DS_Store"))
                else:
                    shutil.copy2(source, target)
            project_root = work / "application-project"
            project_root.mkdir()
            source = project_root / "main.py"
            source.write_text("print('existing application')\n", encoding="utf-8")
            init = subprocess.run(
                [sys.executable, "-B", str(template / "autoresearch.py"), "init", str(project_root),
                 "--kind", "application", "--name", "Existing application"],
                capture_output=True, text=True, timeout=20)
            self.assertEqual(init.returncode, 0, init.stderr)
            result = json.loads(init.stdout)
            script = Path(result["workspace"]) / "autoresearch.py"

            def command(*arguments):
                process = subprocess.run([sys.executable, "-B", str(script), *arguments],
                                         capture_output=True, text=True, timeout=20)
                self.assertEqual(process.returncode, 0, process.stderr)
                return json.loads(process.stdout)

            try:
                listing = command("projects")["projects"]
                self.assertEqual(len(listing), 1)
                self.assertEqual(listing[0]["kind"], "application")
                self.assertFalse(listing[0]["demo"])
                command("act", result["project_id"], "node.create", "--data",
                        json.dumps({"type": "note", "title": "Imported project context", "body": "Existing entry point verified."}))
                graph = command("graph", result["project_id"])
                self.assertTrue(any(node["title"] == "Imported project context" for node in graph["nodes"]))
                self.assertTrue((script.parent / "skills/autoresearch/SKILL.md").is_file())
                skills = ENTRY.request(result["server"]["url"], "/api/skills")
                self.assertIn("autoresearch", {skill["name"] for skill in skills["skills"]})
                entrypoint = ENTRY.request(result["server"]["url"], "/api/skills/file?path=autoresearch%2FSKILL.md")
                self.assertEqual(entrypoint["content"], (script.parent / "skills/autoresearch/SKILL.md").read_text())
                reference = ENTRY.request(result["server"]["url"],
                                          "/api/skills/file?path=autoresearch%2Freferences%2Fresearch-records.md")
                self.assertEqual(reference["content"],
                                 (script.parent / "skills/autoresearch/references/research-records.md").read_text())
                self.assertEqual(source.read_text(), "print('existing application')\n")
                self.assertFalse((project_root / ".gitignore").exists())
                self.assertIn("\n*\n", (script.parent / ".gitignore").read_text())
                self.assertFalse(graph["settings"]["codebase_optimization_enabled"])
                self.assertFalse(graph["adoption"]["initial_graph_ready"])
                self.assertIn("edge.update", command("contract")["actions"])
                ready = command("act", result["project_id"], "adoption.ready", "--data", "{}")
                self.assertTrue(ready["project"]["adoption"]["initial_graph_ready"])
            finally:
                command("stop")


if __name__ == "__main__":
    unittest.main()
