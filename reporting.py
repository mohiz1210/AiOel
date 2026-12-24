"""Build identified scientific figures and an actual IEEEtran conference paper."""
from __future__ import annotations
import csv
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
from statistics import mean
import zipfile

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
import numpy as np
from pypdf import PdfReader

from engine import ALGORITHMS, DEFAULT_HEURISTIC, HEURISTICS, MEMBERS, ROOT, STAMP, City

RESULTS = ROOT/'results'
FIGURES = RESULTS/'figures'
REPORT = ROOT/'report'
PDF_DIR = ROOT/'output'/'pdf'
INT_FIELDS = {'scenario', 'seed', 'n', 'solved', 'total', 'expanded', 'generated',
              'peak_bytes', 'frontier_peak', 'steps', 'iterations', 'edges', 'violations', 'states'}
FLOAT_FIELDS = {'cost', 'runtime_ms', 'gap', 'mean', 'lower95', 'upper95', 'memory_limit_mib',
                'max_excess', 'no_tree_minus_full'}


def read_csv(name):
    with (RESULTS/f'{name}.csv').open(encoding='utf-8-sig', newline='') as file:
        rows = list(csv.DictReader(file))
    for row in rows:
        for key, value in list(row.items()):
            if key in INT_FIELDS | FLOAT_FIELDS:
                row[key] = None if value == '' else (int(value) if key in INT_FIELDS else float(value))
    return rows


def tex(text):
    replacements = {'\\': r'\textbackslash{}', '&': r'\&', '%': r'\%', '_': r'\_',
                    '#': r'\#', '{': r'\{', '}': r'\}', '$': r'\$'}
    return ''.join(replacements.get(c, c) for c in str(text))


def ci(row, scale=1, digits=1):
    if row['mean'] is None:
        return '--'
    center = row['mean']/scale
    if row['lower95'] is None:
        return f'${center:.{digits}f}$'
    margin = (row['upper95']-row['lower95'])/2/scale
    return f'${center:.{digits}f} \\pm {margin:.{digits}f}$'


def stamp_figure(fig):
    fig.text(.5, .015, '\n'.join(f'{name} ({cms})' for name, cms in MEMBERS),
             ha='center', va='bottom', fontsize=6, color='#222222')


def save_figure(fig, name):
    stamp_figure(fig)
    fig.savefig(FIGURES/f'{name}.png', dpi=240, facecolor='white')
    fig.savefig(FIGURES/f'{name}.pdf', facecolor='white')
    plt.close(fig)


