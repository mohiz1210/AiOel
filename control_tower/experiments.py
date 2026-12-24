"""One-command semester-project experiments with CSV evidence."""

import argparse
import csv
from collections import Counter
from pathlib import Path
from math import sqrt
from random import Random

from control_tower import dispatcher
from control_tower.risk import DelayModel
from control_tower.routing import Router
from control_tower.scheduling import FleetProblem, generate_parcels
from control_tower.simulation import compare_days, confidence
from rival import RivalGame, WEIGHTS
from hf_dispatch import token as hf_token
from team import STAMP


def write_rows(folder, name, rows):
    rows = list(rows)
    if not rows:
        return
    with (folder / f'{name}.csv').open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=[*dict.fromkeys(
            key for row in rows for key in row if key != 'Team'), 'Team'],
                                extrasaction='ignore')
        writer.writeheader()
        writer.writerows({**row, 'Team': STAMP} for row in rows)


def play_trial(router, game, seed, depth, prune=True, *, max_turns=100):
    """Drive the existing alternating search with experiment-specific weights."""
    city = router.city
    rng = Random(seed)
    state = city.initial
    candidates = sorted(city.component - {state[0]})
    nearby = [cell for cell in candidates if 3 <= game.distance(state[0], cell) <= 5]
    rival = rng.choice(nearby or candidates)
    turns = nodes = cutoffs = replans = 0
    status = 'Turn limit'
    if state[1] == city.goal:
        return {'Seed': seed, 'Outcome': 'Won', 'Turns': turns, 'Nodes': 0, 'Cutoffs': 0, 'Replans': 0, 'Delivered': 0}
    for turns in range(1, max_turns + 1):
        decision = game.choose(state, rival, depth, prune, max_nodes=100_000)
        nodes += decision['nodes']
        cutoffs += decision['cutoffs']
        if decision['choice'] is None:
            status = decision['status']
            break
        target, _, action, _ = decision['choice']
        if rng.random() < router.slip_probability:
            alternatives = [edge for edge in city.successors(state) if edge[0] != target]
            if alternatives:
                target, _, action = rng.choice(alternatives)
                replans += 1
        state = target
        if rival in action[0].cells:
            status = 'Intercepted'
            break
        if state[1] == city.goal:
            status = 'Won'
            break
        rival = game.rival_reply(state, rival)
        if state[0] == rival:
            status = 'Intercepted'
            break
    return {'Seed': seed, 'Outcome': status, 'Turns': turns, 'Nodes': nodes, 'Cutoffs': cutoffs,
            'Replans': replans, 'Delivered': state[1].bit_count()}


def rival_experiments(router, folder):
    kind = router.metadata['adversary']
    depth = router.metadata['adversary_search_depth']
    weights = [dict(WEIGHTS), dict(WEIGHTS, safety=5.0), dict(WEIGHTS, mobility=2.0),
               dict(WEIGHTS, progress=-1.7, safety=3.0)]
    tuning = []
    for index, candidate in enumerate(weights):
        game = RivalGame(router.city, weights=candidate, kind=kind)
        games = [play_trial(router, game, seed, depth, max_turns=80) for seed in range(901, 907)]
        tuning.append({'Candidate': index, **candidate, 'Wins': sum(g['Outcome'] == 'Won' for g in games),
                       'Delivered': sum(g['Delivered'] for g in games),
                       'Interceptions': sum(g['Outcome'] == 'Intercepted' for g in games)})
    chosen = max(tuning, key=lambda row: (row['Wins'], row['Delivered'], -row['Interceptions']))
    for row in tuning:
        row['Selected'] = row is chosen
    write_rows(folder, 'rival_tuning', tuning)
    game = RivalGame(router.city, weights=weights[chosen['Candidate']], kind=kind)
    city = router.city
    nearby = [cell for cell in sorted(city.component) if game.distance(city.initial[0], cell) == 4]
    rival = nearby[0] if nearby else min(city.component - {city.initial[0]})
    comparisons = []
    for level in range(1, depth + 1):
        for prune in (False, True):
            decision = game.choose(city.initial, rival, level, prune)
            comparisons.append({'Depth': level, 'Method': decision['method'], 'Nodes': decision['nodes'],
                                'Cutoffs': decision['cutoffs'], 'Status': decision['status'],
                                'Seconds': decision['runtime_ms'] / 1000})
    write_rows(folder, 'rival_nodes', comparisons)
    trials = [play_trial(router, game, seed, depth) for seed in range(1, 31)]
    write_rows(folder, 'rival_games', trials)
    outcomes = Counter('Win' if game['Outcome'] == 'Won' else 'Loss' if game['Outcome'] == 'Intercepted'
                       else 'Draw' for game in trials)
    rows = []
    n = len(trials)
    for name in ('Win', 'Draw', 'Loss'):
        share = outcomes[name] / n
        z = 1.96
        center = (share + z*z/(2*n)) / (1 + z*z/n)
        radius = z * sqrt(share*(1-share)/n + z*z/(4*n*n)) / (1+z*z/n)
        rows.append({'Outcome': name, 'Count': outcomes[name], 'Rate': share,
                     'Lower': max(0, center - radius), 'Upper': min(1, center + radius)})
    write_rows(folder, 'rival_intervals', rows)


