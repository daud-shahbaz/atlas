"""Prioritized space-time BFS for independent robot trips at one cell per turn."""
from collections import deque
import json
from atlas.core import Warehouse


def coordinate(w, jobs, horizon=80):
    """Reserve every vertex and directed edge. Arrived agents stay at their goals."""
    occupied, edges, routes = set(), set(), []
    for start, goal in jobs:
        if not (w.valid(start) and w.valid(goal)) or (start,0) in occupied:
            raise ValueError("Invalid or occupied start/goal.")
        frontier = deque([(start,0)])
        parent = {(start,0):None}
        while frontier:
            p,t = frontier.popleft()
            if p == goal and all((p,k) not in occupied for k in range(t,horizon+1)):
                break
            if t >= horizon:
                continue
            for q in [*w.neighbors(p),p]:  # waiting is a legal turn
                node = (q,t+1)
                if node in parent or node in occupied or (q,p,t) in edges:
                    continue
                parent[node] = (p,t)
                frontier.append(node)
        else:
            raise ValueError("No conflict-free plan for this priority and horizon.")
        node, route = (p,t), []
        while node is not None:
            route.append(node[0])
            node = parent[node]
        route.reverse()
        routes.append(route)
        for k in range(horizon+1):
            occupied.add((route[min(k,t)],k))
        edges.update((a,b,i) for i,(a,b) in enumerate(zip(route,route[1:])))
    return routes


if __name__ == "__main__":
    print(json.dumps(coordinate(Warehouse.scenario(), [
        ((1,9),(14,9)), ((14,9),(1,9)), ((6,11),(6,0))]),indent=1))
