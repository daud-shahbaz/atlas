"""A finite zero-sum game. The blocker maximizes trip cost, the robot minimizes it."""
from copy import deepcopy
from math import inf
import json
from atlas.core import Warehouse, search


def minimax(w, start, goal, candidates, rounds=2, prune=True):
    """Each round places one temporary-to-the-game barrier then makes one move.
    Leaf evaluation = weighted moves made + exact remaining travel cost.
    """
    board = deepcopy(w)
    seen = cuts = 0

    def visit(p, left, attack, spent, alpha, beta):
        nonlocal seen, cuts
        seen += 1
        if left == 0 or p == goal:
            cost = search(board,p,goal,"UCS").cost
            return (inf if cost is None else spent+cost), []
        if attack:
            actions = [q for q in candidates if q not in (p,goal) and board.valid(q)] + [None]
        else:
            actions = list(board.neighbors(p))
            if not actions:
                return inf, []
        best, line = None, []
        for q in actions:
            if attack:
                if q is not None:
                    board.obstacles.add(q)
                value, rest = visit(p,left,False,spent,alpha,beta)
                if q is not None:
                    board.obstacles.remove(q)
            else:
                value, rest = visit(q,left-1,True,spent+board.cost(q),alpha,beta)
            if best is None or (value > best if attack else value < best):
                best, line = value, [("block" if attack else "move", q), *rest]
            if attack:
                alpha = max(alpha,best)
            else:
                beta = min(beta,best)
            if prune and alpha >= beta:
                cuts += 1
                break
        return best, line

    value, line = visit(start,rounds,True,0,-inf,inf)
    return dict(cost=None if value == inf else value, blocked=value == inf,
                actions=line, nodes=seen, cutoffs=cuts, pruning=prune)


if __name__ == "__main__":
    w = Warehouse.scenario()
    cells = [(x,9) for x in range(2,7)] + [(2,10),(3,10)]
    for flag in (False,True):
        print(json.dumps(minimax(w,w.dock,w.packages["P03"],cells,prune=flag)))
