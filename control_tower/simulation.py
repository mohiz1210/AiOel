"""Run comparable fleet days and replan after slips or disruptions."""

from collections import defaultdict
from dataclasses import dataclass
from random import Random
from statistics import mean, stdev

from scipy.stats import t

from rival import RivalGame
from team import STAMP
from control_tower.risk import DelayModel
from control_tower.scheduling import FleetProblem, Parcel, SLOT_BUDGET, generate_parcels, launch_slots


@dataclass(frozen=True)
class Day:
    parcels: tuple
    deliveries: tuple
    changes: tuple
    interceptions: int

    def metrics(self):
        return {
            'On-time rate': sum(row['Status'] == 'On time' for row in self.deliveries) / max(1, len(self.parcels)),
            'Travel cost': sum(row['Travel cost'] for row in self.deliveries),
            'Interceptions': self.interceptions,
        }


def delay_profile(risk, slot, horizon):
    rush_hour = int(slot in {horizon // 3, horizon // 3 + 1, horizon - 2})
    return [risk.exact('delay', {'rush_hour': rush_hour, 'congestion': congestion})
            for congestion in (0, 1)]


def _baseline(router, parcels, slot, launches):
    """Assign parcels in input order using eligible vehicles and a simple load limit."""
    capacity = router.settings['vehicle_capacity']
    loads = defaultdict(int)
    assignments = {}
    for parcel in parcels:
        choices = ((vehicle, time) for time in range(max(slot, parcel.earliest), parcel.latest + 1)
                   for vehicle, launch in launches.items()
                   if time >= launch and parcel.kind in router.settings['vehicle_capabilities'][vehicle]
                   and loads[vehicle, time] < capacity)
        chosen = next(choices, None)
        if chosen is not None:
            assignments[parcel.id] = chosen
            loads[chosen] += 1
    return assignments


def _travel(router, start, goal, *, slot, risk, blocked, rivals, seed):
    rng = Random(seed)
    city = router.city
    position = start
    phase = slot % city.rules.period
    total = elapsed = replans = 0
    path = [start]
    opponents = list(rivals)
    rival_paths = [[opp] if opp is not None else [] for opp in opponents]
    frames = [(position, *opponents)]

    def finished(status):
        return (float(total), status, replans, tuple(path), tuple(opponents),
                tuple(tuple(rp) for rp in rival_paths), tuple(frames))

    if any(opp is not None and position == opp for opp in opponents):
        return finished('Intercepted')
    while position != goal and elapsed < SLOT_BUDGET:
        try:
            model, result, _ = router.plan(position, (goal,), phase=phase, risk=risk, blocked=blocked)
        except ValueError:
            return finished('Route unavailable')
        if result['status'] != 'Solved':
            return finished(result['status'])
        # Opponent positions are kept in the active component when roads close.
        changed = False
        for i, opp in enumerate(opponents):
            if opp is not None and model.cell(opp) not in model.component:
                opponents[i] = None
                changed = True
        if changed:
            frames.append((position, *opponents))
        chase = RivalGame(model, kind='interceptor') if any(opp is not None for opp in opponents) else None
        state = model.initial
        slipped = False
        for destination, action in zip(result['route'][1:], result['actions']):
            move, use_permit = action
            if rng.random() < router.slip_probability:
                alternatives = [edge for edge in model.successors(state) if edge[0] != destination]
                if alternatives:
                    destination, _, (move, use_permit) = rng.choice(alternatives)
                    replans += 1
                    slipped = True
            points = tuple(map(model.point, move.cells))
            charge = move.base + (0 if use_permit else move.surcharge)
            terrain_charge = sum(city.cost_map[point] for point in points)
            if move.action == 'WAIT':
                terrain_charge = move.base
            elif move.base and charge != move.base:
                terrain_charge *= charge / move.base
            elapsed += terrain_charge
            total += terrain_charge
            path.extend(points)
            position = model.point(destination[0])
            phase = destination[2]
            for point in points:
                frames.append((point, *opponents))
                if any(opp is not None and point == opp for opp in opponents):
                    return finished('Intercepted')
            if chase is not None and position != goal:
                moved_any = False
                for i, opp in enumerate(opponents):
                    if opp is not None:
                        next_opp = model.point(chase.rival_reply(destination, model.cell(opp)))
                        opponents[i] = next_opp
                        rival_paths[i].append(next_opp)
                        moved_any = True
                if moved_any:
                    frames.append((position, *opponents))
                    if any(opp is not None and opp == position for opp in opponents):
                        return finished('Intercepted')
            state = destination
            if slipped or elapsed >= SLOT_BUDGET:
                break
    status = ('On time' if elapsed <= SLOT_BUDGET else 'Late') if position == goal else 'Slot budget'
    return finished(status)


def simulate_day(router, seed, configuration='C2', *, disruptions=True, risk_model=None, num_rivals=1):
    if configuration not in ('C0', 'C1', 'C2'):
        raise ValueError('Configuration must be C0, C1, or C2.')
    if not 1 <= num_rivals <= 5:
        raise ValueError('Number of rivals must be between 1 and 5.')
    parcels = generate_parcels(router, seed)
    settings = router.settings
    horizon = settings['horizon_slots']
    risk_model = risk_model or (DelayModel(settings['bn_extra_causes']) if configuration == 'C2' else None)
    outstanding = {parcel.id: parcel for parcel in parcels}
    positions = {}
    closed = set()
    disabled = set()
    blocked = set()
    swarm_until = 0
    assignments = {}
    launches = launch_slots(settings)
    deliveries, changes = [], []
    interceptions = 0
    events = {event['slot']: event for event in settings['disruptions']} if disruptions else {}
    rng = Random(seed)
    city = router.city
    candidates = sorted(city.point(cell) for cell in city.component if city.point(cell) != city.start)
    distance_to_depot = lambda cell: sum(abs(a - b) for a, b in zip(city.start, cell))
    nearby = [cell for cell in candidates if 2 <= distance_to_depot(cell) <= 5]
    pool = nearby if len(nearby) >= num_rivals else candidates
    opponents = tuple(rng.sample(pool, min(num_rivals, len(pool))))
    for slot in range(horizon):
        event = events.get(slot)
        if event:
            kind, target = event['type'], event['target']
            if kind == 'depot_outage':
                closed.update(range(slot, slot + target))
                remaining = [vehicle for vehicle, launch in launches.items() if launch >= slot]
                available = (future for future in range(slot, horizon) if future not in closed
                             for _ in range(settings['charging_bays']))
                launches = {vehicle: launch for vehicle, launch in launches.items() if launch < slot}
                launches.update(zip(remaining, available))
            elif kind == 'vehicle_breakdown':
                disabled.add(target)
                launches.pop(target, None)
            elif kind == 'road_closure':
                location = city.stops[target % len(city.stops)]
                blocked.update(city.point(cell) for cell in city._adj[city.cell(location)]
                               if city.point(cell) != city.start)
            elif kind == 'rush_parcel':
                for index in range(target):
                    parcel = Parcel(len(parcels) + 1, city.stops[index % len(city.stops)], 'standard',
                                    slot, min(horizon - 1, slot + 2))
                    parcels.append(parcel)
                    outstanding[parcel.id] = parcel
            elif kind == 'rival_swarm':
                swarm_until = slot + target
        if slot == 0 or event:
            remaining = [parcel for parcel in outstanding.values() if parcel.latest >= slot]
            if configuration == 'C0':
                assignments = _baseline(router, remaining, slot, launches)
                status = 'Baseline'
            else:
                problem = FleetProblem(router, remaining, first_slot=slot, positions=positions, launches=launches)
                schedule = (problem.min_conflicts(seed + slot, limit=160) if event
                            else problem.backtracking(limit=1200))
                if not event and schedule.status == 'Assignment limit':
                    schedule = problem.min_conflicts(seed, limit=320)
                assignments = schedule.assignments if schedule.status == 'Solved' else {}
                status = schedule.status
                if schedule.status != 'Solved':
                    assignments = problem.partial()
                    if assignments:
                        status = 'Partial reschedule'
            if event:
                changes.append({'Slot': slot, 'Event': event['type'], 'Status': status,
                                'Scheduled': len(assignments), 'Team': STAMP})
        by_vehicle = defaultdict(list)
        for parcel_id, (vehicle, time) in assignments.items():
            if time == slot and parcel_id in outstanding:
                by_vehicle[vehicle].append(outstanding[parcel_id])
        multiplier = (router.risk_multipliers(delay_profile(risk_model, slot, horizon))
                      if configuration == 'C2' and by_vehicle else None)
        for vehicle, batch in sorted(by_vehicle.items()):
            by_destination = defaultdict(list)
            for parcel in batch:
                by_destination[parcel.location].append(parcel)
            slot_cost = 0
            for location, drops in by_destination.items():
                start = positions.get(vehicle, city.start)
                if slot < swarm_until:
                    nearest = [point for point in sorted(candidates, key=lambda point: (
                        sum(abs(a - b) for a, b in zip(start, point)), point)) if point != start]
                    opponents = tuple(nearest[:len(opponents)])
                cost, status, replans, path, opponents, rival_paths, frames = _travel(
                    router, start, location, slot=slot, risk=multiplier, blocked=tuple(blocked),
                    rivals=opponents, seed=seed * 100_000 + slot * 1000 + vehicle * 50 + drops[0].id,
                )
                slot_cost += cost
                if status == 'On time' and slot_cost > SLOT_BUDGET:
                    status = 'Late'
                positions[vehicle] = path[-1]
                interceptions += status == 'Intercepted'
                for index, parcel in enumerate(drops):
                    deliveries.append({'Parcel': parcel.id, 'Vehicle': vehicle + 1, 'Slot': slot,
                                       'Status': status, 'Travel cost': cost if index == 0 else 0,
                                       'Replans': replans if index == 0 else 0, 'Route': path if index == 0 else (),
                                       'Rival route': rival_paths[0] if (index == 0 and rival_paths) else (),
                                       'Rival routes': rival_paths if index == 0 else (),
                                       'Replay': frames if index == 0 else (),
                                       'Team': STAMP})
                    outstanding.pop(parcel.id)
    return Day(tuple(parcels), tuple(deliveries), tuple(changes), interceptions)


def confidence(values):
    center = mean(values)
    width = float(t.ppf(.975, len(values) - 1)) * stdev(values) / len(values) ** .5
    return center, center - width, center + width


def compare_days(router, days=10, seed=658):
    if days < 10:
        raise ValueError('Compare at least ten days.')
    risk_model = DelayModel(router.settings['bn_extra_causes'])
    for mode in ('C0', 'C1', 'C2'):
        for day in range(days):
            result = simulate_day(router, seed + day, mode, risk_model=risk_model)
            yield {'Configuration': mode, 'Seed': seed + day, **result.metrics(), 'Team': STAMP}
