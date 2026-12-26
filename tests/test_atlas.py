"""Python AI, state preservation, optimization and safety regression tests."""
import itertools
import math
import unittest
from copy import deepcopy
from atlas.core import Warehouse, ALGORITHMS, SCENARIOS, search, compare_search, manhattan
from atlas.optimize import OPTIMIZERS, Objective, optimize, exact_reference
from atlas.simulation import Simulation
from atlas.regression import train

def finish(s):
    for _ in range(1000):
        if s.status in ("complete","blocked"):
            break
        s.step()
    return s

def progress(s):
    r=deepcopy(s.state()["robot"])
    r.pop("replans")
    return r,deepcopy(s.pending),deepcopy(s.trace),s.initial_cost

class SearchTests(unittest.TestCase):
    def test_weighted_path_distinction(self):
        w=Warehouse(width=5,height=3,rough={(1,1),(2,1),(3,1)})
        start,goal=(0,1),(4,1)
        self.assertEqual(search(w,start,goal,"BFS").steps,4)
        self.assertEqual(search(w,start,goal,"BFS").cost,10)
        self.assertEqual(search(w,start,goal,"UCS").cost,6)
        self.assertEqual(search(w,start,goal,"A*").cost,6)

    def test_all_paths_valid_and_astar_optimal(self):
        for scenario in SCENARIOS:
            w=Warehouse.scenario(scenario)
            for a,b in itertools.product([w.dock,w.charger,*w.packages.values()],repeat=2):
                ucs=search(w,a,b,"UCS").cost
                for name in ALGORITHMS:
                    r=search(w,a,b,name)
                    self.assertTrue(r.found)
                    self.assertEqual(r.path[0],a)
                    self.assertEqual(r.path[-1],b)
                    self.assertTrue(all(w.valid(p) for p in r.path))
                    self.assertTrue(all(manhattan(p,q)==1 for p,q in zip(r.path,r.path[1:])))
                    self.assertEqual(sum(w.cost(p) for p in r.path[1:]),r.cost)
                    self.assertEqual(len(r.expanded),len(set(r.expanded)))
                    self.assertGreaterEqual(r.cost,ucs)
                    if name=="A*":
                        self.assertEqual(r.cost,ucs)

    def test_unreachable_and_same_cell(self):
        w=Warehouse(width=3,height=3,shelves={(1,y) for y in range(3)})
        for name in ALGORITHMS:
            self.assertFalse(search(w,(0,1),(2,1),name).found)
            self.assertEqual(search(w,(0,1),(0,1),name).cost,0)
            self.assertFalse(search(w,(9,9),(0,1),name).found)
            self.assertFalse(search(w,(0,1),(1,1),name).found)

    def test_benchmark_metrics(self):
        w=Warehouse.scenario()
        rows=compare_search(w,w.dock,w.packages["P01"])
        self.assertEqual([r["algorithm"] for r in rows],list(ALGORITHMS))
        self.assertTrue(all(r["time_ms"]>=0 and r["peak_kb"]>0 for r in rows))

class OptimizationTests(unittest.TestCase):
    def test_permutation_and_exact_bound(self):
        for scenario in SCENARIOS:
            w=Warehouse.scenario(scenario)
            obj=Objective.from_warehouse(w,w.dock,w.packages)
            exact=exact_reference(obj)
            for name in OPTIMIZERS:
                row=optimize(obj,name)
                self.assertCountEqual(row["order"],obj.ids)
                self.assertEqual(row["cost"],obj.score(row["order"]))
                self.assertGreaterEqual(row["cost"],exact)
                self.assertLessEqual(row["cost"],row["initial"])
                self.assertTrue(all(a>=b for a,b in zip(row["history"],row["history"][1:])))
                self.assertEqual(row["history"],optimize(obj,name)["history"])

    def test_empty_or_unreachable(self):
        w=Warehouse.scenario()
        for name in OPTIMIZERS:
            self.assertEqual(optimize(Objective.from_warehouse(w,w.dock,{}),name)["cost"],0)
        w=Warehouse(width=3,height=3,dock=(0,0),charger=(0,1),packages={"X":(2,2)},shelves={(1,y) for y in range(3)})
        obj=Objective.from_warehouse(w,w.dock,w.packages)
        self.assertIsNone(optimize(obj)["cost"])
        self.assertIsNone(exact_reference(obj))

