# AI Open-Ended Lab · Autonomous Delivery Agent

CS-370 Artificial Intelligence · Generated instance **79d1e83c**

**Team** — Abdul Mohiz (534658), Alyan Khan (534664), Ammar Hassan (534672).

The app loads the CMS-generated map in [instance/](instance/). The benchmark covers wind drift. The assigned teleport-tunnel rule is pending. The project adapts an existing OEL implementation and report template for this instance.

Find a route from the depot through four delivery stops on a weighted city grid. Every action advances the clock, so leaving during rush hour or crossing a stop during wind drift can change the cheapest route. The Streamlit app lets you edit the scenario, compare six search algorithms, and replay the resulting route in 2D or 3D.

[IEEE report](output/pdf/oel_report.pdf) · [Submission ZIP](output/oel_submission.zip) · [Experiment tables](results/tables.md)

## Run locally

Requires **Python 3.12**. Run these commands from a clone of this repository.

~~~powershell
Set-Location AI-OEL
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
~~~

On Windows, you can also start the app directly with `.\run.bat` (it automatically uses `.venv\Scripts\python.exe` if present, otherwise falls back to `python`).

Open [http://localhost:8501](http://localhost:8501). On macOS/Linux, use `cd AI-OEL` and substitute `./.venv/bin/python` for the Windows executable. For Streamlit Community Cloud, select the `main` branch, `app.py` as the entry point, and Python 3.12. Existing deployments can also use `ui/app.py`.

| Dashboard tab | What to do there |
| --- | --- |
| Route planner | Set up a delivery beside the map, switch between the route graph and 3D replay, and inspect the results. The Compare searches and Recorded experiments panels are below the map. |
| Rival match | Run a seeded Minimax or Alpha-Beta match on the active city and replay the courier and rival in 3D. |
| LLM dispatcher | Ask for a route, review the proposed search arguments, and run the current OEL planner. |
| Control Tower | Run the semester-project fleet, scheduling, delay-risk, and dispatcher workflows on the generated OEL city. |

The [Control Tower guide](control_tower/README.md) covers the semester project and its standalone experiment command.

Use the Route planner controls to edit terrain prices and toggle wind or rush-hour costs. The app uses the depot, stops, and schedules from instance 79d1e83c.

Set `HF_TOKEN` in the Git-ignored root `.env`, the server environment, or Streamlit secrets. The token needs Hugging Face Inference Providers permission. The dispatcher requests `openrouter/free` by default and allows an explicitly free `HF_MODEL` ending in `:free`. The selected model must be available through Hugging Face and support tool calling. Try “Visit stops 1 and 3 using A*.” [Hugging Face function calling](https://huggingface.co/docs/inference-providers/guides/function-calling)

## Official instance and search model

| Setting | Assigned or configured value |
| --- | --- |
| Grid | 35 × 35, with blocked cells and four terrain types |
| Depot | Row 5, column 6 |
| Stops | (22, 13), (18, 22), (32, 2), (29, 13) |
| Terrain entry costs | Road 1, grass 4, mud 7, ford 9 |
| Wind by phase | East, calm, north, calm, west, calm |
| Optional rush hour | When enabled, movement costs double in departure phases 2 and 3 |

Coordinates are zero-based `(row, column)`. A search state stores the current cell, a delivered-stop bit mask, the current phase, and the remaining express permit. An action advances one phase modulo six. A legal cardinal move is followed by a forced wind step when the destination allows it. Both entered cells are charged and can complete deliveries. A wall or boundary cancels the drift step. Waiting costs the cheapest terrain entry and remains sheltered. The goal is complete when all four stop bits are set after the action.

The express permit is a **proposed third twist** that waives one action’s rush surcharge while retaining its base costs. It is disabled in the baseline and default app. Instructor approval and uniqueness are pending. The rival simulation uses the generated interceptor, 25% slip probability, and search depth 5. [Model and proof](docs/MODELLING.md) · [Third-twist proposal](docs/THIRD_TWIST_PROPOSAL.md)

The six searches are implemented in `engine.py`. BFS and IDS prioritize shallow solutions, UCS orders by cost so far, DLS applies a depth bound, Greedy selects by the heuristic, and A* combines cost so far with the estimate to the goal. **MST** uses Prim’s algorithm on a graph containing the courier’s current cell and every undelivered stop. Edge weights are relaxed terrain travel costs. The dispatcher also defaults to MST. [Search engine](engine.py) · [Heuristic proof](docs/MODELLING.md)

## Smart City Delivery Control Tower

The **Control Tower** tab (`control_tower/`) extends instance `79d1e83c` into a multi-vehicle fleet operations, scheduling, probabilistic risk, and LLM dispatch workspace built on top of the OEL A* planner and replay engine. See [control_tower/README.md](control_tower/README.md) for full model assumptions.

| Workspace | Features and implementation |
| --- | --- |
| **Daily operations** (`control_tower/simulation.py`, `control_tower/dashboard.py`) | Compare **C0** (baseline dispatch), **C1** (CSP scheduling), and **C2** (risk-aware routing) with optional instance disruptions (`depot_outage`, `vehicle_breakdown`, `road_closure`, `rush_parcel`, `rival_swarm`). Supports configurable **Vehicles** (`1–8`), **Vehicle capacity** (`1–6`), and **Rivals** (`1–5`). |
| **Multi-vehicle & multi-rival 3D replay** (`control_tower/map_replay.py`, `control_tower/city_scene.js`, `control_tower/map_replay.html`) | Defaults to **All vehicles in slot**, rendering every active delivery van (`V1`, `V2`, …) and rival interceptor (`R1`, `R2`, …) moving simultaneously in 3D (with a 2D canvas fallback), distinct colors, lane-offset trails, and live coordinates. Individual trips can also be inspected from the dropdown. |
| **Fleet scheduling** (`control_tower/scheduling.py`) | Compare **Backtracking with MRV** (and forward checking) against **Min-conflicts** on **Daily** (`parcels_per_day`) or **Stress** (`stress_test_parcels`, 100–150 parcels) loads with configurable fleet size and vehicle capacity. |
| **Delay risk** (`control_tower/risk.py`) | Fits a Bayesian network from 20,000 simulated operational records and supports selecting **multiple additional delay causes** (instance defaults plus `Road Works`, `Vehicle Fault`, `Signal Failure`, `Wind Gust`, `Driver Fatigue`). Displays the dynamic DAG, fitted CPTs, and compares exact `pgmpy` inference against rejection sampling (1,000 and 100,000 draws). |
| **Project dispatcher** (`control_tower/dispatcher.py`) | Proposes and validates structured tool calls via Hugging Face Inference Providers before executing them against the Control Tower workflows. |

### 3D Terrain Cost Atlas (`ui/three_scene.py`)

The Route planner and Rival match 3D viewer uses instanced Three.js geometry with distinct shapes and materials for each terrain type—flat asphalt slabs (**Road**), hexagonal turf prisms (**Grass**), tapered mounds (**Mud**), glossy cylinders (**Water**), and tall metallic octagonal pillars (**Wall**)—along with smooth damped follow-camera tracking and throttled hover raycasting.

## Recorded results

The saved tables and IEEE report use fresh MST measurements for instance 79d1e83c and its 20 seeded perturbations. The report includes screenshots of the live route planner and rival replay. [Algorithm measurements](results/algorithms.csv) · [Weighted example](results/inadmissible_example.json)

The benchmark covers the official map plus **20 CMS-seeded perturbations** on its obstacle topology. The primary comparison uses a 100,000-expansion cap, 15-second time cap, and 64 MiB traced allocation cap, with depth 160 for DLS and IDS. Cost averages include successful attempts and report their sample counts. Resource averages include bounded attempts. Traced peak allocations cover search and exclude shared model preparation. Timings include tracing overhead and can vary by machine. [Run manifest](results/manifest.json) · [Algorithm summary](results/algorithm_summary.csv) · [Heuristic summary](results/heuristic_summary.csv)

## Reproduce and verify

Install Tectonic on PATH to compile the IEEEtran report. The first report build may download TeX resources into `tmp/tectonic-cache/`. A full benchmark takes several minutes. [Tectonic](https://tectonic-typesetting.github.io/)

~~~powershell
# Run experiments and regenerate report, figures and submission ZIP.
.\.venv\Scripts\python.exe run_all.py

# Rebuild artifacts from the saved measurements.
.\.venv\Scripts\python.exe run_all.py --artifacts-only

# Test the model, searches and artifacts.
.\.venv\Scripts\python.exe -m pytest -q

# Run Control Tower experiments, compile its report, and run its test suite.
.\.venv\Scripts\python.exe -m control_tower.experiments --report
.\.venv\Scripts\python.exe -m pytest -q control_tower/tests
~~~

To regenerate the official grid directly with the supplied generator, run the following inside the repository. CMS ID order does not affect the generated instance.

~~~powershell
Push-Location instance
..\.venv\Scripts\python.exe ..\oel_instance.py 534658 534664 534672
Pop-Location
~~~

| Path | Contents |
| --- | --- |
| [app.py](app.py) / [engine.py](engine.py) | Streamlit dashboard and handwritten search engine |
| [control_tower/](control_tower/) | Smart City Delivery Control Tower (fleet simulation, CSP scheduling, Bayesian delay risk, 3D city replay, and dispatcher) |
| [ui/](ui/) | Interactive Three.js terrain-cost atlas, route/action graphs, and palette/styling |
| [run.bat](run.bat) | Windows launcher script for the Streamlit app |
| [instance/](instance/) | Official metadata and grid, plus the team’s explicit twist rules |
| [run_all.py](run_all.py) / [reporting.py](reporting.py) | Experiment runner and publication artifact builder |
| [results/](results/) | Per-run measurements, map snapshots, ablations, consistency checks, and figures |
| [report/](report/) / [output/](output/) | Editable IEEEtran source, compiled report, and submission ZIP |
| [tests/](tests/) | Functional tests and independent small-graph optimality checks |

For the viva, start with the A* route. Change the departure phase or a terrain price, replan, and explain how the route or cost changed. The requirements checklist maps each assignment item to evidence. [Requirements](docs/REQUIREMENTS.md) · [Verification](docs/VERIFICATION.md) · [Viva guide](docs/VIVA_GUIDE.md)
