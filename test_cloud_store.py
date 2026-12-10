import os, tempfile, unittest, sqlite3
from pathlib import Path
from unittest.mock import patch
from cloud_store import Connection, pack, restore, fail

class FakeBackend:
    def __init__(self):
        self.revision=None
        self.payload=None
        self.fail_writes=False
    def read(self):
        return self.revision,self.payload
    def save(self, expected, payload):
        if self.fail_writes: raise RuntimeError("write failure")
        if expected!=self.revision: raise fail("conflict",409)
        self.revision=(self.revision or 0)+1
        self.payload=payload
        return self.revision

class CloudStoreTest(unittest.TestCase):
    def setUp(self):
        self.backend=FakeBackend()
        self.temp=tempfile.TemporaryDirectory()
        self.path=Path(self.temp.name)/"db.sqlite"
        self.env=patch.dict(os.environ,{"RELIEFSWARM_ALLOW_BOOTSTRAP":"1"})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.addCleanup(self.temp.cleanup)
        with Connection(self.backend,self.path) as c:
            c.execute("CREATE TABLE requests(id INTEGER PRIMARY KEY, status TEXT)")
    def test_persistence_and_read_only(self):
        with Connection(self.backend,self.path) as c:
            c.execute("INSERT INTO requests VALUES(1,'pending')")
        rev=self.backend.revision
        with Connection(self.backend,self.path) as c:
            self.assertEqual(c.execute("SELECT status FROM requests").fetchone()[0],"pending")
        self.assertEqual(rev,self.backend.revision)
    def test_rollback(self):
        with self.assertRaises(ValueError):
            with Connection(self.backend,self.path) as c:
                c.execute("INSERT INTO requests VALUES(1,'pending')")
                raise ValueError("abort")
        with Connection(self.backend,self.path) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM requests").fetchone()[0],0)
    def test_failed_commit(self):
        self.backend.fail_writes=True
        with self.assertRaises(RuntimeError):
            with Connection(self.backend,self.path) as c:
                c.execute("INSERT INTO requests VALUES(1,'pending')")
                c.commit()
        self.backend.fail_writes=False
        with Connection(self.backend,self.path) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM requests").fetchone()[0],0)
    def test_conflict(self):
        from server import Problem
        with self.assertRaises(Problem):
            with Connection(self.backend,self.path) as c:
                c.execute("INSERT INTO requests VALUES(1,'pending')")
                self.backend.revision+=1
                c.commit()
    def test_bootstrap_disabled(self):
        from server import Problem
        with patch.dict(os.environ,{"RELIEFSWARM_ALLOW_BOOTSTRAP":"0"}):
            with self.assertRaises(Problem):
                Connection(FakeBackend(),self.path)
    def test_roundtrip(self):
        self.assertEqual(restore(pack(b"hello")),b"hello")
    def test_existing_local_import(self):
        with sqlite3.connect(self.path) as db:
            db.execute("CREATE TABLE saved(id INTEGER)")
            db.execute("INSERT INTO saved VALUES(42)")
        fresh=FakeBackend()
        with Connection(fresh,self.path) as c:
            self.assertEqual(c.execute("SELECT id FROM saved").fetchone()[0],42)
        self.assertIsNotNone(fresh.payload)
if __name__=="__main__": unittest.main()
