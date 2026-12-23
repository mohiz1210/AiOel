"""Daily parcel generation, MRV with forward checking, and min-conflicts."""

from collections import defaultdict
from dataclasses import dataclass
from itertools import groupby
from random import Random
from time import perf_counter


SLOT_BUDGET = 30


@dataclass(frozen=True)
class Parcel:
    id: int
    location: tuple[int, int]
    kind: str
    earliest: int
    latest: int


@dataclass(frozen=True)
class Schedule:
    assignments: dict
    launches: dict
    status: str
    attempts: int
    seconds: float


def launch_slots(settings, closed=(), disabled=()):
    return dict(zip(
        (v for v in range(settings['fleet_size']) if v not in disabled),
        (slot for slot in range(settings['horizon_slots']) if slot not in closed
         for _ in range(settings['charging_bays'])),
    ))


def generate_parcels(router, seed, *, stress=False):
    """Generate varied feasible windows from hidden vehicle-slot batches."""
    rng = Random(seed)
    config = router.settings
    city = router.city
    sites = sorted((city.point(cell) for cell in city.component if cell != city.initial[0]),
                   key=lambda point: (sum(abs(a - b) for a, b in zip(point, city.start)), point))
    sites = sites[:max(4, config['fleet_size'])]
    horizon = config['horizon_slots']
    width = min(horizon, config['time_window_width_slots'])
    capacity = config['vehicle_capacity']
    plan = launch_slots(config)
    count = config['stress_test_parcels' if stress else 'parcels_per_day']
    batches = [(vehicle, slot) for slot in range(horizon) for vehicle in plan if slot >= plan[vehicle]]
    if count > len(batches) * capacity:
        raise ValueError('The requested count exceeds the generated fleet capacity.')
    locations = {v: rng.choice(sites) for v in plan}
    records = []
    for index in range(count):
        vehicle, slot = batches[index % len(batches)]
        first = rng.randint(max(0, slot - width + 1), min(slot, horizon - width))
        kind = rng.choice(config['vehicle_capabilities'][vehicle])
        records.append((locations[vehicle], kind, first, first + width - 1))
    rng.shuffle(records)
    return [Parcel(index, *record) for index, record in enumerate(records, 1)]


