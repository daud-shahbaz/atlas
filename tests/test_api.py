"""Test the actual local HTTP interface."""
import json
import threading
import unittest
from copy import deepcopy
from http.server import ThreadingHTTPServer
from urllib.request import urlopen,Request
from urllib.error import HTTPError
from main import Handler

class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        cls.base=f"http://127.0.0.1:{cls.server.server_port}"
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def get(self,path):
        with urlopen(self.base+path,timeout=10) as r:
            return r.read()

    def act(self,action,**kwargs):
        req=Request(self.base+"/api/"+action,data=json.dumps(kwargs).encode(),headers={"Content-Type":"application/json"})
        with urlopen(req,timeout=10) as r:
            return json.load(r)

    def test_static_assets(self):
        self.assertIn(b"ATLAS",self.get("/"))
        self.assertIn(b'issue("config"',self.get("/app.js"))
        self.assertIn(b".workspace",self.get("/style.css"))

    def test_live_settings_and_compare_preserve_progress(self):
        state=self.act("reset",scenario="standard",algorithm="A*",optimizer="Hill climbing")
        for _ in range(12):
            state=self.act("step")
        self.assertGreater(state["robot"]["distance"],0)
        old=deepcopy(state)
        state=self.act("config",algorithm="BFS")
        state=self.act("config",optimizer="Genetic algorithm")
        state=self.act("config",scenario="weighted")
        self.assertEqual(state["settings_changes"],3)
        for k,v in old["robot"].items():
            if k!="replans":
                self.assertEqual(v,state["robot"][k],k)
        self.assertEqual(state["pending"],old["pending"])
        self.assertEqual(state["trace"],old["trace"])
        comp=self.act("compare")
        self.assertEqual(len(comp["search"]),5)
        self.assertEqual(len(comp["optimization"]),4)
        self.assertEqual(comp["model"]["training"],64)
        self.assertEqual(state,json.loads(self.get("/api/state")))
        for _ in range(1000):
            if state["status"] in ("complete","blocked"):
                break
            state=self.act("step")
        self.assertEqual(state["status"],"complete")
        self.assertEqual(len(state["robot"]["delivered"]),5)
        state=self.act("reset")
        self.assertEqual(state["robot"]["distance"],0)
        self.assertEqual(state["robot"]["ticks"],0)
        self.assertEqual(state["settings_changes"],0)
        self.assertFalse(state["robot"]["delivered"])

    def test_bad_request_preserves_state(self):
        self.act("reset")
        before=json.loads(self.get("/api/state"))
        for data in ({"action":"config","algorithm":"invalid"},{"action":"reset","scenario":"invalid"},{"action":"unknown"}):
            with self.assertRaises(HTTPError) as exc:
                self.act(**data)
            self.assertEqual(exc.exception.code,400)
            self.assertEqual(json.loads(self.get("/api/state")),before)

    def test_speed_changes_never_replan_and_reset_retains_settings(self):
        self.act("reset",scenario="standard",algorithm="A*",optimizer="Hill climbing",speed=6)
        for _ in range(15):
            before=self.act("step")
        self.assertTrue(before["robot"]["carrying"])
        after=self.act("config",speed=20)
        for k in ("robot","pending","path","order","trace","target","status","charging","initial_cost"):
            self.assertEqual(before[k],after[k],k)
        self.assertEqual(after["speed"],20)
        self.assertEqual(self.act("reset")["speed"],20)

    def test_ambiguous_or_invalid_patches_are_atomic(self):
        self.act("reset",scenario="standard",speed=7)
        before=self.act("step")
        for patch in ({"speed":False},{"speed":1.5},{"speed":0},{"speed":21},
                      {"speed":None},{"scenario":"custom","speed":1},{"seed":8},
                      {"reset":True},{"algorithm":"DFS","speed":-1}):
            with self.assertRaises(HTTPError):
                self.act("config",**patch)
            self.assertEqual(json.loads(self.get("/api/state")),before)
        with self.assertRaises(HTTPError):
            self.act("action",reset=True)
        self.assertEqual(json.loads(self.get("/api/state")),before)

    def test_snapshot_experiments_and_completed_settings(self):
        self.act("reset",scenario="weighted",algorithm="A*",optimizer="Hill climbing")
        snapshot=self.act("step")
        self.assertEqual(len(self.act("forecast")["rows"]),5)
        self.assertEqual(snapshot,json.loads(self.get("/api/state")))
        for _ in range(300):
            done=self.act("step")
            if done["status"]=="complete":
                break
        self.assertTrue(done["robot"]["delivered"])
        changed=self.act("config",speed=2,scenario="standard",algorithm="DFS",optimizer="FIFO")
        self.assertEqual(done["robot"],changed["robot"])
        self.assertEqual(done["trace"],changed["trace"])
        self.assertEqual(changed["status"],"complete")
        self.assertTrue(self.act("compare")["replay"])
        self.assertEqual(changed,self.act("step"))

    def test_concurrent_requests_are_serialized_on_server(self):
        from concurrent.futures import ThreadPoolExecutor
        self.act("reset",scenario="standard",algorithm="A*",optimizer="FIFO",speed=1)
        with ThreadPoolExecutor(max_workers=4) as pool:
            jobs=[pool.submit(self.act,"step") for _ in range(8)]
            jobs.extend(pool.submit(self.act,"config",**patch) for patch in
                        [{"speed":8},{"algorithm":"UCS"},{"optimizer":"Hill climbing"}])
            for task in jobs:
                task.result()
        state=json.loads(self.get("/api/state"))
        self.assertEqual(state["robot"]["distance"],8)
        self.assertEqual(state["speed"],8)
        self.assertEqual(state["algorithm"],"UCS")
        self.assertEqual(state["optimizer"],"Hill climbing")
        self.assertEqual(state["settings_changes"],3)

if __name__=="__main__":
    unittest.main()