def figures(city, algorithm_summary, heuristic_summary):
    FIGURES.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({'font.size': 8, 'axes.titlesize': 9, 'axes.labelsize': 8,
                         'xtick.labelsize': 7, 'ytick.labelsize': 7, 'font.family': 'DejaVu Sans'})
    routes = json.loads((RESULTS/'official_routes.json').read_text())['routes']
    official_rows = {r['algorithm']: r for r in read_csv('algorithms') if r['scenario'] == 0}
    palette = ListedColormap(['#4b4453', '#e8edda', '#a6bf95', '#c1a286', '#91bdcc'])
    for algorithm, name in [('A*', 'route_astar'), ('Greedy', 'route_greedy')]:
        fig, ax = plt.subplots(figsize=(3.4, 3.5))
        fig.subplots_adjust(left=.14, right=.97, bottom=.20, top=.90)
        ax.imshow(city.grid+1, cmap=palette, vmin=0, vmax=4, interpolation='nearest')
        records = routes[algorithm]
        cells = [cell for row in records for cell in row['cells']]
        path = [city.point(c) for c in cells]
        ax.plot([p[1] for p in path], [p[0] for p in path], color='#b1254c', lw=1.15, label='Path incl. drift')
        ax.scatter([city.start[1]], [city.start[0]], marker='s', c='#1c5c44', s=28, zorder=5)
        for i, (r, c) in enumerate(city.stops):
            ax.scatter([c], [r], c='#f8d34f', edgecolors='#222222', s=28, zorder=6)
            ax.annotate(str(i+1), (c, r), (3, 4), textcoords='offset points', fontsize=7, weight='bold')
        ax.set(xlabel='Column', ylabel='Row', title=f'{algorithm}: cost {official_rows[algorithm]["cost"]:g}')
        ax.set_xticks(list(range(0, city.width - 1, 10)) + [city.width - 1])
        ax.set_yticks(list(range(0, city.height - 1, 10)) + [city.height - 1])
        save_figure(fig, name)
    for rows, names, name, title in [
        (algorithm_summary, ALGORITHMS, 'algorithm_resources',
         f'Budgeted search across {algorithm_summary[0]["total"]} scenarios'),
        (heuristic_summary, HEURISTICS, 'heuristic_resources', 'A* heuristic comparison')]:
        fig, axes = plt.subplots(2, 1, figsize=(3.4, 3.6), sharex=True)
        fig.subplots_adjust(left=.20, right=.97, bottom=.23, top=.90, hspace=.25)
        for ax, metric, divisor, label in zip(axes, ('expanded', 'peak_bytes'), (1000, 1024**2),
                                               ('Expanded (thousands)', 'Peak search MiB')):
            subset = {r['configuration']: r for r in rows if r['metric'] == metric}
            values = [subset[n]['mean']/divisor for n in names]
            errors = [(subset[n]['upper95']-subset[n]['lower95'])/2/divisor for n in names]
            ax.bar(range(len(names)), values, yerr=errors, capsize=2, color='#3c7469', ecolor='#333333')
            ax.set_ylabel(label)
            ax.grid(axis='y', alpha=.2)
            ax.set_axisbelow(True)
        axes[0].set_title(title)
        axes[-1].set_xticks(range(len(names)), names, rotation=25, ha='right')
        save_figure(fig, name)
    memory = read_csv('memory_limits')
    fig, ax = plt.subplots(figsize=(3.4, 2.9))
    fig.subplots_adjust(left=.19, right=.96, bottom=.25, top=.88)
    for algorithm, marker in [('IDS', 'o'), ('A*', 's')]:
        rows = [r for r in memory if r['algorithm'] == algorithm]
        ax.plot([r['memory_limit_mib'] for r in rows], [r['peak_bytes']/1024**2 for r in rows],
                marker=marker, label=algorithm, lw=1.1)
    ax.set(xscale='log', yscale='log', xlabel='Search allocation cap (MiB)',
           ylabel='Measured peak (MiB)', title='Official-instance memory limits')
    ax.grid(alpha=.2)
    ax.legend(fontsize=7)
    save_figure(fig, 'memory_limits')


def table(headers, rows, caption, wide=False):
    environment = 'table*' if wide else 'table'
    group = r'\\'.join(tex(f'{n} ({c})') for n, c in MEMBERS)
    lines = [f'\\begin{{{environment}}}[!t]', r'\centering\scriptsize',
             '\\caption{'+caption+'}', '\\begin{tabular}{'+'l'+'r'*(len(headers)-1)+'}',
             r'\toprule', ' & '.join(headers)+r' \\', r'\midrule']
    lines.extend(' & '.join(str(v) for v in row)+r' \\' for row in rows)
    lines.extend([r'\bottomrule', r'\end{tabular}',
                  r'\par\smallskip{\tiny\shortstack{'+group+'}}', f'\\end{{{environment}}}'])
    return '\n'.join(lines)


def reflex_example(city):
    """A specified local policy, simulated on the actual assigned transition model."""
    state = city.initial
    seen, history = {}, []
    for tick in range(2000):
        if state[1] == city.goal:
            return 'The local cheapest-move policy completes this run; it offers no general cost guarantee.'
        if state in seen:
            cycle = history[seen[state]:]
            points = list(dict.fromkeys(city.point(s[0]) for s in cycle))[:3]
            return ('On the official city, the reflex rule ``choose the cheapest immediate cardinal action'' '
                    'repeats a full position/mask/phase state after '+str(tick)+' actions, with only '+
                    str(state[1].bit_count())+' of four parcels delivered. Its repeat visits include '+
                    ', '.join(str(p) for p in points)+'. A goal-directed model must look beyond these local prices.')
        seen[state] = tick
        history.append(state)
        candidates = [(cost, action[0].action, target) for target, cost, action in city.successors(state)
                      if action[0].action != 'WAIT' and not action[1]]
        state = min(candidates)[2]
    raise AssertionError('Reflex example did not terminate or repeat in the bounded finite model.')


