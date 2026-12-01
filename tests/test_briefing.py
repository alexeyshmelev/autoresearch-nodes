"""Bounded navigation, project isolation and supervisor feedback on real store records."""
import json
from pathlib import Path
import tempfile
import unittest

from app.archives import export_project, import_project
from app.briefing import PAGE
from app.guidance import sync_storage, write_comprehension, write_rule
from app.store import APIError, Store


class BriefingTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1] / 'local')
        self.addCleanup(self.directory.cleanup)
        self.store = Store(self.directory.name)
        project = self.store.create_project("Trial", description="Which input helps?")
        self.pid = project['id']
        self.a = project['nodes'][0]['id']

    def act(self, name, data):
        return self.store.apply_action(self.pid, name, data, 'agent', receipt_only=True)

    def index(self):
        return self.store.briefings.get(self.store, self.pid)

    def node(self, key, **data):
        self.act("node.create", dict(id=key, title=key, **data))
        return key

    def test_pages_include_last_card_and_preserve_source_edges(self):
        for i in range(28):
            self.node(str(i), status="completed", metrics=[{"label":"Loss","value":0,"unit":"units"}])
            self.act("edge.create", {"source":self.a, "target":str(i),"label":"Uses measurements"})
        initial = self.index().read({"section":"all"})
        self.assertEqual(len(initial["items"]), PAGE)
        self.assertEqual(initial["total"],29)
        last = self.index().read({"section":"all","offset":24})
        self.assertEqual(len(last["items"]),5)
        self.assertIsNone(last["next"])
        outputs = self.index().read({"section":"outputs","focus":self.a})
        self.assertEqual(outputs["total"],28)
        canvas = self.index().canvas(self.a)
        default_canvas = self.index().canvas()
        self.assertIn(default_canvas["_scope"]["focus"], {node["id"] for node in default_canvas["nodes"]})
        self.assertLessEqual(len(default_canvas["nodes"]),9)
        self.assertLessEqual(len(canvas["nodes"]),9)
        self.assertEqual(self.store.get_node(self.pid,self.a)["x"],100)
        self.assertTrue(all(e["label"] == "Uses measurements" for e in canvas["edges"]))

    def test_summary_cache_invalidates_and_walkthrough_respects_authored_sequence(self):
        cached = self.index()
        self.node("first", tags=["walkthrough:1"])
        self.node("last", tags=["walkthrough:2"])
        idx = self.index()
        self.assertIsNot(idx,cached)
        self.assertIs(idx,self.index())
        self.assertEqual([c["id"] for c in idx.read({"section":"walkthrough"})["items"]],["first","last"])
        self.assertEqual(self.store.list_projects()[0]["node_count"],3)

    def test_focused_canvas_keeps_open_questions_from_other_cards(self):
        other = self.node("Other card")
        open_card = self.act("question.create", {"prompt": "Check the other card?", "node_id": other})
        open_project = self.act("question.create", {"prompt": "Change the project direction?"})
        closed = self.act("question.create", {"prompt": "Use the old results?"})
        self.act("question.close", {"id": closed["entity"]["id"], "reason": "The results were superseded"})

        canvas = self.index().canvas(self.a)
        self.assertNotIn(other, {n["id"] for n in canvas["nodes"]})
        self.assertEqual({q["id"] for q in canvas["questions"]},
                         {open_card["entity"]["id"], open_project["entity"]["id"]})
        self.assertEqual(next(q for q in canvas["questions"] if q["node_id"] == other)["node_title"], "Other card")

    def test_unknown_dates_and_separate_revision_guarded_memory(self):
        unknown = self.index().read({"section":"card","focus":self.a})
        check = write_comprehension(self.store,self.pid,{"node_id":self.a,"answer":"Unsure","expected_revision":unknown["revision"]})
        self.assertNotEqual(check["memory_id"],self.a)
        repeated = write_comprehension(self.store,self.pid,{"node_id":self.a,"answer":"Unsure","expected_revision":unknown["revision"]})
        self.assertEqual(check["event_id"],repeated["event_id"])
        self.assertEqual(self.index().read({"section":"clarify"})["total"],1)
        self.assertEqual(self.index().read({"section":"questions","focus":self.a})["total"],0)
        with self.assertRaises(APIError):
            write_comprehension(self.store,self.pid,{"node_id":self.a,"answer":"Yes","expected_revision":unknown["revision"]})
        write_comprehension(self.store,self.pid,{"node_id":self.a,"answer":"Yes"})
        self.assertEqual(self.index().read({"section":"clarify"})["total"],0)
        self.assertEqual(self.index().read({"section":"questions","focus":self.a})["total"],0)
        memory = self.store.get_node(self.pid,check["memory_id"])
        objective = next(node for node in self.store.get_project(self.pid)["nodes"] if node.get("role") == "Project")
        self.assertIn(memory["id"], [edge["source"] for edge in self.store.get_project(self.pid)["edges"] if edge["target"] == objective["id"]])
        self.assertEqual(memory["guidance_rules"],[])
        self.assertNotIn("Unsure",memory["body"])
        self.node("old",status="stale")
        with self.assertRaises(APIError):
            write_comprehension(self.store,self.pid,{"node_id":"old","answer":"No"})

    def test_project_memory_edit_provenance_and_snapshot(self):
        feedback = write_comprehension(self.store,self.pid,{"node_id":self.a,"answer":"No"})
        data = {"key":"example","instruction":"Show a worked example before the scoring table.","source_event_id":feedback["event_id"]}
        rule = write_rule(self.store,self.pid,data)
        with self.assertRaises(APIError):
            write_rule(self.store,self.pid,dict(data,instruction="Use a visual example."))
        write_rule(self.store,self.pid,dict(data,instruction="Begin with a small diagram.",expected_revision=rule["revision"]))
        other = self.store.create_project("Other")["id"]
        with self.assertRaises(APIError):
            write_rule(self.store,other,data)
        copied = import_project(self.store,export_project(self.store,self.pid))["project"]
        memory = self.store.get_node(copied["id"],copied["explanation_memory_id"])
        rules = memory["guidance_rules"]
        self.assertEqual(len(rules),1)
        self.assertEqual(rules[0]["instruction"],"Begin with a small diagram.")
        ids = {evt["id"] for evt in copied["events"] if evt["kind"] == "node.comprehension"}
        self.assertIn(rules[0]["event_id"],ids)
        self.assertEqual(self.store.get_project(other)["nodes"][0]["title"],"Other")

    def test_storage_maps_are_idempotent_and_show_host_specific_paths(self):
        self.node("source",paths=["/observations/scans/run.csv"])
        self.act("adoption.ready",{"summary":"Observed source data."})
        self.assertEqual(sync_storage(self.store,self.pid,{"actor":"agent"})["created"],[])
        maps = [n for n in self.store.get_project(self.pid)["nodes"] if n.get("project_tree")]
        self.assertEqual(len(maps),1)
        paths = self.index().read({"section":"files","host":"","prefix":"/observations/"})
        self.assertEqual(paths["items"][0]["path"],"/observations/scans/")
        copied = import_project(self.store,export_project(self.store,self.pid))["project"]
        self.assertEqual([n["title"] for n in copied["nodes"] if n.get("project_tree")], ["Project tree"])

    def test_huge_card_is_bounded_and_full_record_preserved(self):
        rows = [{"v":str(i) * 300} for i in range(600)]
        self.node("ledger",table={"columns":[{"key":"v","label":"Value"}],"rows":rows},
                  fields=[{"kind":"notes","label":"Detail","value":"a"*400} for _ in range(500)])
        idx = self.index()
        detail = idx.read({"section":"card","focus":"ledger"})
        self.assertLess(len(json.dumps(detail)),12000)
        self.assertEqual((detail["rows"],detail["fields"]),(600,500))
        self.assertEqual(len(idx.read({"section":"rows","focus":"ledger","offset":588})["items"]),12)
        self.assertEqual(len(self.store.get_node(self.pid,"ledger")["fields"]),500)

    def test_inactive_card_questions_leave_current_views_and_folder_routes_keep_direction(self):
        self.node("source")
        self.act("group.create",{"id":"folder","title":"Inputs","members":[{"id":"source"}]})
        self.act("edge.create",{"source":"source","target":self.a,"label":"Measured input"})
        route = self.index().read({"section":"folder_routes","focus":"folder"})["items"][0]
        self.assertEqual((route["id"],route["direction"]),(self.a,"Output"))
        self.assertEqual(route["labels"], ["Measured input"])
        incoming = self.index().read({"section":"folder_routes","focus":"folder","direction":"Input"})
        self.assertEqual(incoming["total"], 0)
        outgoing = self.index().read({"section":"folder_routes","focus":"folder","direction":"Output"})
        self.assertEqual(outgoing["total"], 1)
        self.act("question.create",{"node_id":"source","prompt":"Does that comparison help?"})
        self.act("node.archive",{"id":"source"})
        self.assertTrue(all(q.get("node_id") != "source" for q in self.index().read({"section":"questions"})["items"]))


