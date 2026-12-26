"""Independent checks of per-step accounting, regression errors and safety."""
from copy import deepcopy
from itertools import product
from math import sqrt
import unittest
from atlas.core import ALGORITHMS,SCENARIOS,manhattan
from atlas.optimize import OPTIMIZERS
from atlas.regression import train
from atlas.simulation import Simulation


class Invariants(unittest.TestCase):
    def test_every_move_and_manifest(self):
        for scenario,algorithm,optimizer in product(SCENARIOS,ALGORITHMS,OPTIMIZERS):
            with self.subTest(scenario=scenario,algorithm=algorithm,optimizer=optimizer):
                s = Simulation(scenario,algorithm,optimizer)
                r = s.robot
                for _ in range(400):
                    if s.status != "ready":
                        break
                    old,energy = r.position,r.energy
                    s.step()
                    self.assertTrue(s.w.valid(r.position))
                    self.assertLessEqual(manhattan(old,r.position),1)
                    self.assertEqual(r.energy-energy,0 if old==r.position else s.w.cost(r.position))
                    self.assertTrue(0 <= r.battery <= 65)
                    self.assertEqual(r.distance,len(s.trace))
                    self.assertCountEqual([*s.pending,*r.carrying,*r.delivered],s.w.packages)
                    self.assertCountEqual(s.order,s.pending)
                    self.assertEqual(r.ticks,r.energy+2*(len(r.carrying)+len(r.delivered))
                                     +8*r.recharges+2*bool(r.delivered))
                self.assertEqual(s.status,"complete")

    def test_guard_overrides_expensive_search(self):
        s = Simulation("weighted","DFS")
        self.assertEqual(s.last_algorithm,"UCS")
        self.assertIn("budget",s.rule)
        self.assertEqual(s.algorithm,"DFS")

    def test_low_charge_and_restoration(self):
        s = Simulation("weighted")
        while not s.charging and s.status=="ready":
            s.step()
        self.assertTrue(s.charging)
        before = deepcopy(s.state())
        s.configure(speed=1,scenario="standard",algorithm="Greedy",optimizer="FIFO")
        self.assertTrue(s.charging)
        for key,val in before["robot"].items():
            if key!="replans":
                self.assertEqual(val,s.state()["robot"][key])
        self.assertEqual(s.trace,before["trace"])
        for _ in range(100):
            if not s.charging:
                break
            s.step()
        self.assertEqual(s.robot.position,s.w.charger)
        self.assertEqual(s.robot.battery,65)
        self.assertEqual(s.robot.recharges,1)

    def test_independent_held_out_errors(self):
        m = train()
        rows = m["data"]
        self.assertEqual(len({(x["layout"],tuple(x["order"])) for x in rows}),80)
        test = rows[m["training"]:]
        errors = [x["ticks"]-m["slope"]*x["cost"]-m["intercept"] for x in test]
        self.assertAlmostEqual(m["mae"],sum(map(abs,errors))/16,delta=.00051)
        self.assertAlmostEqual(m["rmse"],sqrt(sum(e**2 for e in errors)/16),delta=.00051)
        self.assertLess(m["mae"],m["baseline_mae"])
