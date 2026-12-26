# Architecture and state guarantees

## From a control to a move

The HTML page presents controls, charts and a Canvas map. JavaScript schedules one Python step per playback interval. A step may include handling at arrival, so moves, elapsed ticks and wall time have different meanings. Python makes all routing and safety decisions.

| Component | Responsibility |
|---|---|
| web/app.js | Queue events, send scalar patches, draw server snapshots and chart measured arrays |
| main.py | Local HTTP service, input validation, command dispatch, locking, cached regression fit |
| atlas/settings.py | Frozen Settings with scenario, pathfinder, optimizer, speed and seed |
| atlas/core.py | Grid, legal successors, terrain weights, graph search, timing and memory |
| atlas/optimize.py | Directed cost matrix, permutation search and exhaustive audit |
| atlas/simulation.py | Mutable robot, pending work, charging intent, obstacle overrides, rule priorities and log |
| atlas/regression.py | Generate completed missions, fit a line and evaluate held-out data |
| atlas/benchmark.py | Run fixed trials independently from any live dashboard |
| upgrades/ | Experiments that consume Warehouse or independent Simulation copies |

## State ownership

A Simulation owns one Robot and a validated Settings value. The robot stores position, battery, cargo, delivered IDs, moves, energy, ticks, recharge count and replans. The mission stores pending packages, the executed trace, manual edits and the original tour estimate. The order, active path, target and expanded cells are derived planning data. A settings patch can replace derived planning data without replacing operational progress.

1. Capture only the changed field in the browser. A Promise queue serializes initialization, moves, edits, settings, comparisons and forecasts. The timer waits while any command is pending. A failed operation releases the queue and resynchronizes the controls.
2. The server acquires a lock. It validates the whole patch against a new immutable Settings value. Unknown keys and invalid speeds fail. A layout candidate must have matching dimensions, dock, charger and package IDs and coordinates. Apply previous manual overrides and reject any candidate covering the robot or a required location.
3. On success, commit the candidate. Speed alone changes playback cadence without a replan. A pathfinder change replans the current leg. Layout or optimizer changes also rescore pending packages from the current cell. Replanning can enter a charging or blocked state without spending time or energy. An existing charge trip stays committed.
4. The response is serialized under the same lock. Repeated values are a no-op. A completed mission remains complete. The last 80 activity entries are retained. Only explicit reset constructs a new live mission. Simulated training runs and what-if copies never become the live mission.

Blocked is recoverable. Removing an obstacle or applying a suitable compatible layout triggers another plan. A disconnected future package can cause a block later when it is selected. The guard checks each leg against the current map. It cannot guarantee that a future human edit leaves an exit.

## HTTP contract

The host is 127.0.0.1, normally on port 8765. POST bodies must be JSON objects, with Content-Type application/json and a maximum length of 8192 bytes. Use an empty object for operations without arguments. A rejected command returns HTTP 400 with an error message. GET of an unknown resource returns 404.

| Method and path | Body or result |
|---|---|
| GET /api/state | Current settings, map, robot, trace, pending packages, order, target, path, rule, counters and events |
| GET /api/model | Cached fit, training range, metrics and all simulated observations |
| POST /api/config | Any subset of scenario, algorithm, optimizer, speed. Returns current state |
| POST /api/reset | Empty object keeps settings. Optional overrides also accept an unsigned 32-bit seed |
| POST /api/step | Empty object advances one decision. Blocked and complete states do nothing |
| POST /api/obstacle | Integer x and y toggle a cell. Returns replanned state |
| POST /api/compare | Empty object measures current target and pending order. After completion it labels a fresh sample from the dock on the same map |
| POST /api/forecast | Empty object returns five copied continuations, each capped at 2,000 steps |

Example configuration patch in PowerShell, with the server running in a separate terminal.

```powershell
$base = "http://127.0.0.1:8765/api"
$before = Invoke-RestMethod "$base/state"
$body = @{algorithm="UCS"; speed=12} | ConvertTo-Json
$after = Invoke-RestMethod "$base/config" -Method Post -ContentType "application/json" -Body $body
$before.robot
$after.robot
```

Valid method values are BFS, DFS, UCS, Greedy and A*. Optimizers are FIFO, Hill climbing, Simulated annealing and Genetic algorithm. Speed is an integer from 1 to 20. Presets use standard, weighted and disruption. The custom option appears only when launched with --layout. To start a layout with different task locations, restart with its file or explicitly POST a reset with the desired loaded scenario. An incompatible live change is rejected.

## Expert rules in priority order

1. If already committed to charging, use UCS to reach the charger. Stop if it cannot be reached with the remaining battery.
2. Choose the next planned package, or the dock when all packages are on board. Reject a missing route or a missing path from that target to the charger.
3. Accept the selected route if its cost plus minimum target-to-charger cost plus two reserve units fits the available charge. Even the dock follows this conservative return rule.
4. Otherwise try a minimum-cost UCS leg under the same bound. If that also fails, direct the robot to the charger. If a full robot at the charger still cannot meet the bound, report a block instead of cycling.
5. Deduct entry cost once per legal move. At the active destination only, pick up, unload or charge. Passing through a different parcel does not change its status. The simulation has no payload capacity constraint.

## Invariants and scope

The pending, carried and delivered sets are disjoint and together equal the original manifest. Battery stays between 0 and 65. Trace length equals moves. Elapsed ticks equal energy plus twice the number collected, plus eight per completed recharge, plus two on final unload. One process owns one shared mission. The lock serializes application operations within that process. Separate browser tabs can still issue interleaved commands, so use one controller. No user accounts, cloud persistence or hardware interface are provided.
