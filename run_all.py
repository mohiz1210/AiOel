"""One command regenerates the official instance, experiments, figures and paper."""
from __future__ import annotations
import argparse
from collections import Counter
from dataclasses import asdict
import csv
import hashlib
from importlib.metadata import version
import json
import math
import platform
from pathlib import Path
from statistics import mean, stdev
from time import perf_counter
from timeit import repeat
import tracemalloc

import numpy as np
from scipy.stats import t

from engine import (ALGORITHMS, CMS_IDS, DEFAULT_HEURISTIC, HEURISTICS, MEMBERS, ROOT, STAMP, TERRAINS,
                    City, load_official, replay, search, with_rules)
from oel_instance import make_instance

RESULTS = ROOT/'results'
BUDGET = dict(depth_limit=160, max_expansions=100000, memory_mb=64.0, time_limit=15.0)


def save_csv(name, rows):
    if not rows:
        raise ValueError(f'Cannot save empty results: {name}')
    RESULTS.mkdir(exist_ok=True)
    path = RESULTS/f'{name}.csv'
    with path.open('w', encoding='utf-8-sig', newline='') as file:
        writer = csv.DictWriter(file, fieldnames=[*rows[0], 'Team'])
        writer.writeheader()
        writer.writerows(dict(row, Team=STAMP) for row in rows)
    return path


def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, allow_nan=False), encoding='utf-8')


def interval(values):
    values = [float(v) for v in values if v is not None and math.isfinite(float(v))]
    if not values:
        return dict(n=0, mean=None, lower95=None, upper95=None)
    center = mean(values)
    if len(values) < 2:
        return dict(n=1, mean=center, lower95=None, upper95=None)
    margin = float(t.ppf(.975, len(values)-1))*stdev(values)/math.sqrt(len(values))
    return dict(n=len(values), mean=center, lower95=center-margin, upper95=center+margin)


def metrics(result):
    return {key: value for key, value in result.items() if key not in ('route', 'actions')}


def regenerate_official():
    meta, grid = make_instance(CMS_IDS)
    expected = load_official()
    if meta['instance_id'] != expected.instance_id:
        raise AssertionError('The supplied IDs do not match the saved official instance.')
    np.save(ROOT/'instance'/f"grid_{meta['instance_id']}.npy", grid, allow_pickle=False)
    save_json(ROOT/'instance'/'instance.json', meta)
    return load_official()


