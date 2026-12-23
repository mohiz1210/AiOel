# Verification record

Abdul Mohiz (534658) | Alyan Khan (534664) | Ammar Hassan (534672)

The instructor generator reproduces instance `79d1e83c` from the three CMS IDs in any order. All 17 engine tests passed, including independent small-graph cost checks, wind transitions, and search resource limits.

- The benchmark recorded 126 algorithm attempts and 105 heuristic attempts on the base map and 20 seeded scenarios in 782.6 seconds.
- A* and uniform-cost search both solved the base map at cost 263. A* expanded 1,393 states and uniform-cost search expanded 36,568.
- Exhaustive consistency checks covered 609,216 transitions in 160,320 states for each admissible heuristic.
- In scenario 0, weighted RTT cost 292 against the uniform-cost result of 263. The raw paired timings and memory-limit outcomes are recorded in the results.

The benchmark enables wind drift. The assigned teleport-tunnel rule remains pending. The optional rush and express rules are off in the baseline and measured separately.
