"""Extensions are isolated experiments. Two tests require optional local tools."""
import importlib.util
from copy import deepcopy
from pathlib import Path
import shutil
import tempfile
import unittest
from atlas.core import Warehouse, manhattan
from atlas.simulation import Simulation
from upgrades.fleet import coordinate
from upgrades.layouts import load,save,validate
from upgrades.redesign import improve
from upgrades.registration import register
from upgrades.stress import minimax
from upgrades.vision import recognize
from upgrades.what_if import alternatives,forecast

EX = Path(__file__).resolve().parent.parent / "examples"


class UpgradeTests(unittest.TestCase):
    def test_saved_layout_round_trip(self):
        w = load(EX/"custom.json")
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)/"layout.json"
            save(w,out)
            self.assertEqual(load(out),w)
            with self.assertRaises(FileExistsError):
                save(w,out)
        w.packages["P09"] = w.dock
        with self.assertRaises(ValueError):
            validate(w)

    def test_custom_missions(self):
        for path in EX.glob("*.json"):
            w = load(path)
            with self.subTest(path=path):
                s = Simulation("custom",custom=w)
                self.assertEqual(forecast(s)["delivered"],len(w.packages))
                self.assertEqual(s.robot.ticks,0)
                self.assertEqual(w,s.w)

    def test_incompatible_custom_does_not_clear(self):
        sim = Simulation("custom",custom=load(EX/"registered.json"))
        sim.step()
        before = deepcopy(sim.state())
        with self.assertRaises(ValueError):
            sim.configure(scenario="weighted",speed=20)
        self.assertEqual(sim.state(),before)

    def test_traffic_vertex_edge_and_goal_reservations(self):
        w = Warehouse.scenario()
        jobs = [((1,9),(14,9)), ((14,9),(1,9)), ((6,11),(6,0))]
        paths = coordinate(w,jobs)
        for path,(a,b) in zip(paths,jobs):
            self.assertEqual((path[0],path[-1]),(a,b))
            self.assertTrue(all(w.valid(q) for q in path))
            self.assertTrue(all(manhattan(x,y)<=1 for x,y in zip(path,path[1:])))
        previous = []
        for t in range(max(map(len,paths))+4):
            pos = [route[min(t,len(route)-1)] for route in paths]
            self.assertEqual(len(set(pos)),len(paths))
            for i,a in enumerate(previous):
                for j,b in enumerate(previous):
                    self.assertFalse(i!=j and a==pos[j] and b==pos[i])
            previous = pos

    def test_impossible_corridor(self):
        w = Warehouse(width=2,height=1)
        with self.assertRaises(ValueError):
            coordinate(w,[((0,0),(1,0)),((1,0),(0,0))],horizon=4)

    def test_minimax_matches_pruned(self):
        w = Warehouse.scenario()
        cells = [(x,9) for x in range(2,7)] + [(2,10),(3,10)]
        a,b = [minimax(w,w.dock,w.packages["P03"],cells,prune=p) for p in [False,True]]
        self.assertEqual(a["cost"],b["cost"])
        self.assertEqual(b["cost"],16)
        self.assertLess(b["nodes"],a["nodes"])
        self.assertGreater(b["cutoffs"],0)
        self.assertFalse(w.obstacles)

    def test_layout_search(self):
        w = Warehouse.scenario("weighted")
        new,history = improve(w)
        self.assertEqual(history[0],56)
        self.assertLess(history[-1],history[0])
        self.assertEqual(len(new.shelves),len(w.shelves))
        self.assertEqual(new.packages,w.packages)
        self.assertEqual(validate(new),load(EX/"redesigned.json"))

    def test_branches_do_not_change_original(self):
        sim = Simulation("weighted")
        for _ in range(16):
            sim.step()
        old = deepcopy(sim.state())
        rows = alternatives(sim)
        self.assertEqual(len(rows),5)
        self.assertEqual(sim.state(),old)
        self.assertTrue(all(r["status"]=="complete" for r in rows))
        while sim.status=="ready":
            sim.step()
        self.assertEqual(rows[-1]["ticks"],sim.robot.ticks-old["robot"]["ticks"])

    @unittest.skipUnless(importlib.util.find_spec("PIL"),"Optional Pillow missing")
    def test_floorplan(self):
        w = recognize(EX/"plan.png")
        original = load(EX/"custom.json")
        self.assertEqual(set(w.packages.values()),set(original.packages.values()))
        for attr in ["shelves","rough","obstacles","dock","charger"]:
            self.assertEqual(getattr(w,attr),getattr(original,attr))
        self.assertEqual(w,load(EX/"recognized.json"))

    @unittest.skipUnless(shutil.which("tesseract"),"Optional local Tesseract missing")
    def test_ocr_and_duplicate_rejection(self):
        original = load(EX/"custom.json")
        new,code = register(original,EX/"label.png",(2,6))
        self.assertEqual(code,"P06")
        self.assertEqual(new,load(EX/"registered.json"))
        self.assertNotIn("P06",original.packages)
        with self.assertRaises(ValueError):
            register(new,EX/"label.png",(2,5))
