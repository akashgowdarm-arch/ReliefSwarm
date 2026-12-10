import unittest,sqlite3,time,json,os
from unittest.mock import patch
import swarm,server
class SwarmTests(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(":memory:");self.c.row_factory=sqlite3.Row
        self.c.executescript("CREATE TABLE swarm_runs(id TEXT PRIMARY KEY,owner TEXT,created REAL,body TEXT);CREATE TABLE rate_limits(bucket TEXT,at REAL);")
        self.body={"context":{"workspace_version":1},"results":[],"lease":None,"until":0,"error":None}
        self.c.execute("INSERT INTO swarm_runs VALUES(?,?,?,?)",("test","owner",time.time(),json.dumps(self.body)));self.c.commit()
        self.addCleanup(self.c.close)
    def test_sequence_and_duplicate(self):
        b,lease=swarm.reserve(self.c,"owner","test",0)
        with self.assertRaises(server.Problem):swarm.reserve(self.c,"owner","test",0)
        self.c.rollback()
        b=swarm.finish(self.c,"owner","test",lease,result={"summary":"x"})
        self.assertEqual(b["results"][0]["agent"],"weather")
        with self.assertRaises(server.Problem):swarm.reserve(self.c,"owner","test",0)
        self.c.rollback()
    def test_error_recovery(self):
        b,l=swarm.reserve(self.c,"owner","test",0);b=swarm.finish(self.c,"owner","test",l,error="provider failed")
        self.assertEqual(b["results"],[]);self.assertEqual(swarm.public("test",b,2)["status"],"retry")
        self.assertTrue(swarm.public("test",b,2)["stale"])
        b,l2=swarm.reserve(self.c,"owner","test",0);self.assertNotEqual(l,l2)
        with self.assertRaises(server.Problem):swarm.finish(self.c,"owner","test",l,result={"summary":"old"})
        self.c.rollback()
    def test_owner_and_budget(self):
        with self.assertRaises(server.Problem):swarm.load(self.c,"other","test")
        self.c.executemany("INSERT INTO rate_limits VALUES(?,?)",[("swarm:model",time.time())]*swarm.LIMIT);self.c.commit()
        with self.assertRaises(server.Problem) as e:swarm.reserve(self.c,"owner","test",0)
        self.assertEqual(e.exception.status,429);self.c.rollback()
    def test_model_schema(self):
        r={"candidates":[{"finishReason":"STOP","content":{"parts":[{"text":json.dumps({"summary":"a","risks":"b","next_checks":"c"})}]}}]}
        with patch.dict(os.environ,{"GEMINI_API_KEY":"test"}),patch.object(swarm.live,"fetch",return_value=r):
            self.assertEqual(swarm.model_call(swarm.AGENTS[0],{},[])["summary"],"a")
        with patch.dict(os.environ,{"GEMINI_API_KEY":"test"}),patch.object(swarm.live,"fetch",return_value={}):
            with self.assertRaises(server.Problem):swarm.model_call(swarm.AGENTS[0],{},[])
if __name__=="__main__":unittest.main()