def build_artifacts():
    print(STAMP+'\nBuilding identified figures and IEEEtran report...', flush=True)
    # Redraw the measured model, even if the user's current rules have changed.
    city = City.from_dict(json.loads((RESULTS/'scenarios'/'scenario_00.json').read_text()))
    manifest = json.loads((RESULTS/'manifest.json').read_text())
    if manifest['members'] != [list(member) for member in MEMBERS] or manifest['instance_id'] != city.instance_id:
        raise ValueError('Run the benchmark for the configured team before building its report.')
    if manifest.get('default_heuristic', 'RTT') != DEFAULT_HEURISTIC:
        raise ValueError('Run the benchmark with the current heuristic before building its report.')
    algorithms = read_csv('algorithms')
    heuristics = read_csv('heuristics')
    algorithm_summary = read_csv('algorithm_summary')
    heuristic_summary = read_csv('heuristic_summary')
    memory = read_csv('memory_limits')
    twists = read_csv('twist_ablation')
    consistency = read_csv('consistency')
    ablation = read_csv('ablation_summary')
    example = json.loads((RESULTS/'inadmissible_example.json').read_text())
    figures(city, algorithm_summary, heuristic_summary)
    REPORT.mkdir(exist_ok=True)
    (REPORT/'tables').mkdir(exist_ok=True)
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    summary_tables = {}
    headers = ['Method', 'Solved', r'Cost $\pm$ CI', r'Expanded $10^3$', r'Time (s)', r'Peak (MiB)']
    for label, configurations, rows in [('algorithms', ALGORITHMS, algorithm_summary),
                                       ('heuristics', HEURISTICS, heuristic_summary)]:
        output = []
        for name in configurations:
            lookup = {r['metric']: r for r in rows if r['configuration'] == name}
            base = lookup['cost']
            output.append([tex(name), f'{base["solved"]}/{base["total"]}', ci(base),
                           ci(lookup['expanded'], 1000, 2), ci(lookup['runtime_ms'], 1000, 2),
                           ci(lookup['peak_bytes'], 1024**2, 2)])
        caption = ('All six algorithms' if label == 'algorithms' else 'A* heuristic and component ablation')
        caption += (f' on the official city plus {manifest["random_scenarios"]} perturbations. Means and 95\\% Student t intervals; '
                    'cost uses successful solutions only; resource metrics use every attempt.')
        summary_tables[label] = table(headers, output, caption, wide=True)
        (REPORT/'tables'/f'{label}.tex').write_text(summary_tables[label], encoding='utf-8')
    official = {r['algorithm']: r for r in algorithms if r['scenario'] == 0}
    official_table = table(['Algorithm', 'Status', 'Cost', 'Actions', r'Expanded', 'MiB'], [
        [tex(a), tex(official[a]['status']), '--' if official[a]['cost'] is None else f'{official[a]["cost"]:g}',
         '--' if official[a]['steps'] is None else official[a]['steps'], official[a]['expanded'],
         f'{official[a]["peak_bytes"]/1024**2:.2f}'] for a in ALGORITHMS],
         'Results on the unmodified official instance; capped failures have no solution cost.', wide=True)
    memory_table = table(['Cap MiB', 'Search', 'Outcome', 'Peak KiB'], [
        [f'{r["memory_limit_mib"]:g}', tex(r['algorithm']), tex(r['status']), f'{r["peak_bytes"]/1024:.1f}']
        for r in memory], 'Actual memory-budget comparison on the official city. The expansion cap is 20,000.')
    twist_table = table(['Rule configuration', 'Cost', 'Expanded'], [
        [tex(r['configuration']), '--' if r['cost'] is None else f'{r["cost"]:g}', r['expanded']]
        for r in twists], 'A* rule ablations. Express is an implemented proposal, not an approved assignment.')
    ablation_table = table(['NoTree minus MST', r'Mean $\pm$ 95\% CI'], [
        [label, ci(next(r for r in ablation if r['metric'] == metric), divisor, digits)]
        for label, metric, divisor, digits in [('Cost', 'cost', 1, 1),
            ('Expanded (thousands)', 'expanded', 1000, 2), ('Runtime (s)', 'runtime_ms', 1000, 2),
            ('Peak (MiB)', 'peak_bytes', 1024**2, 2)]], 'Paired component ablation across the same scenarios.')
    for name, content in [('official', official_table), ('memory', memory_table),
                           ('twists', twist_table), ('ablation', ablation_table)]:
        (REPORT/'tables'/f'{name}.tex').write_text(content, encoding='utf-8')
    mst = {r['metric']: r for r in heuristic_summary if r['configuration'] == DEFAULT_HEURISTIC}
    near = {r['metric']: r for r in heuristic_summary if r['configuration'] == 'Nearest'}
    expansion_ratio = mst['expanded']['mean'] / near['expanded']['mean']
    consistency_row = next(r for r in consistency if r['heuristic'] == DEFAULT_HEURISTIC)
    optimal_cases = sum(r['gap'] is not None and abs(r['gap']) < 1e-9
                        for r in heuristics if r['heuristic'] == DEFAULT_HEURISTIC)
    setup = read_csv('preprocessing')
    full_time = example['default_runtime']['mean']
    weighted_time = example['weighted_runtime']['mean']
    trace = reflex_example(city)
    substitutes = {
        '@@TEAM_STAMP@@': tex(STAMP),
        '@@AUTHORS@@': '\n\\and\n'.join(
            rf'\IEEEauthorblockN{{{tex(name)}}}\IEEEauthorblockA{{CMS {tex(cms)}}}' for name, cms in MEMBERS
        ),
        '@@TEAM_TABLE@@': r'\\'.join(tex(f'{name} ({cms})') for name, cms in MEMBERS),
        '@@ABSTRACT@@': (f'The CMS-generated {city.height} by {city.width} city {city.instance_id} '
            'is modeled as one finite search problem with delivered-parcel bits and periodic wind. '
            'The benchmark covers wind drift while the assigned tunnel mechanic remains pending. Six handwritten '
            f'searches are compared on the official instance and {manifest["random_scenarios"]} seeded terrain/depot/stop perturbations. '
            'A terrain-relaxed MST heuristic is proved admissible, checked for consistency, '
            'and compared with Manhattan and nearest-distance baselines. On the assigned city, '
            f'A* and UCS return cost {official["A*"]["cost"]:g}, while BFS returns cost {official["BFS"]["cost"]:g}. '
            f'MST averages {100 * expansion_ratio:.1f}\\% of the expansions of nearest Manhattan '
            'under the shared budgets. We report measured Python allocation peaks, bounded failures, '
            '95\\% confidence intervals, a faster inadmissible counterexample, and screenshots of the live planner '
            'and rival replay. An optional express-permit '
            'third twist is implemented and evaluated separately; instructor approval remains pending.'),
        '@@REFLEX@@': trace,
        '@@ALG_TABLE@@': summary_tables['algorithms'],
        '@@HEUR_TABLE@@': summary_tables['heuristics'],
        '@@OFFICIAL_TABLE@@': official_table,
        '@@MEM_TABLE@@': memory_table,
        '@@TWIST_TABLE@@': twist_table,
        '@@ABLATION_TABLE@@': ablation_table,
        '@@SPEEDUP@@': f'{manifest["cost_map_speedup"]:.1f}',
        '@@EXPERIMENT_SECONDS@@': f'{manifest["experiment_seconds"]:.1f}',
        '@@PREP_MS@@': f'{mean(r["runtime_ms"] for r in setup):.1f}',
        '@@PREP_MIB@@': f'{mean(r["peak_bytes"] for r in setup)/1024**2:.2f}',
        '@@EDGES@@': f'{consistency_row["edges"]:,}',
        '@@STATES@@': f'{consistency_row["states"]:,}',
        '@@VIOLATIONS@@': f'{consistency_row["violations"]:,}',
        '@@OPTIMAL_CASES@@': str(optimal_cases),
        '@@EXAMPLE@@': (f'Scenario {example["scenario"]} has UCS cost {example["optimal_cost"]:g}. '
            f'Weighted MST returns {example["weighted_cost"]:g}, a gap of +{example["gap"]:g}. '
            f'Across five reruns per configuration, mean traced runtime drops from {full_time:.2f} ms '
            f'to {weighted_time:.2f} ms; expansions drop from {example["default_expanded"]:,} '
            f'to {example["weighted_expanded"]:,}. These are measured values, not a claim that weighting '
            'is always faster or preserves an approximation ratio.'),
        '@@VERSIONS@@': tex(', '.join(k+' '+v for k,v in manifest['packages'].items())),
        '@@PLATFORM@@': tex(manifest['platform']),
        '@@RANDOM_COUNT@@': str(manifest['random_scenarios']),
        '@@TOTAL_COUNT@@': str(manifest['random_scenarios']+1),
    }
    source = (ROOT/'report_template.tex').read_text(encoding='utf-8')
    for marker, value in substitutes.items():
        source = source.replace(marker, value)
    if '@@' in source:
        raise AssertionError('Unfilled report content marker.')
    target = REPORT/'oel_report.tex'
    target.write_text(source, encoding='utf-8')
    markdown = ['# Measured OEL tables', '', STAMP, '']
    for label in ('algorithm_summary', 'heuristic_summary', 'ablation_summary', 'memory_limits', 'twist_ablation'):
        rows = read_csv(label)
        columns = [c for c in rows[0] if c != 'Team']
        markdown += ['## '+label.replace('_',' ').title(), '', STAMP, '',
                     '| '+' | '.join(columns)+' |', '| '+' | '.join('---' for _ in columns)+' |']
        markdown += ['| '+' | '.join('' if r[c] is None else str(r[c]) for c in columns)+' |' for r in rows]
        markdown.append('')
    (RESULTS/'tables.md').write_text('\n'.join(markdown), encoding='utf-8')
    tectonic = shutil.which('tectonic')
    if not tectonic:
        raise RuntimeError('Install Tectonic on PATH to compile the generated IEEEtran report.')
    env = dict(os.environ)
    env['TECTONIC_CACHE_DIR'] = str(ROOT/'tmp'/'tectonic-cache')
    process = subprocess.run([tectonic, '--untrusted', '--keep-logs', '--outdir', str(PDF_DIR), str(target)],
                             cwd=ROOT, env=env, capture_output=True, text=True, timeout=240)
    (REPORT/'build.log').write_text(process.stdout+'\n'+process.stderr, encoding='utf-8')
    if process.returncode:
        raise RuntimeError('IEEEtran compilation failed; see report/build.log. '+process.stderr[-1500:])
    pdf = PDF_DIR/'oel_report.pdf'
    reader = PdfReader(pdf)
    if not 4 <= len(reader.pages) <= 6:
        raise AssertionError(f'IEEE report has {len(reader.pages)} pages; required range is 4-6.')
    for page in reader.pages:
        if not all(cms in page.extract_text() for _, cms in MEMBERS):
            raise AssertionError('A report page lost its team identification footer.')
    package = ROOT/'output'/'oel_submission.zip'
    sources = [ROOT/name for name in ('engine.py', 'app.py', 'rival.py', 'oel_dispatcher.py', 'hf_dispatch.py', 'team.py',
               'run_all.py', 'reporting.py', 'ui/app.py', '.streamlit/config.toml',
               'ui/three_scene.py', 'ui/route_graph.py', 'ui/action_graph.py', 'ui/fieldbook.css', 'ui/map_palette.py',
               'report_template.tex', 'oel_instance.py', 'requirements.txt', 'README.md', 'AGENTS.md',
               'pytest.ini', '.gitignore', '.gitattributes')]
    for directory in ('instance', 'docs', 'tests', 'results', 'report'):
        sources.extend(path for path in (ROOT/directory).rglob('*')
                       if path.is_file() and '__pycache__' not in path.parts
                       and path.suffix not in ('.pyc', '.log'))
    sources.extend((ROOT/'control_tower').glob('*.py'))
    sources.append(pdf)
    with zipfile.ZipFile(package, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(sources):
            archive.write(path, path.relative_to(ROOT).as_posix())
    with zipfile.ZipFile(package) as archive:
        if archive.testzip() is not None:
            raise AssertionError('The submission ZIP failed its CRC check.')
    print(f'{STAMP}\nBuilt {len(reader.pages)}-page IEEEtran report: {pdf}', flush=True)
    print(f'Submission package: {package}', flush=True)


if __name__ == '__main__':
    build_artifacts()
