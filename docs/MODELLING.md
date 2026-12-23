# Problem modelling and heuristic proof

Abdul Mohiz (534658) | Alyan Khan (534664) | Ammar Hassan (534672)

## Official data and explicit assumptions

The instructor generator uses CMS IDs 534658, 534664, and 534672 and produces instance 79d1e83c. Its 35-by-35 grid has a depot at (5, 6) and deliveries at (22, 13), (18, 22), (32, 2), and (29, 13). Terrain entry costs are 1, 4, 7, and 9. Coordinates use zero-based row and column indices. The obstacle sampling parameter is 0.299. The assigned twists are wind drift and teleport tunnels. The benchmark covers wind drift and excludes tunnels, whose implementation remains pending.

Every action advances one phase in a six-phase cycle with east, calm, north, calm, west, and calm wind. A legal cardinal move is followed by a forced wind step if the next cell is free. A wall or boundary cancels that step. Each entered cell charges its base cost and can complete a delivery. The optional rush rule doubles both entry costs on moves that depart in phases 2 and 3. A sheltered WAIT advances phase without drift and costs the cheapest terrain entry. Meeting the delivery goal still requires completing the current action.

The optional, unapproved third-twist proposal is specified separately. It can remove a surcharge once, never a base cost. The primary experiments disable it. The supplied rival and slip settings belong to the semester extension; the deterministic OEL does not use sampled slips. Known periodic drift permits a fair comparison of the six required classical graph searches. This is a finite deterministic planning model, not a claim to solve a stochastic shortest-path policy problem.

## PEAS

| Element | Definition |
| --- | --- |
| Performance | Deliver all parcels; minimize the sum of terrain, drift-entry, rush, and waiting costs; respect walls and resource constraints; report resource-limited failures explicitly. |
| Environment | Complete assigned grid with four terrain types, obstacles, depot and stops, phase-driven wind, and periodic rush prices; optional express resource. |
| Actuators | North, east, south, west, sheltered wait; optionally consume a remaining express permit on an eligible movement. Forced drift is an environmental consequence, not a freely selected extra actuator. |
| Sensors | Known grid and terrain prices, current cell, delivered mask, current phase, complete wind/rush schedules, and remaining permit. |

## Environment and agent

The model is fully observable because all costs, cells, schedules, deliveries, and resources are known. It is deterministic because a state/action pair has exactly one consequence under the documented wind law. It is sequential because delivery order, phase, and permit expenditure change later decisions. It is discrete in position, phase, delivery bits, and permit. It is single-agent in the OEL; the saved rival is not active here. Costs and winds vary in the model's action clock, making the task time-dependent; no wall-clock change happens while the planner thinks. This distinction should be stated if using the term dynamic or semi-dynamic in the viva.

A goal-based agent with a model of transitions fits the delivery requirement. Its internal model carries delivered bits and phase, and path-cost ordering selects an inexpensive goal-reaching plan. A pure local cheapest-entry rule has neither global delivery ordering nor lookahead over rush and wind. The report records a concrete repeat of such a reflex rule on the official city rather than merely claiming every possible reflex policy must fail.

## Single search problem

For free-cell set F, k stops, phase period P, and permit availability b in {0,1}, state is (x,M,p,b). Position x is encoded as row*width+column, M is the delivered subset mask, and p is departure phase. Initially x is the depot, M contains any deliveries at that cell, p is the configured initial phase, and b is the rule's initial permit count. The goal is M=2^k-1, with no required return to depot. A successor applies legal movement or waiting, charges all physical entries with the departure-phase multiplier, optionally spends the permit, sets all visited stop bits, and advances phase modulo P. Invalid voluntary moves are omitted; blocked drift is cancelled. The upper bound is |F|*2^k*P*2 states, smaller when the permit is disabled. Goal states with different final phases remain equivalent for acceptance, not for intermediate search.

All costs are positive. WAIT allows the courier to reach a calm phase before traversing any desired physical grid edge. Consequently, the generator's base-grid connectivity guarantee also yields a completion in this defined wind model. Caps can still prevent a particular algorithm from finding it.

## Algorithms