class FleetProblem:
    def __init__(self, router, parcels, *, first_slot=0, closed=(), disabled=(), positions=None, launches=None):
        self.router = router
        self.parcels = {parcel.id: parcel for parcel in parcels}
        config = router.settings
        self.capacity = config['vehicle_capacity']
        self.first_slot = first_slot
        self.positions = positions or {}
        self.launches = (launch_slots(config, closed, disabled) if launches is None
                         else {vehicle: slot for vehicle, slot in launches.items() if vehicle not in disabled})
        self.domains = {
            parcel.id: tuple((vehicle, slot) for slot in range(max(first_slot, parcel.earliest), parcel.latest + 1)
                             for vehicle, launch in self.launches.items()
                             if slot >= launch and parcel.kind in config['vehicle_capabilities'][vehicle])
            for parcel in parcels
        }

    def travel_ok(self, start, end, previous_slot, slot):
        if start == end:
            return True
        city = self.router.city
        # Add a conservative scheduling buffer when wind is active.
        reserve = city.minimum_cost if city.rules.wind else 0
        return self.router.cost(start, end) + reserve <= (slot - previous_slot) * SLOT_BUDGET

    def vehicle_conflicts(self, vehicle, jobs):
        previous_location = self.positions.get(vehicle, self.router.city.start)
        previous_slot = max(self.first_slot, self.launches[vehicle]) - 1
        conflicts = 0
        ordered = sorted(jobs, key=lambda job: job[1])
        for slot, group in groupby(ordered, key=lambda job: job[1]):
            destinations = [self.parcels[parcel_id].location for parcel_id, _ in group]
            location = destinations[0]
            conflicts += max(0, len(destinations) - self.capacity)
            conflicts += sum(point != location for point in destinations)
            conflicts += not self.travel_ok(previous_location, location, previous_slot, slot)
            previous_location, previous_slot = location, slot
        return conflicts

    def backtracking(self, *, limit=25_000):
        started = perf_counter()
        attempts = 0
        assignment = {}
        jobs = defaultdict(list)

        def available(parcel, value):
            vehicle, slot = value
            return not self.vehicle_conflicts(vehicle, [*jobs[vehicle], (parcel, slot)])

        def visit(domains):
            nonlocal attempts
            if not domains:
                return True
            parcel = min(domains, key=lambda item: (len(domains[item]), self.parcels[item].latest, item))
            values = sorted(domains[parcel], key=lambda value: (
                (value[1] not in [slot for _, slot in jobs[value[0]]]), value[1], value[0],
            ))
            for value in values:
                if attempts >= limit:
                    break
                attempts += 1
                vehicle, slot = value
                jobs[vehicle].append((parcel, slot))
                assignment[parcel] = value
                reduced = {
                    item: tuple(choice for choice in domain if choice[0] != vehicle or available(item, choice))
                    for item, domain in domains.items() if item != parcel
                }
                if all(reduced.values()) and visit(reduced):
                    return True
                jobs[vehicle].pop()
                assignment.pop(parcel)
            return False

        domains = {parcel: tuple(value for value in domain if available(parcel, value))
                   for parcel, domain in self.domains.items()}
        solved = visit(domains)
        status = 'Solved' if solved else 'Assignment limit' if attempts >= limit else 'Infeasible'
        return Schedule(assignment, self.launches, status, attempts, perf_counter() - started)

    def min_conflicts(self, seed, *, limit=1200):
        started = perf_counter()
        rng = Random(seed)
        if any(not domain for domain in self.domains.values()):
            return Schedule({}, self.launches, 'Infeasible', 0, perf_counter() - started)
        attempts = 0
        best = {}
        best_score = float('inf')
        for _ in range(4):
            assignments = {}
            jobs = {vehicle: {} for vehicle in self.launches}

            def score(vehicle):
                return self.vehicle_conflicts(vehicle, jobs[vehicle].items())

            def place(parcel):
                nonlocal attempts
                candidates = []
                baseline = {vehicle: score(vehicle) for vehicle in self.launches}
                for vehicle, slot in self.domains[parcel]:
                    previous = jobs[vehicle].get(parcel)
                    jobs[vehicle][parcel] = slot
                    penalty = score(vehicle) - baseline[vehicle]
                    if previous is None:
                        del jobs[vehicle][parcel]
                    else:
                        jobs[vehicle][parcel] = previous
                    attempts += 1
                    candidates.append((penalty, rng.random(), vehicle, slot))
                _, _, vehicle, slot = min(candidates)
                jobs[vehicle][parcel] = slot
                assignments[parcel] = (vehicle, slot)

            for parcel in sorted(self.parcels, key=lambda item: (len(self.domains[item]), rng.random())):
                place(parcel)
            for _ in range(limit // 4 + 1):
                conflicts = {vehicle: score(vehicle) for vehicle in self.launches}
                total = sum(conflicts.values())
                if total < best_score:
                    best, best_score = assignments.copy(), total
                if total == 0:
                    return Schedule(assignments, self.launches, 'Solved', attempts, perf_counter() - started)
                vehicle = rng.choice([vehicle for vehicle, value in conflicts.items() if value])
                parcel = rng.choice(list(jobs[vehicle]))
                del jobs[vehicle][parcel]
                place(parcel)
        return Schedule(best, self.launches, 'Conflict limit', attempts, perf_counter() - started)

    def partial(self):
        """Retain feasible work when disruptions make a full schedule unavailable."""
        assignments = {}
        jobs = defaultdict(list)
        ordered = sorted(self.parcels, key=lambda item: (self.parcels[item].latest, len(self.domains[item]), item))
        for parcel in ordered:
            for vehicle, slot in self.domains[parcel]:
                if not self.vehicle_conflicts(vehicle, [*jobs[vehicle], (parcel, slot)]):
                    jobs[vehicle].append((parcel, slot))
                    assignments[parcel] = (vehicle, slot)
                    break
        return assignments
