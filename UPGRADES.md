# Independent upgrades

Run from the ATLAS folder. Commands below write new files in that folder. Use fresh output names on repeat runs. Existing designs are protected from overwrite.

## 1. Create and load a warehouse

```shell
python -m upgrades.layouts my_map.json --shelf 6 6 --block 8 9 --rough 2 7
python main.py --layout my_map.json
```

Choose a starting map with --preset weighted or --input examples/custom.json. The three cell options are repeatable. For a different manifest, edit the JSON using a text editor. Coordinates start at [0, 0] in the upper left, with x increasing rightward and y downward. The six keys are dock, charger, packages, shelves, rough and obstacles. A map has 16 columns, 12 rows and one to eight packages named P00 through P99. Special cells must be unique, traversable, connected and off rough terrain. Validation checks connectivity. A long detour might still exceed battery range. Files store a layout, without any robot history.

## 2. Traffic planning for several robots

```shell
python -m upgrades.fleet
```

The example prints three routes. At time t, robot i occupies entry t in its route, staying at the last entry after arrival. The planner searches (cell, turn), can wait and reserves both occupied cells and reverse-edge conflicts. Change the jobs passed to coordinate for another set of trips. Priority follows input order. One shared horizon defaults to 80 turns. A failure can reflect priority or horizon limits. This experiment treats travel as one turn per edge and leaves battery, terrain delays and order allocation to the single-agent simulator.

## 3. Register a printed package label

Install the optional local Tesseract OCR executable with English language data and make the tesseract command available on PATH. Verify with `tesseract --list-langs`. No Python wrapper is used.

```shell
python -m upgrades.registration examples/custom.json examples/label.png 2 6 scanned.json
python main.py --layout scanned.json
```

The sample reads P06, checks uniqueness and writes a new layout with that ID at (2, 6). Supply a tightly cropped, clear, single-line printed label. Check the code against the original image before using it. OCR can produce a valid but incorrect code. The test covers this sample and duplicate rejection. There is no camera feed.

## 4. Read a color-coded floor plan

Only this tool requires Pillow. Install it with `python -m pip install Pillow` if needed.

```shell
python -m upgrades.vision examples/plan.png imported.json
python main.py --layout imported.json
```

Use an aligned, borderless 16 × 12 grid with integer cell dimensions of at least 8 pixels each. The tool measures the median RGB of the center half of each cell and accepts the closest palette color within Euclidean distance 60. New package IDs follow row-major order. A plan cannot encode two features in a single tile.

| Floor | Shelf | Obstacle | Rough | Dock | Charger | Package |
|---|---|---|---|---|---|---|
| #FFFFFF | #232E3C | #E63030 | #F3CD67 | #1AB95F | #9545EF | #286EE6 |

This constrained recognition tool does not parse photographs, arbitrary building plans or dashboard screenshots.

## 5. Improve shelf placement

```shell
python -m upgrades.redesign proposed.json
python main.py --layout proposed.json
```

The default uses the weighted preset, seed 42, 140 sampled single-shelf relocations per round and up to three rounds. Each feasible proposal keeps the shelf count and task locations. Its score is the exact cheapest UCS-based tour through the manifest. Accepted costs in the supplied run were 56, 54 and 50. Use --input to select another layout. Eight-package maps can be slow because the reference enumerates permutations. The score excludes charging and real-world aisle clearance.

## 6. Adversarial stress game

```shell
python -m upgrades.stress
```

The adversary adds a barrier from a small candidate set or passes. The robot then moves once. Barriers last for the game. After two rounds the leaf value is spent travel plus the cheapest remaining UCS route to P03. An impossible trip has infinite cost, serialized as a blocked flag and null cost. The sample gave cost 16 with 958 nodes for full Minimax and 169 with Alpha-Beta. This is a bounded game with perfect information. It does not run during normal deliveries.

## 7. What-if analytics

```shell
python -m upgrades.what_if
```

On the dashboard use Benchmarks and Replay alternatives. Each method acts on a deep copy, retaining the live battery, pending packages, charging intent, obstacles and optimizer. Read additional work from the displayed tick. The guard may substitute UCS. A blocked continuation reports partial counters. For another optimizer, call forecast(sim, optimizer="Simulated annealing") from Python. These are conditional replays. The separate regression estimate learns from completed missions.

## Verification tools

The two image tests skip when their optional tools are absent. The core Python test suite requires no extra packages. The optional JavaScript contract test uses Node.js 18+ and the Python command on PATH. Run `node tests/ui_smoke.js`. It starts an isolated local server on port 18765, simulates DOM events and runs the dashboard code. Set PYTHON or ATLAS_TEST_PORT to override those defaults. Canvas calls are stubbed unless ATLAS_CANVAS_MODULE points to an installed module exposing createCanvas, such as @napi-rs/canvas. The supplied run used native Canvas with a simulated DOM. Full Chrome rendering and Windows launcher behavior were not verified in the build environment.
