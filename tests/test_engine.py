import math
from dataclasses import replace
import numpy as np
import pytest
from engine import ALGORITHMS, CMS_IDS, City, Rules, load_official, replay, search, with_rules
from oel_instance import make_instance


def tiny(**changes):
    return City(np.array([[0, 0, 0], [0, -1, 0], [0, 0, 0]]), (1, 3, 7, 8),
                (0, 0), ((0, 2), (2, 0)), Rules(**changes))


def exact_values(city):
    # Bellman fixed point on the complete tiny finite graph; no priority queue.
    states = [(c, m, p, b) for c in city.component for m in range(city.goal+1)
              for p in range(city.rules.period) for b in (0, 1)]
    values = {s: 0.0 if s[1] == city.goal else math.inf for s in states}
    for _ in states:
        changed = False
        for state in states:
            if state[1] == city.goal:
                continue
            v = min(cost+values[t] for t, cost, _ in city.successors(state))
            if v < values[state]:
                values[state] = v
                changed = True
        if not changed:
            return values
    raise AssertionError('Bellman oracle did not converge')


def test_official_generator_and_id_order():
    meta, grid = make_instance(CMS_IDS)
    meta2, grid2 = make_instance(list(reversed(CMS_IDS)))
    c = load_official()
    assert meta == meta2
    assert np.array_equal(grid, grid2) and np.array_equal(c.grid, grid)
    assert meta['instance_id'] == c.instance_id == '79d1e83c'
    assert c.grid.shape == (35, 35) and len(c.stops) == 4
    assert set(meta['twists']) == {'wind_drift', 'teleport_tunnels'}
    assert tuple(meta['start']) == c.start
    assert tuple(map(tuple, meta['delivery_stops'])) == c.stops


def test_wind_collects_intermediate_and_final_cells_and_costs_both():
    c = City(np.array([[0, 1, 2]]), (1, 3, 7, 8), (0, 0), ((0, 1), (0, 2)), Rules())
    target, cost, (move, used) = next(c.successors(c.initial))
    assert target == (2, 3, 1, 1)
    assert move.cells == (1, 2) and move.drifted
    assert cost == 10 and not used
    assert with_rules(c, wind=False)._moves[0, 0][0].cells == (1,)


def test_wall_cancels_drift_without_charging_wall():
    c = City(np.array([[0, 1, -1]]), (1, 3, 7, 8), (0, 0), ((0, 1),), Rules())
    target, cost, (move, _) = next(c.successors(c.initial))
    assert target[0] == 1 and cost == 3 and not move.drifted


def test_rush_uses_departure_phase_and_express_is_optional_single_use():
    c = City(np.array([[0, 1, 2]]), (1, 3, 7, 8), (0, 0), ((0, 2),), Rules(wind=False, start_phase=2))
    moves = list(c.successors(c.initial))
    normal, express = moves[:2]
    assert normal[1] == 6 and normal[0][3] == 1
    assert express[1] == 3 and express[0][3] == 0
    assert normal[0][2] == 3
    assert all(not action[1] for _, _, action in c.successors(express[0]))
    wait = [v for v in moves if v[2][0].action == 'WAIT']
    assert len(wait) == 1 and wait[0][1] == 1 and wait[0][0][2] == 3
    assert next(with_rules(c, rush=False).successors(c.initial))[1] == 3


@pytest.mark.parametrize('algorithm', ALGORITHMS)
def test_all_searches_return_valid_complete_routes(algorithm):
    c = tiny()
    r = search(c, algorithm, depth_limit=10, max_expansions=50000)
    assert r['status'] == 'Solved'
    assert replay(c, r)[-1]['cost'] == r['cost']
    assert r['peak_bytes'] > 0 and r['runtime_ms'] >= 0
    if algorithm in ('UCS', 'A*'):
        assert r['cost'] == 7
    if algorithm in ('BFS', 'IDS'):
        assert r['steps'] == 5


@pytest.mark.parametrize('seed', range(5))
def test_admissible_search_and_heuristics_against_bellman_oracle(seed):
    rng = np.random.default_rng(seed)
    c = City(rng.integers(0, 4, (2, 3)), (1, 3, 7, 8), (0, 0), ((0, 2), (1, 0)),
             Rules(start_phase=seed % 6))
    values = exact_values(c)
    for heuristic in ('MST', 'Nearest', 'Farthest', 'NoTree'):
        r = search(c, 'A*', heuristic)
        assert r['cost'] == values[c.initial]
        replay(c, r)
        for state, optimal in values.items():
            h = c.estimate(state, heuristic)
            assert h <= optimal + 1e-9
            if heuristic != 'MST':
                for target, cost, _ in c.successors(state):
                    assert h <= cost+c.estimate(target, heuristic)+1e-9
    assert search(c, 'UCS')['cost'] == values[c.initial]


def test_mst_can_connect_multiple_stops_directly_to_the_courier():
    city = City(np.zeros((3, 3), dtype=int), (1, 3, 7, 8), (1, 1),
                ((0, 1), (1, 0), (1, 2)), Rules(wind=False, rush=False, express=False))
    # Three edges from the courier cost 3. Connecting the stops first and
    # adding one courier edge would cost 5.
    assert city.estimate(city.initial, 'MST') == 3
    assert city.estimate(city.initial, 'NoTree') == 1
    assert search(city)['heuristic'] == 'MST'
    assert search(city)['cost'] == search(city, 'UCS')['cost'] == 5


def test_real_budgets_and_cutoffs_are_distinct():
    c = tiny()
    assert search(c, 'A*', memory_mb=0.00001)['status'] == 'Memory limit'
    assert search(c, 'A*', max_expansions=1)['status'] == 'Expansion limit'
    assert search(c, 'DLS', depth_limit=0)['status'] == 'Depth cutoff'
    assert search(c, 'A*', time_limit=1e-12)['status'] == 'Time limit'
    # The tracer must also be released after a bounded failure.
    assert search(c, 'A*')['status'] == 'Solved'


def test_json_roundtrip_and_validation():
    c = tiny()
    restored = City.from_dict(c.to_dict())
    assert restored.to_dict() == c.to_dict()
    assert search(restored)['cost'] == search(c)['cost']
    with pytest.raises(ValueError):
        City(np.array([[0, -1, 0]]), (1, 3, 7, 8), (0, 0), ((0, 2),))
    with pytest.raises(ValueError):
        replace(Rules(), period=4)
    with pytest.raises(ValueError):
        tiny(rush_multiplier=0)
    with pytest.raises(ValueError):
        search(c, memory_mb=float('nan'))