BFS uses a FIFO frontier and marks full states on insertion. UCS uses a min-heap on accumulated cost and reopens a state when its cost improves. Greedy uses the heuristic alone and a visited-state map. A* uses g+h, permits improved-state insertions, and discards stale heap entries. DLS uses a stack of iterators and a path-state set, with no global transposition table; IDS repeats that search from bound zero upward. Thus DLS/IDS retain depth-proportional active paths but can repeat exponentially much work. No shortest-path or AI solver library is imported. The reverse shortest-path preprocessing and MST construction are also local heap/Prim implementations.

BFS and IDS give a shallowest solution if allowed to finish under their standard conditions, not a cheapest route with nonuniform costs. UCS and A* with admissible heuristics return minimum-cost goals if allowed to finish. Weighted heuristic search sacrifices the A* guarantee. Time, expansion, depth, and actual traced-memory cutoffs have distinct statuses and do not imply the finite problem is unsolvable.

## Terrain-relaxed tree heuristic RTT

Remove forced wind and rush surcharges but keep all walls, cardinal edges, and positive base entry costs. For any physical cells a and b, let d(a,b) be the cheapest directed terrain-only path, obtained by our reverse Dijkstra implementation. It need not equal d(b,a) because edge cost is paid on entry. For undelivered set R, define the undirected weight w(i,j)=min(d(i,j),d(j,i)). Let T(R) be the MST weight of the complete graph on R, with T(empty)=T(singleton)=0. Define

    h_RTT(x,R) = 0 if R is empty,
                 min_{r in R} d(x,r) + T(R) otherwise.

The tree weights need not be assumed to form a metric for the following argument.

Admissibility: Expand any true route into individual physical entries. Every such entry pays at least its base cost even under the permit, and waits only add positive cost. The prefix to the first new stop costs at least min_r d(x,r). The chronological chain connecting the remaining first-visited stops costs at least the sum of their relaxed directed distances, which is at least the sum of the corresponding w edges. That chain is a spanning tree, so its weight is at least T(R). The two disjoint route portions prove h_RTT is a lower bound. Wind is not treated as a free two-cell shortcut: each of its entries is charged, which is essential to this proof.

Consistency: Consider one physical entry x->y with cost c at least its base entry. If y is not a newly delivered stop, the triangle inequality for directed shortest paths gives min_R d(x,r) <= c+min_R d(y,r), while the MST is unchanged. If y=a is newly delivered, attach a to an MST on R\{a} using the least directed outgoing relaxed distance from a; since w(a,r)<=d(a,r), this is a feasible tree and T(R)<=T(R\{a})+min_{r in R\{a}}d(a,r). Also min_R d(x,r)<=d(x,a)<=c. This proves the inequality, with the singleton case immediate. Compose the inequality over an intended entry plus a forced wind entry. WAIT leaves h unchanged and costs positively. Phase and permit do not appear in the lower bound; neither can reduce base costs. Therefore h(s)<=c(s,a)+h(s') for every model transition and h(goal)=0. The runner additionally checks this across every cell/mask/phase/permit combination in the official depot component.

Baselines are min and max Manhattan distances to undelivered stops, multiplied by the cheapest base entry. Removing the tree term gives NoTree, the component ablation. Multiplying RTT by four is deliberately inadmissible. The repeated timings and measured cost gap are saved rather than hardcoded.

## Measurement scope and reproducibility

All six algorithms use the same main budgets. A run traces allocations made during the search with tracemalloc. Model construction and shared heuristic tables precede the trace; heuristic setup time and peak are recorded separately. Runtime includes tracing overhead, so it is a measured instrumented runtime, not an estimate of uninstrumented speed. Peak allocations are not operating-system RSS, and frontier count is only an auxiliary quantity. Memory is checked throughout the loop and may overshoot by one expansion. DLS/IDS measurements include repeated depth passes.

For each metric, the runner reports mean +/- t_(0.975,n-1)*sample_std/sqrt(n) with the actual available sample count. A single successful cost has no estimable t interval; no successful costs yields no mean or interval. Resource intervals include every attempt; cost intervals include completed solutions only. The ablation uses paired scenario differences. Scenario zero is the unmodified official instance. Twenty additional scenarios use the sorted-CMS seed, change free-cell terrain types, and resample the depot/four stops in the same connected component. Their full definitions are saved. They share obstacle topology, so the intervals describe this perturbation procedure rather than general unseen cities. Memory experiment failures and depth/expansion/time censoring must remain visible.
