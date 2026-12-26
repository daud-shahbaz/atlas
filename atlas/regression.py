"""Fit duration from the initial UCS tour cost. Labels come from full A* runs."""
from itertools import permutations
from math import sqrt
import random
from .core import Warehouse, SCENARIOS
from .simulation import Simulation


def train(seed=42, samples=80):
    rng = random.Random(seed)
    ids = list(Warehouse.scenario().packages)
    cases = [(layout, order) for layout in SCENARIOS
             for n in range(1, len(ids)+1) for order in permutations(ids, n)]
    if not 10 <= samples <= len(cases):
        raise ValueError("Use between 10 and 975 distinct missions.")
    data = []
    for layout, order in rng.sample(cases, samples):
        w = Warehouse.scenario(layout)
        w.packages = {k: w.packages[k] for k in order}
        sim = Simulation("custom", "A*", "FIFO", custom=w)
        for _ in range(1000):
            if sim.status != "ready":
                break
            sim.step()
        if sim.status != "complete":
            raise RuntimeError(f"Incomplete training case {layout} {order}")
        data.append(dict(layout=layout, order=order, cost=sim.initial_cost,
                         ticks=sim.robot.ticks, charges=sim.robot.recharges))
    split = int(len(data)*.8)
    tr, te = data[:split], data[split:]
    mx = sum(r["cost"] for r in tr)/len(tr)
    my = sum(r["ticks"] for r in tr)/len(tr)
    variance = sum((r["cost"]-mx)**2 for r in tr)
    slope = sum((r["cost"]-mx)*(r["ticks"]-my) for r in tr)/variance if variance else 0
    intercept = my-slope*mx
    errors = [r["ticks"]-(slope*r["cost"]+intercept) for r in te]
    avg = sum(r["ticks"] for r in te)/len(te)
    sst = sum((r["ticks"]-avg)**2 for r in te)
    sse = sum(e*e for e in errors)
    return dict(slope=slope, intercept=intercept,
                mae=round(sum(map(abs,errors))/len(te),3),
                rmse=round(sqrt(sse/len(te)),3),
                baseline_mae=round(sum(abs(r["ticks"]-my) for r in te)/len(te),3),
                r2=round(1-sse/sst,4) if sst else None,
                min_cost=min(r["cost"] for r in tr), max_cost=max(r["cost"] for r in tr),
                training=len(tr), testing=len(te), data=data)
