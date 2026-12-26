# ATLAS — Intelligent Warehouse Automation System

**Abdul Muizz and Daud · COMSATS University Islamabad**  
Introduction to Artificial Intelligence · Terminal project · Version 2.0

One autonomous robot plans a batch pickup tour, pays for entering weighted cells, watches its battery, handles roadblocks and delivers the batch to its dock. The dashboard and the terminal demonstration use the same Python engine.

## Run on Windows

1. Extract the entire ZIP. Open the ATLAS folder containing main.py.
2. Install Python 3.10 or later if needed. Verify it with `py -3 --version`.
3. Double-click **start_atlas.bat** or run the following in PowerShell from that folder.

```powershell
py -3 main.py
```

If the Python launcher is unavailable, use `python main.py`. On Linux or macOS run `python3 main.py`. Open [the local dashboard](http://127.0.0.1:8765) in a modern browser if it does not open automatically. Keep the terminal open. Stop the server with Ctrl+C. For a busy port use `python main.py --port 8766`. For manual browser launch add `--no-browser`.

The dashboard needs only Python's standard library and a browser supporting Canvas roundRect. No installation of Python packages, database, API key or network connection is needed for the main project. Opening web/index.html directly skips the server and will fail. The optional image tools and the developer UI test have separate requirements in UPGRADES.md.

## Three-minute demonstration

1. Open **Benchmarks** before starting. Run comparison to see five searches, FIFO and three optimizers. The reference cost checks every possible pickup order. Click **Replay alternatives** to compare five complete simulated outcomes. Return to **Mission control**.
2. Select **Weighted floor**, **A* search** and **Hill climbing**. Use Reset once if you want a fresh starting estimate for this combination. Click **Start mission**. Pause after the first package is on board. The delivered count stays at zero until unloading.
3. Record the position, ticks and battery. Change the pathfinder to BFS, the optimizer to Genetic algorithm and the speed to 10. Change to Standard warehouse. The robot and all progress stay in place. Only the future plan and settings change.
4. Turn on **Edit obstacles**. Click a cyan route cell in an empty aisle. Watch the new path and log. Click the red X to remove it. Protected cells include the robot, every pending parcel, the dock and the charger. If blocked, reopen a route and resume. **Explored cells** colors the expansion history of the last planned leg.
5. Step once, resume and watch the batch arrive. Change settings again after completion to verify that the delivery stays recorded. Explicit Reset clears the mission and manual edits while keeping current settings.
6. For a repeatable charging example, choose Weighted floor, A* and Hill climbing, reset and run without edits. Expect 58 moves, 70 energy units, one recharge, 90 ticks and five deliveries. The agent can override your search choice for a safe leg.

Playback lives in one browser tab. Changing tabs within the dashboard pauses it. A step already sent may finish. Refresh reconnects to the latest server state with playback paused. Use one controlling tab. Restarting Python clears the in-memory mission. Saved layouts store maps only.

## Terminal runs, tests and measurement

Run from the extracted ATLAS directory. Replace python with py -3 or python3 as appropriate.

```shell
python -m atlas.cli --compare
python -m atlas.cli --scenario weighted --switch-step 12 --switch-to BFS
python -m atlas.cli --algorithm "A*" --optimizer "Genetic algorithm" --obstacle 2 8 9
python -m unittest discover -s tests -v
python -m atlas.benchmark
```

The CLI prints the event log and final counters. Its steps are indexed from zero. Obstacle arguments are STEP X Y. The three built-in layout names are standard, weighted and disruption. Use `python -m atlas.cli --help` for exact method names. Benchmarking rewrites the measured CSV and JSON files under results. Keep a copy for comparison. The supplied PDF describes the original included run. Time and traced memory vary with the machine.

## Reading order

| File or directory | Purpose |
|---|---|
| ATLAS_Technical_Report.pdf | Printable report with measured results, map, methodology and limitations |
| REPORT.md | Editable technical report |
| ARCHITECTURE.md | Components, rules, HTTP interface and state guarantees |
| VIVA.md | Oral examination questions and demonstration checks |
| UPGRADES.md | Standalone experiments and optional input tools |
| atlas/ | Search, optimization, expert decisions, simulation, regression, benchmarks and CLI |
| web/ | Local HTML, CSS and Canvas dashboard |
| upgrades/ and examples/ | Optional Python modules and sample inputs and outputs |
| tests/ and results/ | Automated tests, measurements and verification logs |

The project is a classroom simulation. It does not control hardware. The dashboard operates one robot, one dock and one charger per layout. The separate fleet planner studies traffic conflicts.
