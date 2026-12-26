"""Typed warehouse model and five graph-search implementations."""
from __future__ import annotations
from collections import deque
from dataclasses import dataclass, field
import heapq
from itertools import count
from statistics import median
from time import perf_counter_ns
import tracemalloc

Point = tuple[int, int]
ALGORITHMS = ("BFS", "DFS", "UCS", "Greedy", "A*")
SCENARIOS = ("standard", "weighted", "disruption")

@dataclass
class Warehouse:
    width: int = 16
    height: int = 12
    shelves: set[Point] = field(default_factory=set)
    rough: set[Point] = field(default_factory=set)
    obstacles: set[Point] = field(default_factory=set)
    dock: Point = (1, 10)
    charger: Point = (1, 1)
    packages: dict[str, Point] = field(default_factory=dict)

    @classmethod
    def scenario(cls, name="standard") -> Warehouse:
        if name not in SCENARIOS:
            raise ValueError("Unknown warehouse layout")
        w = cls()
        w.shelves = {(x,y) for x in (3,4,7,8,11,12) for y in (2,3,4,6,7,8)}
        w.packages = {"P01":(5,2),"P02":(10,4),"P03":(13,8),"P04":(6,8),"P05":(9,1)}
        w.rough = {(x,5) for x in range(5,14)} | {(14,y) for y in range(5,10)}
        if name == "weighted":
            w.rough |= {(2,y) for y in range(2,10)} | {(x,9) for x in range(3,13)} | {(9,y) for y in range(2,9)}
        if name == "disruption":
            w.obstacles = {(6,5),(10,5),(13,6),(5,9)}
        w.rough -= w.shelves | {w.dock,w.charger} | set(w.packages.values())
        return w

    def valid(self, p: Point) -> bool:
        x,y = p
        return 0 <= x < self.width and 0 <= y < self.height and p not in self.shelves and p not in self.obstacles

    def neighbors(self, p: Point):
        x,y = p
        for q in ((x+1,y),(x,y-1),(x-1,y),(x,y+1)):
            if self.valid(q):
                yield q

    def cost(self, p: Point) -> int:
        return 3 if p in self.rough else 1

@dataclass
class SearchResult:
    path: list[Point]
    expanded: list[Point]
    cost: int | None

    @property
    def found(self):
        return bool(self.path)

    @property
    def steps(self):
        return len(self.path)-1 if self.found else None

def manhattan(a: Point, b: Point) -> int:
    return abs(a[0]-b[0])+abs(a[1]-b[1])

def search(w: Warehouse, start: Point, goal: Point, algorithm="A*") -> SearchResult:
    """Graph search on four-neighbor grid. Weighted cost is paid on entry."""
    if algorithm not in ALGORITHMS:
        raise ValueError("Unknown search algorithm")
    if not w.valid(start) or not w.valid(goal):
        return SearchResult([], [], None)
    parents = {start: None}
    g = {start: 0}
    expanded = []
    if algorithm in ("BFS","DFS"):
        frontier = deque([start])
        while frontier:
            p = frontier.popleft() if algorithm == "BFS" else frontier.pop()
            expanded.append(p)
            if p == goal:
                break
            neighbors = list(w.neighbors(p))
            if algorithm == "DFS":
                neighbors.reverse()
            for q in neighbors:
                if q not in parents:
                    parents[q] = p
                    g[q] = g[p]+w.cost(q)
                    frontier.append(q)
        else:
            return SearchResult([], expanded, None)
    else:
        serial = count()
        def priority(p, cost):
            if algorithm == "UCS":
                return cost
            if algorithm == "Greedy":
                return manhattan(p,goal)
            return cost+manhattan(p,goal)
        frontier = [(priority(start,0),next(serial),0,start)]
        closed = set()
        while frontier:
            _,_,cost,p = heapq.heappop(frontier)
            if p in closed or cost != g[p]:
                continue
            closed.add(p)
            expanded.append(p)
            if p == goal:
                break
            for q in w.neighbors(p):
                new_cost = cost+w.cost(q)
                if q not in closed and (q not in g or (algorithm != "Greedy" and new_cost < g[q])):
                    g[q] = new_cost
                    parents[q] = p
                    heapq.heappush(frontier,(priority(q,new_cost),next(serial),new_cost,q))
        else:
            return SearchResult([], expanded, None)
    path = [goal]
    while parents[path[-1]] is not None:
        path.append(parents[path[-1]])
    path.reverse()
    return SearchResult(path, expanded, sum(w.cost(p) for p in path[1:]))

def compare_search(w, start, goal, repeats=7):
    """Measure time and tracemalloc peak separately, not process-wide RAM."""
    rows = []
    for name in ALGORITHMS:
        times = []
        for _ in range(repeats):
            t = perf_counter_ns()
            result = search(w,start,goal,name)
            times.append((perf_counter_ns()-t)/1e6)
        tracemalloc.start()
        try:
            search(w,start,goal,name)
            _,peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        rows.append(dict(algorithm=name,found=result.found,cost=result.cost,steps=result.steps,
                         expanded=len(result.expanded),time_ms=round(median(times),4),
                         peak_kb=round(peak/1024,2),path=result.path,visited=result.expanded))
    return rows
