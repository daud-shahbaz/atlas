"""Steepest descent among sampled shelf relocations with fixed shelf count."""
from copy import deepcopy
import argparse
import random
from atlas.core import Warehouse
from atlas.optimize import Objective, exact_reference
from .layouts import load, save, validate


def improve(layout, seed=42, rounds=3, budget=140):
    rng = random.Random(seed)
    w = deepcopy(layout)

    def score(board):
        validate(board)
        return exact_reference(Objective.from_warehouse(board,board.dock,board.packages))

    cost = score(w)
    history = [cost]
    for _ in range(rounds):
        free = [(x,y) for x in range(w.width) for y in range(w.height)
                if w.valid((x,y)) and (x,y) not in {w.dock,w.charger,*w.packages.values(),*w.rough}]
        if not free or not w.shelves:
            break
        best = w
        for _ in range(budget):
            trial = deepcopy(w)
            trial.shelves.remove(rng.choice(sorted(w.shelves)))
            trial.shelves.add(rng.choice(free))
            try:
                new = score(trial)
            except ValueError:
                continue
            if new < cost:
                best, cost = trial, new
        if best is w:
            break
        w = best
        history.append(cost)
    return w,history


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output")
    p.add_argument("--input")
    args = p.parse_args()
    w,history = improve(load(args.input) if args.input else Warehouse.scenario("weighted"))
    save(w,args.output)
    print("Best cost by accepted move",history)
