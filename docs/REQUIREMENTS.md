# Submission requirements and remaining external decisions

Abdul Mohiz (534658) | Alyan Khan (534664) | Ammar Hassan (534672)

This mapping covers the active instance. Use `python run_all.py` to regenerate its measurements and report. The manifest records the exact environment and limits.

| Requirement | Implementation and evidence |
| --- | --- |
| Official generated city | The unchanged `oel_instance.py` generator uses the CMS IDs in `team.py`. The metadata and grid are under `instance/`, and tests verify generator equivalence. |
| Assigned wind drift | Phase-dependent forced transitions, wall cancellation, cost and delivery updates for both entered cells; rule ablation and focused tests. |
| Assigned teleport tunnels | Pending implementation. The baseline measures wind drift without tunnels. |
| Optional rush-hour costs | The departure-phase multiplier is configurable and measured separately. |
| Third twist | Express-permit resource is implemented, tested, separately evaluated, and described in a one-paragraph proposal. Instructor approval/uniqueness remains external and pending; disabled by default. |
| Identification | Instructor `stamp(MEMBERS)` supplies every CSV Team field, log heading, figure footer, report footer/table, and UI header/chart/export. |
| Part A1 | Vectorized cost map and equality/timing comparison against actual-grid Python loops; `results/cost_map.csv`. |
| Part A2-A4 | PEAS for the implemented wind model, environment assumptions, a goal-based agent model, and a simulated reflex policy. See `docs/MODELLING.md`. |
| Part B1 | Six from-scratch algorithms in `engine.py`; small-map routes and independent Bellman oracle tests. |
| Part B2 | One `(position, mask, phase, permit)` search problem, positive costs, goal test, and complete intermediate-cell transitions. |
| Part B3 | RTT definition, admissibility/consistency proof, exhaustive official finite-state transition checks, two scaled Manhattan baselines, expanded/time/peak-allocation/cost comparison. |
| Part B4 | Weighted RTT counterexample selected from measured UCS-certified gaps; five reruns per timing configuration; raw timings and JSON summary. |
| Part B5 | IDS and A* under five explicit traced-allocation caps, with actual peak measurements and honest failure statuses; `results/memory_limits.csv`. |
| Part C1 | `python run_all.py` rebuilds instance, every measured table, figure, and the IEEEtran PDF. Tectonic is an explicit compilation prerequisite. |
| Part C2 | Six algorithms times 21 scenarios = 126 algorithm rows; five A* heuristics times 21 = 105 heuristic rows; means and 95% t intervals for four requested metrics with explicit sample counts. |
| Part C3 | Identified A* and Greedy route figures, saved route traces, and interactive 2D and 3D route views. |
| Part C4 | Paired RTT versus NoTree component ablation; paired raw differences and confidence intervals; extra actual-rule ablations. |
| Part C5 / deliverables | IEEEtran conference source and 4-6 page PDF with measured values; README, pinned requirements, generator, tests, runner, report builder, and editable rules. |
| Viva parameter change | Select delivery stops and edit terrain costs, departure phase, or the wind and rush switches in the app before replanning. |

## External requirements that cannot be completed by software

1. The instructor must approve the proposed third twist and confirm uniqueness. The repository does not invent an approval or signature.
2. Each member must understand the code, present their actual contribution, and answer the viva. No individual contribution history or viva result is fabricated.
3. The instructor's detailed OEL rubric/manual was not supplied beyond the PDF, so no claim is made about additional manual-only criteria.
