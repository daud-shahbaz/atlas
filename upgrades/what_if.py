"""Branch from any live snapshot and replay candidate pathfinders to termination."""
from copy import deepcopy
from atlas.core import ALGORITHMS


def forecast(sim, **patch):
    branch = deepcopy(sim)
    branch.configure(**patch)
    for _ in range(2000):
        if branch.status != "ready":
            break
        branch.step()
    r, base = branch.robot, sim.robot
    return dict(algorithm=branch.algorithm, optimizer=branch.optimizer,
                status="limit" if branch.status == "ready" else branch.status,
                ticks=r.ticks-base.ticks, energy=r.energy-base.energy,
                moves=r.distance-base.distance, charges=r.recharges-base.recharges,
                delivered=len(r.delivered), reason=branch.rule)


def alternatives(sim):
    return [forecast(sim, algorithm=a) for a in ALGORITHMS]


if __name__ == "__main__":
    from atlas.simulation import Simulation
    import json
    print(json.dumps(alternatives(Simulation("weighted")), indent=2))