class SimulationTests(unittest.TestCase):
    def test_all_60_baseline_configurations(self):
        for scenario,alg,opt in itertools.product(SCENARIOS,ALGORITHMS,OPTIMIZERS):
            with self.subTest(scenario=scenario,alg=alg,opt=opt):
                s=finish(Simulation(scenario,alg,opt))
                r=s.robot
                self.assertEqual(s.status,"complete",s.rule)
                self.assertCountEqual(r.delivered,s.w.packages)
                self.assertFalse(r.carrying)
                self.assertEqual(r.position,s.w.dock)
                self.assertGreaterEqual(r.battery,0)
                self.assertEqual(r.ticks,r.energy+2*len(r.delivered)+2+8*r.recharges)

    def test_live_changes_after_pickup(self):
        s=Simulation()
        while not s.robot.carrying:
            s.step()
        robot=s.robot
        initial=progress(s)
        old_log=deepcopy(s.events)
        for settings in ({"algorithm":"BFS"},{"optimizer":"Genetic algorithm"},{"scenario":"weighted"},{"algorithm":"DFS"}):
            self.assertTrue(s.configure(**settings))
            self.assertIs(s.robot,robot)
            self.assertEqual(progress(s),initial)
            self.assertEqual(s.path[0],robot.position)
        self.assertEqual(robot.replans,4)
        self.assertEqual(s.events[:len(old_log)],old_log)
        self.assertEqual(s.settings_changes,4)
        self.assertEqual(finish(s).status,"complete")
        self.assertEqual(len(robot.delivered),5)

    def test_every_pair_of_algorithms_mid_mission(self):
        for a,b in itertools.product(ALGORITHMS,repeat=2):
            s=Simulation("weighted",a)
            for _ in range(8):
                s.step()
            before=progress(s)
            changed=s.configure(algorithm=b)
            self.assertEqual(changed,a!=b)
            self.assertEqual(progress(s),before)
            self.assertEqual(finish(s).status,"complete",s.rule)

    def test_change_during_charging_preserves_intent(self):
        s=Simulation("weighted")
        for _ in range(200):
            if s.charging:
                break
            s.step()
        self.assertTrue(s.charging)
        before=progress(s)
        s.configure(optimizer="Simulated annealing",algorithm="DFS")
        self.assertTrue(s.charging)
        self.assertEqual(s.destination,"CHARGE")
        self.assertEqual(s.last_algorithm,"UCS")
        self.assertEqual(progress(s),before)
        self.assertEqual(finish(s).status,"complete")

    def test_noop_and_completed_unchanged(self):
        s=Simulation()
        before=deepcopy(s.state())
        self.assertFalse(s.configure(algorithm="A*"))
        self.assertEqual(s.state(),before)
        finish(s)
        before=progress(s)
        replans=s.robot.replans
        s.configure(algorithm="UCS")
        self.assertEqual(s.status,"complete")
        self.assertEqual(progress(s),before)
        self.assertEqual(s.robot.replans,replans)

    def test_incompatible_layout_rejected_atomically(self):
        s=Simulation()
        s.robot.position=(6,5)  # valid standard cell, blocked in disruption
        before=deepcopy(s.state())
        with self.assertRaises(ValueError):
            s.configure(scenario="disruption")
        self.assertEqual(s.state(),before)
        with self.assertRaises(ValueError):
            s.configure(algorithm="invalid")
        self.assertEqual(s.state(),before)

    def test_manual_obstacles_persist_between_layouts(self):
        s=Simulation("disruption")
        s.toggle_obstacle((6,5))  # explicitly remove default blockage
        s.toggle_obstacle((0,0))
        s.configure(scenario="standard")
        s.configure(scenario="weighted")
        s.configure(scenario="disruption")
        self.assertNotIn((6,5),s.w.obstacles)
        self.assertIn((0,0),s.w.obstacles)
        self.assertEqual(finish(s).status,"complete")

    def test_dynamic_route(self):
        s=Simulation()
        blocked=s.path[2]
        s.toggle_obstacle(blocked)
        self.assertNotIn(blocked,s.path)
        self.assertEqual(s.robot.replans,1)
        self.assertEqual(finish(s).status,"complete")

    def test_block_and_recover(self):
        s=Simulation()
        for p in list(s.w.neighbors(s.w.dock)):
            s.toggle_obstacle(p)
        self.assertEqual(s.status,"blocked")
        s.toggle_obstacle(next(iter(s.w.obstacles)))
        self.assertEqual(s.status,"ready")
        self.assertEqual(finish(s).status,"complete")

    def test_protected_cells(self):
        s=Simulation()
        for p in (s.robot.position,s.w.charger,*s.pending.values(),next(iter(s.w.shelves)),(-1,0)):
            with self.assertRaises(ValueError):
                s.toggle_obstacle(p)

class ModelTests(unittest.TestCase):
    def test_holdout_and_reproducibility(self):
        m=train()
        self.assertEqual(m["training"],64)
        self.assertEqual(m["testing"],16)
        self.assertTrue(math.isfinite(m["slope"]))
        self.assertGreater(m["slope"],0)
        self.assertGreaterEqual(m["mae"],0)
        self.assertLessEqual(m["r2"],1)
        self.assertEqual(m,train())
if __name__=="__main__":
    unittest.main()