def scenarios(official, count):
    seed = int(hashlib.sha256('|'.join(sorted(CMS_IDS)).encode()).hexdigest()[:16], 16)
    rng = np.random.default_rng(seed)
    yield 0, seed, official
    for number in range(1, count+1):
        sub_seed = int(rng.integers(0, 2**32))
        local = np.random.default_rng(sub_seed)
        grid = official.grid.copy()
        changed = local.choice(official.free, len(official.free)//5, replace=False)
        grid.ravel()[changed] = local.integers(0, 4, len(changed))
        selected = local.choice(sorted(official.component), 5, replace=False)
        start, *stops = [official.point(int(c)) for c in selected]
        city = City(grid, official.costs, start, tuple(stops), official.rules, f'random-{number:02}')
        yield number, sub_seed, city


def benchmark(city):
    def loop():
        return np.array([[math.inf if cell < 0 else city.costs[cell] for cell in row]
                         for row in city.grid])
    assert np.array_equal(loop(), city.vector_cost_map())
    vectors = [s/100*1000 for s in repeat(city.vector_cost_map, number=100, repeat=7)]
    loops = [s/100*1000 for s in repeat(loop, number=100, repeat=7)]
    save_csv('cost_map', [dict(method=name, repetitions=100, **interval(values))
                          for name, values in [('Vectorized', vectors), ('Python loop', loops)]])
    return mean(loops)/mean(vectors)


def consistency(city):
    city.prepare_heuristics()
    rows = []
    # Enumerate all position/mask/phase/resource states in the depot component,
    # including states not encountered by any selected route.
    for heuristic in (DEFAULT_HEURISTIC, 'Nearest', 'Farthest', 'NoTree'):
        edges = violations = 0
        maximum = 0.0
        for cell in sorted(city.component):
            for mask in range(city.goal+1):
                for phase in range(city.rules.period):
                    for permit in (0, 1):
                        state = (cell, mask, phase, permit)
                        h = city.estimate(state, heuristic)
                        for target, cost, _ in city.successors(state):
                            excess = h-cost-city.estimate(target, heuristic)
                            edges += 1
                            violations += excess > 1e-9
                            maximum = max(maximum, excess)
        rows.append(dict(heuristic=heuristic, edges=edges, violations=violations,
                         max_excess=maximum, states=len(city.component)*(city.goal+1)*city.rules.period*2))
        if heuristic != DEFAULT_HEURISTIC:
            assert violations == 0, (heuristic, violations)
    save_csv('consistency', rows)
    return rows


def summaries(rows, key, name):
    summary = []
    for configuration in dict.fromkeys(row[key] for row in rows):
        subset = [row for row in rows if row[key] == configuration]
        for metric in ('cost', 'expanded', 'runtime_ms', 'peak_bytes'):
            values = [row[metric] for row in subset]
            summary.append(dict(configuration=configuration, metric=metric,
                                solved=sum(row['status']=='Solved' for row in subset),
                                total=len(subset), **interval(values)))
    save_csv(name, summary)
    return summary


def paired_ablation(rows):
    differences = []
    for scenario in sorted({row['scenario'] for row in rows}):
        pair = {row['heuristic']: row for row in rows if row['scenario'] == scenario}
        for metric in ('cost', 'expanded', 'runtime_ms', 'peak_bytes'):
            full, reduced = pair[DEFAULT_HEURISTIC][metric], pair['NoTree'][metric]
            differences.append(dict(scenario=scenario, metric=metric,
                                    no_tree_minus_full=None if full is None or reduced is None else reduced-full))
    save_csv('ablation_pairs', differences)
    save_csv('ablation_summary', [dict(metric=metric, **interval(
        row['no_tree_minus_full'] for row in differences if row['metric'] == metric))
        for metric in ('cost', 'expanded', 'runtime_ms', 'peak_bytes')])


def experiment_suite(random_count=20):
    started = perf_counter()
    official = regenerate_official()
    print(STAMP, flush=True)
    print(f'Instance {official.instance_id}: {official.grid.shape}; wind drift enabled, '
          'tunnel routing pending, optional rush and express disabled in the baseline.', flush=True)
    speedup = benchmark(official)
    algorithm_rows, heuristic_rows, setup_rows = [], [], []
    routes, candidate_examples = {}, []
    scenario_manifest = []
    for number, seed, city in scenarios(official, random_count):
        path = RESULTS/'scenarios'/f'scenario_{number:02}.json'
        save_json(path, dict(**city.to_dict(), scenario=number, seed=seed, members=MEMBERS))
        scenario_manifest.append(dict(scenario=number, seed=seed, file=str(path.relative_to(ROOT))))
        tracemalloc.start()
        setup_started = perf_counter()
        city.prepare_heuristics()
        setup_peak = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        setup_rows.append(dict(scenario=number, runtime_ms=(perf_counter()-setup_started)*1000,
                               peak_bytes=setup_peak))
        measured = {}
        for algorithm in ALGORITHMS:
            result = search(city, algorithm, **BUDGET)
            replay(city, result)
            measured[algorithm] = result
            algorithm_rows.append(dict(scenario=number, seed=seed, **metrics(result)))
            if number == 0 and result['status'] == 'Solved':
                routes[algorithm] = replay(city, result)
            print(f'[{number+1}/{random_count+1}] {algorithm}: {result["status"]}; '
                  f'cost={result["cost"]}; expanded={result["expanded"]}', flush=True)
        for heuristic in HEURISTICS:
            result = measured['A*'] if heuristic == DEFAULT_HEURISTIC else search(city, 'A*', heuristic, **BUDGET)
            replay(city, result)
            reference = measured['UCS']['cost']
            gap = None if reference is None or result['cost'] is None else result['cost']-reference
            if heuristic != 'Weighted' and gap is not None:
                assert abs(gap) < 1e-9
            row = dict(scenario=number, seed=seed, **metrics(result), gap=gap)
            heuristic_rows.append(row)
            if heuristic == 'Weighted' and gap is not None and gap > 0:
                candidate_examples.append((city, number, measured['A*'], result, reference))
            print(f'  heuristic {heuristic}: {result["status"]}; cost={result["cost"]}', flush=True)
        # Incremental CSV checkpoints retain real progress if interrupted.
        save_csv('algorithms', algorithm_rows)
        save_csv('heuristics', heuristic_rows)
    save_csv('preprocessing', setup_rows)
    algorithm_summary = summaries(algorithm_rows, 'algorithm', 'algorithm_summary')
    heuristic_summary = summaries(heuristic_rows, 'heuristic', 'heuristic_summary')
    paired_ablation(heuristic_rows)
    save_json(RESULTS/'official_routes.json', dict(members=MEMBERS, routes=routes))
    print('Checking heuristic consistency over the official finite state space...', flush=True)
    consistent = consistency(official)
    print('Running memory-budget and twist ablations...', flush=True)
    memory_rows = []
    for budget in (.03125, .125, .5, 2.0, 8.0):
        for algorithm in ('IDS', 'A*'):
            result = search(official, algorithm, **dict(BUDGET, memory_mb=budget, max_expansions=20000))
            memory_rows.append(dict(memory_limit_mib=budget, **metrics(result)))
    save_csv('memory_limits', memory_rows)
    twist_rows = []
    for label, changes in [('Wind baseline', {}), ('No wind', dict(wind=False)),
                           ('Optional rush', dict(rush=True)),
                           ('Optional rush and proposed express', dict(rush=True, express=True))]:
        city = with_rules(official, **changes)
        result = search(city, 'A*', **BUDGET)
        replay(city, result)
        twist_rows.append(dict(configuration=label, **metrics(result)))
    save_csv('twist_ablation', twist_rows)
    if not candidate_examples:
        raise AssertionError('No measured inadmissible cost gap; add scenarios instead of inventing an example.')
    # Repeated paired timings reduce the chance that one noisy sample is called faster.
    example = None
    for city, number, baseline, weighted, optimum in candidate_examples:
        full_runs = [search(city, 'A*', DEFAULT_HEURISTIC, **BUDGET) for _ in range(5)]
        weighted_runs = [search(city, 'A*', 'Weighted', **BUDGET) for _ in range(5)]
        faster = mean(r['runtime_ms'] for r in weighted_runs) < mean(r['runtime_ms'] for r in full_runs)
        if faster:
            example = dict(scenario=number, optimal_cost=optimum, weighted_cost=weighted['cost'],
                           gap=weighted['cost']-optimum,
                           default_runtime=interval(r['runtime_ms'] for r in full_runs),
                           weighted_runtime=interval(r['runtime_ms'] for r in weighted_runs),
                           default_expanded=baseline['expanded'], weighted_expanded=weighted['expanded'],
                           members=MEMBERS)
            break
    if example is None:
        raise AssertionError('Inadmissible gaps exist, but none was faster in the repeated measurements.')
    save_json(RESULTS/'inadmissible_example.json', example)
    save_csv('inadmissible_timings', [dict(configuration=label, repetition=i+1,
        runtime_ms=r['runtime_ms'], cost=r['cost'], expanded=r['expanded'])
        for label, runs in [(DEFAULT_HEURISTIC, full_runs), ('Weighted', weighted_runs)] for i, r in enumerate(runs)])
    manifest = dict(instance_id=official.instance_id, members=MEMBERS, random_scenarios=random_count,
                    default_heuristic=DEFAULT_HEURISTIC,
                    scenarios=scenario_manifest, budget=BUDGET, rules=asdict(official.rules),
                    python=platform.python_version(), platform=platform.platform(), processor=platform.processor(),
                    packages={p: version(p) for p in ('numpy', 'scipy', 'matplotlib', 'streamlit', 'plotly')},
                    cost_map_speedup=speedup, experiment_seconds=perf_counter()-started,
                    source_sha256={p: hashlib.sha256((ROOT/p).read_bytes()).hexdigest()
                                   for p in ('engine.py', 'run_all.py', 'oel_instance.py', 'team.py')},
                    note='Timing includes tracemalloc overhead. Setup is separately measured. '
                         'Cost intervals condition on successful runs; resource intervals include all attempts. '
                         'Random worlds share official obstacle topology and are not independent city samples.')
    save_json(RESULTS/'manifest.json', manifest)
    print(f'{STAMP}\nExperiments complete in {manifest["experiment_seconds"]:.1f}s.', flush=True)
    return algorithm_summary, heuristic_summary, consistent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--random-scenarios', type=int, default=20)
    parser.add_argument('--artifacts-only', action='store_true', help='Rebuild figures and paper from saved measurements.')
    args = parser.parse_args()
    if args.random_scenarios < 20:
        parser.error('The assignment requires at least 20 additional random scenarios.')
    if not args.artifacts_only:
        experiment_suite(args.random_scenarios)
    from reporting import build_artifacts
    build_artifacts()


if __name__ == '__main__':
    main()
