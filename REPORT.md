# ATLAS

Intelligent Warehouse Automation System

Abdul Muizz and Daud · COMSATS University Islamabad

## 1. Mission and findings

A warehouse robot must pick up five parcels and return the batch to a delivery dock. A short route can cross costly terrain. An efficient pickup order can still force a charging detour. ATLAS separates these decisions so a student can change one method while observing the same mission.

### Experimental setup

The simulator uses a 16 × 12 grid, four legal directions and three preset layouts. Shelves and obstacles block movement. Entering ordinary floor costs one energy unit and one tick. Striped terrain costs three of each. Every package has a distinct ID. The robot collects only its active target and carries the full batch to the dock.

### Main result

All 60 preset combinations completed delivery with seed 42. Across 15 dock-to-package problems, A* and UCS agreed on optimal cost every time. A* expanded 42.6 nodes on average, compared with 93.7 for UCS. The standard A* mission fell from 92 ticks with FIFO to 62 ticks with hill climbing.

### Scope of the evidence

The results describe small deterministic simulations. The model has no physical sensors, payload limit or uncertainty in motion. A separate set of Python experiments covers traffic, layout changes, image inputs and adversarial play. Their limits are documented in UPGRADES.md.

## 2. Agent and state design

The robot observes a known grid, package manifest, position and remaining charge. Its actions are cardinal movement, pickup, batch unloading and charging. A human can edit obstacles between moves. With no edits the world is deterministic. The planner refreshes its route after a map change.

### What survives a change

A frozen configuration describes the search method, optimizer, layout, playback speed and seed. The mutable mission owns the active robot, cargo, deliveries, cost counters, trace and pending work. A settings change validates the whole candidate before committing. Speed changes only playback. A new pathfinder recomputes the current leg. A new optimizer or compatible map also recomputes the pending tour.

The browser queues requests in order. Python protects shared state with a lock and serializes each snapshot before releasing it. POST /api/config updates the existing mission. POST /api/reset creates a new one. The server rejects a live layout change that moves required stations or packages or blocks the robot. Explicit obstacle overrides survive compatible changes.

### Battery rules

Let L be the selected travel cost to the next target, C the UCS cost from there to the charger and B the current battery. The rule accepts the leg when L + C + 2 ≤ B. Otherwise it tries the cheapest UCS leg under the same bound, then prioritizes charging. The same rule applies to the dock. If no feasible plan exists, the agent stops and displays its reason.

Charging restores the battery to 65 and takes eight ticks. A pickup takes two ticks. Unloading the batch takes another two. A blocked mission can recover after an edit. A new obstacle can invalidate an earlier safety calculation, which is why the controller replans.

### Worked example

In the weighted A* run with hill climbing, five pickups consume ten handling ticks. The robot moves 58 times and uses 70 energy units, including the detour to recharge once. Its elapsed time is 70 + 10 + 8 + 2 = 90 ticks. Battery remaining is 56 because the last nine units were spent after the recharge.

## 3. Search performance

The search state is a cell. A parent map reconstructs the route to the goal. BFS removes the oldest frontier entry. DFS removes the newest. UCS selects the smallest accumulated cost g. Greedy best-first selects the smallest estimated distance h. A* selects the smallest g + h. The heap uses a serial counter to break ties deterministically.

Manhattan distance is the sum of horizontal and vertical offsets. Each legal step can reduce that sum by at most one and costs at least one. Therefore h is consistent and never overestimates the remaining cost. A* can close an expanded cell safely. UCS gives an independent minimum-cost reference with no heuristic.

### Measured means over 15 tasks per method

| Search | Cost | Expanded | Time (ms) | Peak (KiB) |
|---|---|---|---|---|
| BFS | 15.53 | 94.13 | 0.1319 | 12.05 |
| DFS | 54.20 | 91.33 | 0.1370 | 12.57 |
| UCS | 14.07 | 93.73 | 0.1578 | 18.09 |
| Greedy | 15.80 | 14.40 | 0.0334 | 5.67 |
| A* | 14.07 | 42.60 | 0.0869 | 9.33 |

Each layout contributes five dock-to-package queries. Expanded counts include the goal. Each timing is the median of seven calls to search measured with perf_counter_ns. The table averages those medians. A separate run measures peak Python allocations with tracemalloc. Process memory, UI rendering, optimization and network latency are excluded. The recorded run used Python 3.12.16 on Linux x86-64.

### Why fewer moves can cost more

