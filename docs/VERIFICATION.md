# Verification record

Abdul Mohiz (534658) | Alyan Khan (534664) | Ammar Hassan (534672)

- The generator reproduces instance `79d1e83c` from the three CMS IDs in any order.
- The fresh benchmark recorded 126 algorithm attempts and 105 heuristic attempts across 21 scenarios in 1091.9 seconds.
- On the base map, A* with MST and UCS both returned cost 263. A* expanded 2,483 states, and UCS expanded 36,568.
- The MST consistency check evaluated 609,216 transitions over 160,320 states and recorded 32,928 violations. A* supports reopening states when a cheaper path is found.
- In scenario 0, weighted MST cost 289 compared with UCS cost 263. The paired timing samples and memory-limit runs are in the results directory.
- The screenshots show the running route planner and 3D rival replay. The benchmark uses wind drift. Teleport tunnels remain pending, and optional rush and express rules are disabled in the baseline.