class ProjectDirectoryTests(unittest.TestCase):
    def test_artifact_preview_is_bounded_to_visible_regular_project_files(self):
        from app.directory import read_artifact
        with tempfile.TemporaryDirectory() as temporary:
            parent = Path(temporary).resolve()
            root = parent / 'project'
            root.mkdir()
            artifact = root / 'result.csv'
            artifact.write_bytes(b'run,score\nA,4\n')
            self.assertEqual(read_artifact(root, str(artifact)), ('text/csv', 14, b'run,score\nA,4\n'))
            self.assertEqual(read_artifact(root, 'result.csv', head=True), ('text/csv', 14, b''))
            (root / 'other.csv').symlink_to(artifact)
            (root / '.private.txt').write_text('private')
            (root / 'huge.txt').write_bytes(b'x' * (1024 * 1024 + 1))
            for invalid in ('other.csv', '.private.txt', 'huge.txt', 'script.html', '../result.csv', str(parent / 'result.csv')):
                with self.subTest(invalid=invalid), self.assertRaises(APIError):
                    read_artifact(root, invalid)

    def test_owner_only_directory_pages_and_symlinks(self):
        from app.directory import directory_page, local_tree, owning_directory, recorded_tree, tree_text
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1] / 'local') as tmp:
            root = Path(tmp).resolve()
            runtime = root / '.autoresearch/local'
            runtime.mkdir(parents=True)
            store = Store(runtime)
            pid = store.create_project("Owned")['id']
            (runtime / 'instance.json').write_text(json.dumps({'project_root':str(root),'project_id':pid}))
            self.assertEqual(owning_directory(runtime,pid),root)
            self.assertIsNone(owning_directory(runtime,"other"))
            folder = root / 'measurements'
            folder.mkdir()
            for index in range(35):
                (folder / f'{index:03d}.csv').touch()
            (root / '.settings').mkdir()
            (root / 'shortcut').symlink_to(root.parent, target_is_directory=True)
            first = directory_page(root,'measurements')
            second = directory_page(root,'measurements',first['next'])
            files = [f['name'] for f in first['items'] + second['items']]
            self.assertEqual(len(set(files)),35)
            (folder / '.index').touch()
            self.assertTrue(next(i for i in directory_page(root)['items'] if i['name']=='shortcut')['link'])
            for outside in ('shortcut', '../', '.autoresearch/local', '/'):
                with self.assertRaises(APIError): directory_page(root,outside)
            result = sync_storage(store,pid,{'actor':'agent'})
            card = store.get_node(pid,result['created'][0])
            self.assertTrue(card['project_tree'])
            self.assertEqual(card['title'], 'Project tree')
            self.assertEqual(store.get_project(pid)['edges'][0]['source'], card['id'])
            tree = local_tree(root)
            self.assertIn('measurements/', tree)
            self.assertIn('003.csv', tree)
            self.assertIn('shortcut ↗', tree)
            self.assertIn('…', tree)
            self.assertNotIn('004.csv', tree)
            self.assertNotIn('.autoresearch', tree)
            self.assertNotIn('.settings', tree)
            self.assertNotIn('.index', tree)
            structured = local_tree(root, structured=True)
            self.assertEqual(tree_text(structured), tree)
            items = {item['name']: item for item in structured['children']}
            self.assertEqual(items['shortcut']['kind'], 'link')
            self.assertNotIn('children', items['shortcut'])
            self.assertEqual([entry['kind'] for entry in items['measurements']['children']], ['file'] * 4 + ['more'])
            recorded = recorded_tree({'local': ['/base/data/input.csv', '/base/results/output.csv']}, structured=True)
            self.assertEqual(recorded['kind'], 'recorded')
            self.assertEqual([item['name'] for item in recorded['children']], ['data', 'results'])
            self.assertEqual(sync_storage(store,pid,{'actor':'agent'})['created'], [])

    def test_explicit_visits_are_portable_without_changing_activity_or_graph_revision(self):
        from app.visits import record_visit
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1] / 'local') as tmp:
            store = Store(tmp)
            original = store.create_project("Visit history")
            node_id = original["nodes"][0]["id"]
            first = record_visit(store, original["id"], {"node_id":node_id})
            self.assertIsNone(first["previous_visited_at"])
            self.assertEqual(store.get_node(original["id"],node_id)["last_visited_at"],first["last_visited_at"])
            project = store.get_project(original["id"])
            self.assertEqual(project["revision"],original["revision"])
            self.assertEqual(project.get("latest_research_activity"),original.get("latest_research_activity"))
            self.assertEqual(len(project["events"]),len(original["events"]))
            restored = import_project(store, export_project(store,original["id"]))["project"]
            self.assertEqual(restored["nodes"][0]["last_visited_at"],first["last_visited_at"])
            self.assertEqual(record_visit(store,restored["id"],{"node_id":node_id})["previous_visited_at"],first["last_visited_at"])

    def test_legacy_date_recovery_uses_direct_history_without_persisting_invented_dates(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1] / 'local') as tmp:
            store = Store(tmp)
            pid = store.create_project("Legacy")["id"]
            store.apply_action(pid, "node.create", {"id":"historical","title":"Measured run"}, "agent")
            with store.connect() as db:
                graph = store._load(db,pid)
                graph['nodes'][-1].pop('created_at')
                graph['nodes'][-1].pop('updated_at')
                store._save(db,graph)
            node = store.get_node(pid,"historical")
            self.assertTrue(node['created_at'])
            self.assertEqual(store.briefings.get(store,pid).nodes["historical"]["updated_at"],node["updated_at"])
            with store.connect() as db:
                self.assertNotIn("created_at",store._load(db,pid)["nodes"][-1])
