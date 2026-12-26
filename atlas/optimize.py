"""Permutation optimization using identical precomputed UCS leg costs."""
from __future__ import annotations
from dataclasses import dataclass
from itertools import combinations, permutations
import math
import random
from time import perf_counter_ns
from .core import Warehouse, Point, search

OPTIMIZERS = ("FIFO","Hill climbing","Simulated annealing","Genetic algorithm")

@dataclass
class Objective:
    ids: list[str]
    distances: dict[tuple[str,str],float]

    @classmethod
    def from_warehouse(cls, w: Warehouse, start: Point, packages: dict[str, Point]):
        locations = {"START":start,**packages,"DOCK":w.dock}
        distances = {}
        for a,p in locations.items():
            for b,q in locations.items():
                if a == "DOCK" or b == "START" or a == b:
                    continue
                r = search(w,p,q,"UCS")
                distances[a,b] = r.cost if r.found else math.inf
        return cls(list(packages),distances)

    def score(self, order):
        tour = ["START",*order,"DOCK"]
        return sum(self.distances[a,b] for a,b in zip(tour,tour[1:]))

def optimize(obj: Objective, method="Hill climbing", seed=42, iterations=100):
    if method not in OPTIMIZERS:
        raise ValueError("Unknown optimizer")
    rng=random.Random(seed)
    order=obj.ids[:]
    initial=obj.score(order)
    t=perf_counter_ns()
    evaluations=0

    def score(s):
        nonlocal evaluations
        evaluations+=1
        return obj.score(s)

    def swap(s,i,j):
        result=s[:]
        result[i],result[j]=result[j],result[i]
        return result

    current=order[:]
    current_cost=score(current)
    best=current[:]
    best_cost=current_cost
    history=[best_cost]
    n=len(order)
    # In an undirected-connectivity grid, if one leg is unreachable, no
    # permutation can connect all the points. Report it without fake costs.
    if math.isinf(initial):
        return dict(algorithm=method,order=order,cost=None,initial=None,history=[],evaluations=evaluations,time_ms=round((perf_counter_ns()-t)/1e6,4))
    if n>=2 and method=="Hill climbing":
        for _ in range(iterations):
            candidates=[(score(q),q) for i,j in combinations(range(n),2) for q in [swap(current,i,j)]]
            cost,candidate=min(candidates,key=lambda pair:pair[0])
            if cost>=current_cost:
                break
            current,current_cost=candidate,cost
            best,best_cost=current[:],current_cost
            history.append(best_cost)
    elif n>=2 and method=="Simulated annealing":
        temperature=max(2.0,initial/3)
        for _ in range(iterations):
            i,j=rng.sample(range(n),2)
            candidate=swap(current,i,j)
            cost=score(candidate)
            if cost<=current_cost or rng.random()<math.exp((current_cost-cost)/temperature):
                current,current_cost=candidate,cost
            if current_cost<best_cost:
                best,best_cost=current[:],current_cost
            history.append(best_cost)
            temperature=max(.02,temperature*.95)
    elif n>=2 and method=="Genetic algorithm":
        size=24
        population=[order[:]]+[rng.sample(order,n) for _ in range(size-1)]

        def crossover(a,b):
            i,j=sorted(rng.sample(range(n),2))
            child=[None]*n
            child[i:j+1]=a[i:j+1]
            remainder=iter(x for x in b if x not in child)
            return [next(remainder) if x is None else x for x in child]

        for _ in range(iterations):
            ranked=sorted(((score(p),p) for p in population),key=lambda pair:pair[0])
            cost,candidate=ranked[0]
            if cost<best_cost:
                best,best_cost=candidate[:],cost
            history.append(best_cost)
            population=[p[:] for _,p in ranked[:4]]
            pool=[p for _,p in ranked[:12]]
            while len(population)<size:
                child=crossover(*rng.sample(pool,2))
                if rng.random()<.25:
                    child=swap(child,*rng.sample(range(n),2))
                population.append(child)
    return dict(algorithm=method,order=best,cost=best_cost,initial=initial,history=history,
                evaluations=evaluations,time_ms=round((perf_counter_ns()-t)/1e6,4))

def compare_optimization(obj,seed=42):
    return [optimize(obj,m,seed) for m in OPTIMIZERS]

def exact_reference(obj):
    """Exhaustive ground truth for small cases; not the operational optimizer."""
    if len(obj.ids)>8:
        return None
    cost=min(obj.score(p) for p in permutations(obj.ids))
    return None if math.isinf(cost) else cost
