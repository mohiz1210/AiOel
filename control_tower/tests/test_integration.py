from collections import Counter

import numpy as np
import pytest

from control_tower import dispatcher
from control_tower.risk import DelayModel
from control_tower.routing import Router
from control_tower.scheduling import FleetProblem, generate_parcels, launch_slots
from control_tower.simulation import simulate_day
from engine import search


@pytest.fixture(scope='module')
def router():
    return Router()


def test_router_keeps_oel_world_intact(router):
    before = router.city.to_dict()
    multiplier = router.risk_multipliers((.1, .8))
    assert np.all(multiplier[router.city.grid != 0] == 1)
    assert np.max(multiplier) > 1
    _, baseline, trace = router.plan(router.city.start, router.city.stops)
    assert trace and baseline['cost'] == search(router.city)['cost']
    _, adjusted, trace = router.plan(router.city.start, router.city.stops, risk=multiplier)
    assert trace and adjusted['cost'] >= baseline['cost']
    assert router.city.to_dict() == before


@pytest.mark.parametrize('stress', [False, True])
def test_solver_satisfies_parcel_constraints(router, stress):
    parcels = generate_parcels(router, 658, stress=stress)
    csp = FleetProblem(router, parcels)
    result = csp.min_conflicts(658, limit=100) if stress else csp.backtracking(limit=2000)
    assert result.status == 'Solved'
    assert set(result.assignments) == {p.id for p in parcels}
    for key, value in result.assignments.items():
        assert value in csp.domains[key]
    for vehicle in result.launches:
        assert csp.vehicle_conflicts(vehicle, [
            (key, slot) for key, (assigned, slot) in result.assignments.items() if assigned == vehicle
        ]) == 0
    assert max(Counter(result.launches.values()).values()) <= router.settings['charging_bays']
    assert 0 not in launch_slots(router.settings, closed=(0,)).values()


def test_risk_inference_agrees_with_rejection_sampling(router):
    model = DelayModel(router.settings['bn_extra_causes'])
    for _, target, evidence in model.queries():
        expected = model.exact(target, evidence)
        actual, accepted = model.rejection(target, evidence, 100_000)
        assert accepted > 100
        assert actual == pytest.approx(expected, abs=.035)
    queries = model.queries()
    assert model.exact(queries[3][1], queries[3][2]) < model.exact(queries[2][1], queries[2][2])


def test_day_reacts_to_every_generated_event(router):
    day = simulate_day(router, 658, 'C2')
    assert [item['Event'] for item in day.changes] == [item['type'] for item in router.settings['disruptions']]
    assert len({row['Parcel'] for row in day.deliveries}) == len(day.deliveries)
    assert 0 < day.metrics()['On-time rate'] <= 1
    assert sum(row['Replans'] for row in day.deliveries) > 0
    replays = [row for row in day.deliveries if row['Replay']]
    assert replays
    rival_moves = 0
    for row in replays:
        frames = row['Replay']
        assert frames[0][0] == row['Route'][0]
        for courier, rival in frames:
            for r, c in filter(None, (courier, rival)):
                assert 0 <= r < router.city.height and 0 <= c < router.city.width
                assert router.city.grid[r, c] >= 0
        for (courier, rival), (next_courier, next_rival) in zip(frames, frames[1:]):
            if courier != next_courier:
                assert rival == next_rival
                assert sum(abs(a - b) for a, b in zip(courier, next_courier)) == 1
            if rival and next_rival and rival != next_rival:
                assert courier == next_courier
                assert sum(abs(a - b) for a, b in zip(rival, next_rival)) == 1
                rival_moves += 1
        if row['Status'] == 'Intercepted':
            assert frames[-1][0] == frames[-1][1]
    assert rival_moves > 0


def test_dispatcher_validates_before_execution(router):
    with pytest.raises(ValueError):
        dispatcher.execute(router, 'plan_route', {'stops': [99]})
    with pytest.raises(ValueError):
        dispatcher.execute(router, 'simulate', {'seed': True, 'disruptions': False})
    with pytest.raises(ValueError):
        dispatcher.execute(router, 'reschedule', {'seed': 658, 'closed_slot': -1})
    for _, name, arguments in dispatcher.REQUESTS:
        dispatcher.validate(router, name, arguments)
    assert dispatcher.execute(router, 'plan_route', {'stops': [3, 1]})['ordered_stops'] == [3, 1]
