"""Generate genuine measured CSV and model metrics."""
import csv
import json
import platform
from pathlib import Path
from .simulation import Simulation
from .core import ALGORITHMS, Warehouse, SCENARIOS, compare_search
from .optimize import OPTIMIZERS, Objective, compare_optimization, exact_reference
from .regression import train

def run(out="results"):
    folder=Path(out)
    folder.mkdir(parents=True,exist_ok=True)
    searches=[]
    orders=[]
    convergence=[]
    missions=[]
    for scenario in SCENARIOS:
        w=Warehouse.scenario(scenario)
        for id,goal in w.packages.items():
            for row in compare_search(w,w.dock,goal):
                searches.append({"scenario":scenario,"goal":id,**{k:v for k,v in row.items() if k not in ("path","visited")}})
        obj=Objective.from_warehouse(w,w.dock,w.packages)
        for seed in (42,43,44):
            for row in compare_optimization(obj,seed):
                for i,cost in enumerate(row["history"]):
                    convergence.append(dict(scenario=scenario, seed=seed, algorithm=row["algorithm"],
                                            iteration=i, best_cost=cost))
                orders.append({"scenario":scenario,"seed":seed,"exact_cost":exact_reference(obj),
                               **{k:v for k,v in row.items() if k!="history"}})
        for alg in ALGORITHMS:
            for method in OPTIMIZERS:
                sim = Simulation(scenario, alg, method)
                for _ in range(1000):
                    if sim.status != "ready":
                        break
                    sim.step()
                r = sim.robot
                missions.append(dict(scenario=scenario, algorithm=alg, optimizer=method,
                                     status=sim.status, initial_cost=sim.initial_cost, moves=r.distance,
                                     energy=r.energy, ticks=r.ticks, charges=r.recharges,
                                     delivered=len(r.delivered), remaining_battery=r.battery))
    for name,rows in (("search.csv",searches),("optimization.csv",orders),
                      ("convergence.csv",convergence),("missions.csv",missions)):
        with (folder/name).open("w",newline="",encoding="utf-8") as f:
            writer=csv.DictWriter(f,fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)
    (folder/"regression.json").write_text(json.dumps(train(),indent=2),encoding="utf-8")
    (folder/"run_info.json").write_text(json.dumps({"python":platform.python_version(),"platform":platform.platform(),
        "search_repeats":7,"optimization_seeds":[42,43,44],"regression_seed":42},indent=2),encoding="utf-8")
    print(f"Wrote {len(searches)} search and {len(orders)} optimization rows, 60 missions and convergence histories to {folder.resolve()}")

if __name__=="__main__":
    run()