On the weighted map, BFS reaches P01 in 12 moves for cost 16. A* takes 14 moves for cost 14. For P05 both take 17 moves, yet BFS costs 33 and A* costs 17. Greedy expands the fewest cells on average in this sample but can cross expensive terrain. DFS is particularly sensitive to neighbor order.

### Computational cost

BFS and DFS take O(V + E) time and O(V) auxiliary space on this graph. Heap-based methods take up to O((V + E) log V) time on this bounded-degree grid. The frontier and visited records require O(V) space here. V counts reachable cells and E counts directed moves.

## 4. Pickup order and convergence

ATLAS computes a directed matrix of UCS leg costs between the current cell, remaining parcels and dock. A candidate permutation is scored by summing travel from the current cell through each package and back to the dock. Scoring takes linear time in the number of parcels. Entry costs make the directed representation useful when the current floor is weighted.

### Search over permutations

Hill climbing evaluates all pair swaps and accepts the best strict improvement. It stops at a local minimum. Simulated annealing proposes random swaps. A worse move of extra cost d is accepted with probability exp(−d/T). The initial temperature is the larger of 2 and one third of the starting cost. It cools by a factor of 0.95 per proposal, down to 0.02.

The genetic algorithm scores 24 permutations per generation. Four elites survive. Parents come from the best twelve. A child keeps a segment of one parent and fills missing IDs in the other parent’s order. A swap mutation occurs with probability 0.25. Both stochastic methods use a local seeded generator and run for 100 iterations.

### Nine trials per method across three layouts and seeds 42–44

| Method | Mean cost | Exact hits | Scores | Mean ms |
|---|---|---|---|---|
| FIFO | 76.00 | 0 / 9 | 1 | 0.0062 |
| Hill climbing | 52.67 | 9 / 9 | 41 | 0.0530 |
| Annealing | 52.67 | 9 / 9 | 101 | 0.3285 |
| Genetic | 52.67 | 9 / 9 | 2,401 | 12.3860 |

Scores count instrumented objective evaluations, including the initial candidate. Timings exclude the shared distance matrix and the exhaustive audit. With five packages, checking 5! = 120 permutations gives exact costs of 50, 56 and 52 on the standard, weighted and disrupted maps. Exhaustive search is limited to eight parcels. Repeating deterministic methods across seeds does not create independent evidence.

### What convergence tells us

For standard seed 42, hill climbing improves from 72 to 62, 56 and 50. Annealing first reaches 50 on proposal ten. The genetic method finds 50 in its first evaluated generation. Each iteration has a different cost. These results favor hill climbing on this small workload. They do not establish global optimality for larger problems.

## 5. Prediction and validation

The runtime model predicts simulated ticks from the original UCS tour cost x. Training uses 80 distinct layout and ordered-package combinations sampled without replacement using seed 42. Each row comes from an A* run with a fixed FIFO manifest of one to five packages. Its label includes actual charging detours, movement and handling. The first 64 sampled cases fit the line and the final 16 evaluate it.

### Ordinary least squares

The slope equals the sum of centered x times centered duration divided by the sum of squared centered x. The intercept is mean duration minus slope times mean x. Both means come from training data only. The fitted equation is predicted ticks = 1.7041 × cost − 21.1170. The dashboard suppresses estimates outside the observed training range of 30 to 82 cost units.

| Held-out metric | Value | Meaning |
|---|---|---|
| MAE | 5.549 ticks | Mean absolute error |
| RMSE | 7.309 ticks | Larger misses receive more weight |
| R² | 0.9033 | Variation explained on this test split |
| Baseline MAE | 22.172 ticks | Always predict the training mean |

The model cannot see the exact recharge location, later edits or a change to DFS. On the weighted map, A* with hill climbing and with the genetic method both plan cost 56. The actual durations are 90 and 92 ticks. The single-feature model gives both the same estimate. The data shares layouts across splits, so generalization to an unseen warehouse remains untested.

### Verification and reproducibility

The 38 Python tests cover graph paths, state protection, API commands, optimization bounds, charging and the separate upgrades. The JavaScript integration run used the real local server, a simulated DOM and native Canvas. The browser connection was unavailable for a full visual end-to-end check. Windows launcher behavior also remains unverified.

Run python -m atlas.benchmark to regenerate search.csv, optimization.csv, convergence.csv, missions.csv, regression.json and run_info.json under results. The supplied logs record the original tests. Performance numbers vary by host. All project data comes from the included simulator and examples.

### Conclusion

For these three layouts, A* with hill climbing is a practical default. The pathfinder minimizes weighted leg cost, the optimizer reduces nominal batch travel and the expert rules manage charging. A future route objective could include charge state directly to distinguish tied tours with different completion times.
