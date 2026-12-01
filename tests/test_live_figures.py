"""Immutable figure bytes, short retry receipts, preserved editions and export consistency."""
import hashlib
from io import BytesIO
import json
from pathlib import Path
import tempfile
from threading import Thread
from zipfile import ZipFile
import unittest

from app.archives import export_project, import_project
from app.figures import publish_figure
from app.store import APIError, Store


class NamedFigureTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1] / 'local')
        self.addCleanup(self.directory.cleanup)
        self.store = Store(self.directory.name)
        project = self.store.create_project("A chart")
        self.pid, self.node = project["id"], project["nodes"][0]["id"]

    def publish(self, data, revision, pin=False):
        return publish_figure(self.store,self.pid,self.node,"convergence","Observed.png","/files/measurements.csv",
                              data,"image/png",revision,pin)

    def test_refresh_pin_reuse_and_supervisor_removal(self):
        self.store.add_attachment(self.pid,"Notes.txt",b"owner notes","text/plain",self.node)
        revision = self.store.get_node(self.pid,self.node)["revision"]
        first = self.publish(b"first",revision)
        second = self.publish(b"second",first["revision"],True)
        self.assertTrue(self.publish(b"second",first["revision"])["reused"])
        with self.assertRaises(APIError):
            self.publish(b"competing",first["revision"])
        self.publish(b"first",second["revision"])
        self.publish(b"third",self.store.get_node(self.pid,self.node)["revision"])
        n=self.store.get_node(self.pid,self.node)
        self.assertEqual(len(n["attachments"]),3)
        self.assertEqual(n["live_figures"]["convergence"]["pinned_ids"],[first["figure"]["attachment_id"]])
        self.assertEqual(sum(f.stat().st_size for f in self.store.attachments_dir.iterdir()),
                         len(b'firstsecondthirdowner notes'))
        self.store.apply_action(self.pid,"attachment.remove",{"node_id":self.node,"attachment_id":n["primary_attachment_id"]},"user")
        with self.assertRaises(APIError): self.publish(b"third",n["revision"]+1)

    def test_snapshot_during_refresh_and_imported_slot(self):
        first=self.publish(b"figure-a",1)
        second=self.publish(b"figure-b",first["revision"],True)
        output=[]
        thread=Thread(target=lambda:output.append(export_project(self.store,self.pid)))
        thread.start()
        self.publish(b"figure-c",second["revision"])
        thread.join()
        archive=ZipFile(BytesIO(output[0]))
        manifest=json.loads(archive.read("manifest.json"))
        n=manifest["project"]["nodes"][0]
        slot=n["live_figures"]["convergence"]
        asset=next(a for a in manifest["attachments"] if a["id"]==slot["attachment_id"])
        self.assertEqual(hashlib.sha256(archive.read(asset["path"])).hexdigest(),slot["sha256"])
        copy=import_project(self.store,output[0])["project"]
        n=copy["nodes"][0]
        slot=n["live_figures"]["convergence"]
        self.assertEqual(slot["source_data"],"/files/measurements.csv")
        self.assertTrue({slot["attachment_id"],*slot["pinned_ids"]} <= {a["id"] for a in n["attachments"]})
        same=publish_figure(self.store,copy["id"],n["id"],"convergence","Observed.png","/files/measurements.csv",
                            self.store.attachment(copy["id"],slot["attachment_id"])["path"].read_bytes(),
                            "image/png",n["revision"])
        self.assertTrue(same["reused"])
