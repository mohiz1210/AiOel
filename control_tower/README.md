# Smart City Delivery Control Tower

Abdul Mohiz (534658) | Alyan Khan (534664) | Ammar Hassan (534672)

Open the existing Streamlit app and choose **Control Tower**. The extension builds its own operating context from instance `79d1e83c` and the CMS-generated project settings. Its routing adapter calls the existing OEL A* planner and checks returned routes through the OEL replay function.

| Workspace | Demo |
| --- | --- |
| Daily operations | Run C0, C1, or C2 with seed 658. Turn the disruptions checkbox off for a normal day and on for a disrupted day. Select a slot to display its fleet routes. |
| Fleet scheduling | Compare MRV/backtracking with forward checking and min-conflicts on 50 daily or 125 stress parcels. |
| Delay risk | Inspect the Bayesian graph and all counted probability tables. Compare exact pgmpy inference against 1,000 or 100,000 attempted draws. |
| Project dispatcher | Review and validate one proposed tool call before running it. Set `HF_TOKEN` with Inference Providers permission. Optional `HF_MODEL` selects an explicitly free Hugging Face route. |

## Schedule and model assumptions

- Parcel records are simulated. Capacity applies within a dispatch slot. A vehicle can deliver several parcels to one address per slot, and each vehicle reserves one departure slot at the depot. The generated bay limit controls departures.
- The scheduling budget is 30 base travel-cost units per slot. Pairwise travel checks use the OEL cost function under static terrain costs plus a one-entry reserve for wind. The executed day uses actual OEL transitions and can still be late due to wind, slips, travel limits, or interception.
- C0 uses a simple dispatch order with class and load checks, C1 adds the CSP, and C2 adds road costs scaled by zone-specific delay probability. Comparisons use paired seeds and report actual travel costs, not penalized objective values.
- The Bayesian network is fitted from 20,000 synthetic weather and operational records. The delay probabilities characterize this simulation. Assigned teleport tunnels remain pending. The semester project uses wind drift for its extra scheduling rule.
- Ground conditions, parcel definitions, and rival effects are simplified. An unscheduled or intercepted parcel counts against the on-time rate. Bounded solver failures retain their status, and partial schedules only contain deliveries whose constraints can be met.

## Reproduce

From the repository root, after installing the root requirements:

```powershell
.\.venv\Scripts\python.exe -m control_tower.experiments --report
.\.venv\Scripts\python.exe -m pytest -q control_tower/tests
```

The experiment command measures paired fleet days, all four solver/dataset combinations, 30 rival games, the pruning comparison, and exact and sampled risk. It also records the ten dispatcher prompts and evaluates them when the API is configured. Use `--skip-llm` to run without API calls. The `--report` flag compiles the [semester report](../output/pdf/control_tower.pdf) and requires Tectonic on PATH. The OEL benchmark runner remains a separate command.
