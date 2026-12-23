# Viva preparation

Abdul Mohiz (534658) | Alyan Khan (534664) | Ammar Hassan (534672)

1. Why is position alone not a state? A previously delivered stop must not be delivered again, and two visits to the same cell at different phases have different prices/wind. The optional permit adds another future-relevant resource.
2. What does one wind action cost? Sum base entry costs for its intended and actual forced entry, multiply by the departure-phase price, unless the express resource waives only that surcharge. A blocked drift contributes no entry or charge.
3. What if drift passes a delivery and ends elsewhere? Its bit is set. The intermediate visit remains in the replay and the figure. Finishing the last delivery still completes the current action.
4. Can the agent wait for free? No. WAIT costs the cheapest terrain entry, is sheltered, has no rush surcharge, and advances the phase. This prevents zero-cost waiting cycles.
5. Are these wind mechanics supplied by the instructor? No. The generator assigns the twist names; the exact deterministic periodic law and rush schedule are explicit group choices. The separate slip probability is preserved for the semester project.
6. Why can the connected generated instance still be solved under wind? WAIT can reach a calm phase before any chosen physical edge. Following a base-grid delivery route this way produces a finite positive-cost completion.
7. Why do BFS and UCS disagree? BFS minimizes action count; a wind action can traverse two charged terrain cells. UCS minimizes summed cost. Few actions need not be inexpensive.
8. How do DLS and IDS differ? DLS uses one bound. IDS repeats from zero to increasing bounds. Our implementations keep iterators and a path set, avoid active-path full-state cycles, and can repeat many states across branches and bounds.
9. Does an expansion-limit result mean no route exists? No. It says the allotted search effort ended before a goal. Memory, time, depth and expansion limits have distinct statuses.
10. Why must UCS/A* accept improved state costs? The same full state may first be found through an expensive path. A new cheaper path must be inserted; stale heap entries are skipped when popped.
11. What is the custom heuristic? The minimum spanning tree over the courier’s current cell and all undelivered stops. Each undirected edge uses the cheaper of the two directed relaxed travel costs.
12. Why directed distance? Entering a mud cell costs differently from leaving it for a road. Reverse Dijkstra therefore adds the original destination entry cost, not the predecessor's entry cost.
13. Why is the heuristic admissible under two-cell wind moves? Both physical entries are charged their base costs. Expanding the action into two paid microedges yields a route in the relaxation with no higher cost. Free wind jumps would invalidate this argument.
14. Can MST be inconsistent? Yes. The courier’s position can affect several tree edges at once, so the estimate can drop by more than the cost of a move. A* reopens states when it finds cheaper paths.
15. What does NoTree measure? Directed relaxed distance to the nearest remaining stop. Compare it with MST on the same scenarios to measure how each estimate affects the search.
16. Why can multiplying by four return a worse route? The estimate can exceed the true remaining cost, so a popped goal need not have minimum g. The report includes an actual positive cost gap against UCS and repeated measured runtimes.
17. What exactly is peak memory? tracemalloc's peak Python allocations made during the search. It includes search dictionaries/heap/path allocations; it is neither a frontier count nor whole-process RSS. Shared model and heuristic setup precede the trace, and heuristic setup is separately measured.
18. Why can IDS fail while using little memory? It trades stored global alternatives for repeated path exploration. Low allocation growth does not ensure that the depth needed for a solution is reached within the expansion or time cap.
19. What is a 95% interval here? Mean plus/minus the Student t critical value times sample standard error, across the specified scenario perturbations. Cost uses successful runs only; resource means include every attempt. These conditional and censored quantities must not be confused.
20. Why not claim general performance on all cities? The random scenarios share the official walls and vary terrain/start/stops. The measured family is narrower than independent arbitrary cities; timings also include instrumentation and host load.
21. What remains for the third twist? The proposed single-use express permit is implemented and measured, but only the instructor can approve it and confirm uniqueness. Do not claim approval that was not obtained.
22. What should each member demonstrate? Trace one action and its cost, explain one search loop and the proof, locate their actual contribution, change a stop/cost/schedule, and replan with A*. All members must be able to explain all submitted code.