def scheduling_experiments(router, folder):
    rows = []
    for stress in (False, True):
        for name in ('Backtracking', 'Min-conflicts'):
            # Start each comparison with the same empty route-cache state.
            router._cost.cache_clear()
            parcels = generate_parcels(router, 658, stress=stress)
            problem = FleetProblem(router, parcels)
            result = (problem.backtracking(limit=3000) if name == 'Backtracking'
                      else problem.min_conflicts(658, limit=320))
            rows.append({'Dataset': 'Stress' if stress else 'Daily', 'Parcels': len(parcels),
                         'Method': name, 'Status': result.status, 'Assignments tried': result.attempts,
                         'Seconds': result.seconds})
    write_rows(folder, 'schedule_comparison', rows)


def risk_experiments(router, folder):
    model = DelayModel(router.settings['bn_extra_causes'])
    write_rows(folder, 'risk_cpds', model.probability_rows())
    rows = []
    for label, target, evidence in model.queries():
        exact = model.exact(target, evidence)
        for count in (1000, 100_000):
            estimate, accepted = model.rejection(target, evidence, count)
            rows.append({'Query': label, 'Target': target, 'Evidence': str(evidence), 'Exact': exact,
                         'Samples': count, 'Accepted': accepted, 'Estimate': estimate})
    write_rows(folder, 'risk_queries', rows)
    west = model.exact('delay', {'congestion': 0, 'weather': 0, 'rush_hour': 0})
    east = model.exact('delay', {'congestion': 1, 'weather': 1, 'rush_hour': 1})
    costs = router.risk_multipliers((west, east))
    city = router.city
    for start in (city.start, *city.stops):
        goals = tuple(stop for stop in city.stops if stop != start)
        route, baseline, initial = router.plan(start, goals)
        _, adjusted, revised = router.plan(start, goals, risk=costs)
        points = lambda trace: [route.point(cell) for frame in trace for cell in frame['cells']]
        if initial and revised and points(initial) != points(revised):
            write_rows(folder, 'risk_route_example', [{
                'Start': start, 'Goals': goals, 'West risk': west, 'East risk': east,
                'Base objective': baseline['cost'], 'Risk-adjusted objective': adjusted['cost'],
                'Base moves': baseline['steps'], 'Risk-aware moves': adjusted['steps'],
                'Base route': str(points(initial)), 'Risk-aware route': str(points(revised)),
            }])
            return
    write_rows(folder, 'risk_route_example', [{'Status': 'No changed route found in tested starts'}])


def dispatcher_experiments(router, folder, api_key):
    rows = []
    for request, expected, expected_arguments in dispatcher.REQUESTS:
        tool = ''
        arguments = {}
        if not api_key:
            status = 'Skipped: no Hugging Face token or --skip-llm selected'
        else:
            try:
                tool, arguments = dispatcher.propose(router, request, api_key)
                status = ('Wrong tool' if tool != expected else 'Wrong arguments'
                          if arguments != expected_arguments else 'Correct')
                if status == 'Correct':
                    dispatcher.execute(router, tool, arguments)
            except (RuntimeError, ValueError) as error:
                status = str(error)
        rows.append({'Request': request, 'Expected tool': expected, 'Expected arguments': str(expected_arguments),
                     'Tool': tool, 'Arguments': str(arguments), 'Status': status})
    write_rows(folder, 'dispatcher_trials', rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=Path('control_tower/results'))
    parser.add_argument('--skip-llm', action='store_true', help='Record LLM checks as skipped even when a key exists.')
    parser.add_argument('--report', action='store_true', help='Compile the IEEE report after the experiments.')
    args = parser.parse_args()
    folder = args.output
    folder.mkdir(parents=True, exist_ok=True)
    router = Router()
    print(STAMP, flush=True)
    scheduling_experiments(router, folder)
    risk_experiments(router, folder)
    print('Scheduling and risk experiments complete.', flush=True)
    rival_experiments(router, folder)
    print('Rival experiments complete.', flush=True)
    rows = []
    for row in compare_days(router):
        rows.append(row)
        print(row['Configuration'], row['Seed'], f"on time {row['On-time rate']:.0%}", flush=True)
    write_rows(folder, 'daily_runs', [{k: v for k, v in row.items() if k != 'Team'} for row in rows])
    summary = []
    for mode in ('C0', 'C1', 'C2'):
        for metric in ('On-time rate', 'Travel cost', 'Interceptions'):
            center, lower, upper = confidence([row[metric] for row in rows if row['Configuration'] == mode])
            summary.append({'Configuration': mode, 'Metric': metric, 'Mean': center, 'Lower': lower, 'Upper': upper})
    write_rows(folder, 'daily_intervals', summary)
    dispatcher_experiments(router, folder, None if args.skip_llm else hf_token())
    print(f'Wrote semester measurements to {folder}.', flush=True)
    if args.report:
        from control_tower.paper import build

        build(folder)


if __name__ == '__main__':
    main()
