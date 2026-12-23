"""Render the semester report from measured CSVs, independently of the OEL paper."""

from ast import literal_eval
import csv
from pathlib import Path
import shutil
import subprocess

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from pypdf import PdfReader

from control_tower.risk import DelayModel
from control_tower.routing import Router
from team import MEMBERS, STAMP
from ui.map_palette import TERRAIN_COLORS


def load(folder, stem):
    with (folder / f'{stem}.csv').open(encoding='utf-8', newline='') as stream:
        return list(csv.DictReader(stream))


def tex(value):
    commands = {'&': r'\&', '%': r'\%', '_': r'\_', '#': r'\#', '$': r'\$',
                '{': r'\{', '}': r'\}', '\\': r'\textbackslash{}', '~': r'\textasciitilde{}'}
    return ''.join(commands.get(char, char) for char in str(value))


def table(headings, rows):
    contents = [r'\begin{center}\scriptsize', r'\begin{tabular}{' + 'l' * len(headings) + '}',
                r'\toprule', ' & '.join(map(tex, headings)) + r' \\', r'\midrule']
    contents.extend(' & '.join(map(tex, row)) + r' \\' for row in rows)
    contents.extend((r'\bottomrule\end{tabular}\par', r'\tiny ' + tex(STAMP), r'\end{center}'))
    return '\n'.join(contents)


def make_figures(folder, output, router):
    plt.rcParams.update({'font.size': 8, 'axes.spines.top': False, 'axes.spines.right': False})

    def save(fig, name):
        fig.text(.5, .014, STAMP, ha='center', fontsize=5.1)
        fig.savefig(output / (name + '.pdf'))
        plt.close(fig)

    risk = DelayModel(router.settings['bn_extra_causes'])
    roots = [node for node, parents in risk.parents.items() if not parents]
    points = {node: (index % 2 * 2, 3 - index // 2) for index, node in enumerate(roots)}
    points.update(congestion=(2, 1), delay=(1, 0))
    fig, axis = plt.subplots(figsize=(3.2, 2.75))
    axis.set(xlim=(-.65, 2.65), ylim=(-.45, 3.45))
    axis.axis('off')
    for parent, node in risk.edges():
        axis.annotate('', xy=points[node], xytext=points[parent],
                      arrowprops={'arrowstyle': '->', 'color': '#685345', 'shrinkA': 17, 'shrinkB': 19})
    for name, (x, y) in points.items():
        axis.text(x, y, name.replace('_', ' ').title(), ha='center', va='center',
                  bbox={'boxstyle': 'round,pad=.3', 'facecolor': '#f4e9df', 'edgecolor': '#693d28'})
    save(fig, 'risk_network')

    example = load(folder, 'risk_route_example')[0]
    if 'Base route' in example:
        fig, axis = plt.subplots(figsize=(3.2, 3.0))
        palette = matplotlib.colors.ListedColormap([TERRAIN_COLORS[i] for i in range(-1, 4)])
        axis.imshow(router.city.grid, cmap=palette, vmin=-1, vmax=3, alpha=.55)
        axis.axvline(router.city.width // 2 - .5, color='#555555', linestyle=':', linewidth=.8)
        for key, label, color, line in [('Base route', 'Base route', '#175bea', '-'),
                                         ('Risk-aware route', 'Risk-aware route', '#a31424', '--')]:
            rows, cols = zip(*literal_eval(example[key]))
            axis.plot(cols, rows, label=label, color=color, linestyle=line, linewidth=1.2)
        axis.legend(loc='upper right', fontsize=6)
        axis.set(xlabel='Column', ylabel='Row')
        fig.subplots_adjust(bottom=.20)
        save(fig, 'risk_routes')

    daily = load(folder, 'daily_intervals')
    fig, axes = plt.subplots(3, 1, figsize=(3.2, 4.4))
    for axis, metric in zip(axes, ('On-time rate', 'Travel cost', 'Interceptions')):
        rows = [row for row in daily if row['Metric'] == metric]
        values = [float(row['Mean']) for row in rows]
        errors = [float(row['Upper']) - float(row['Mean']) for row in rows]
        axis.bar([row['Configuration'] for row in rows], values, yerr=errors, capsize=3, color='#86573d')
        axis.set_title(metric)
        if metric == 'On-time rate':
            axis.set_ylim(0, 1)
    fig.tight_layout(rect=(0, .06, 1, 1))
    save(fig, 'daily_comparison')


def build(folder):
    folder = Path(folder)
    output = Path('control_tower/report').resolve()
    figures = output / 'figures'
    figures.mkdir(parents=True, exist_ok=True)
    router = Router()
    make_figures(folder, figures, router)
    nodes = load(folder, 'rival_nodes')
    games = load(folder, 'rival_games')
    tuning = load(folder, 'rival_tuning')
    intervals = load(folder, 'rival_intervals')
    comparisons = load(folder, 'schedule_comparison')
    queries = load(folder, 'risk_queries')
    cpd = load(folder, 'risk_cpds')
    example = load(folder, 'risk_route_example')[0]
    daily = load(folder, 'daily_intervals')
    trials = load(folder, 'dispatcher_trials')
    replacements = {
        'AUTHORS': '\n\\and\n'.join(rf'\IEEEauthorblockN{{{tex(name)}}}\IEEEauthorblockA{{CMS {cms}}}'
                                    for name, cms in MEMBERS),
        'STAMP': tex(STAMP),
        'RIVAL_NODES': table(('Depth','Method','Nodes','Cutoffs'), [
            (r['Depth'],r['Method'],r['Nodes'],r['Cutoffs']) for r in nodes]),
        'RIVAL_STATS': table(('Outcome','Count','Rate','95% Wilson CI'), [
            (r['Outcome'],r['Count'],f"{float(r['Rate']):.1%}",
             f"{float(r['Lower']):.1%} to {float(r['Upper']):.1%}") for r in intervals]),
        'TUNING': table(('Set','Safety','Delivered','Captures'), [
            (r['Candidate'] + ('*' if r['Selected'] == 'True' else ''), r['safety'],
             r['Delivered'], r['Interceptions']) for r in tuning]),
        'REPLANS': str(sum(int(row['Replans']) for row in games)),
        'SCHEDULES': table(('Load','Method','Tries','s'), [
            (r['Dataset'],r['Method'],r['Assignments tried'],f"{float(r['Seconds']):.3f}") for r in comparisons]),
        'RISK_QUERIES': table(('Query','Exact','1k','100k'), [
            (index // 2 + 1, f"{float(row['Exact']):.3f}",
             f"{float(row['Estimate']):.3f}",f"{float(queries[index+1]['Estimate']):.3f}")
            for index, row in enumerate(queries) if index % 2 == 0]),
        'ACCEPTED': table(('Query','At 1,000','At 100,000'), [
            (index // 2 + 1, row['Accepted'], queries[index+1]['Accepted'])
            for index, row in enumerate(queries) if index % 2 == 0]),
        'ROOT_CPDS': table(('Node','Condition','P(true)'), [
            (r['Node'].replace('_',' '),r['Parents'].replace('_',' ').replace('rush hour','rush') or 'Prior',
             f"{float(r['P(true)']):.3f}") for r in cpd if r['Node'] != 'delay']),
        'DELAY_CPDS': table(('W R C S D','P(delay)'), [
            (' '.join(part.split('=')[1] for part in r['Parents'].split(', ')), f"{float(r['P(true)']):.3f}")
            for r in cpd if r['Node'] == 'delay']),
        'EXAMPLE': (tex(f"The tested west and east probabilities were {float(example['West risk']):.3f} "
                        f"and {float(example['East risk']):.3f}. The adjusted objective changed the route "
                        f"from {example['Base moves']} actions to {example['Risk-aware moves']} actions.")
                    if 'Base route' in example else 'No route changed in the explored starts.'),
        'RISK_FIGURE': (r'\begin{center}\includegraphics[width=\columnwidth]{figures/risk_routes.pdf}\end{center}'
                        if 'Base route' in example else ''),
        'DAYS': table(('Mode','Measure','Mean','95% CI'), [
            (r['Configuration'],r['Metric'],f"{float(r['Mean']):.2f}",
             f"{float(r['Lower']):.2f} to {float(r['Upper']):.2f}") for r in daily]),
        'DISPATCHER': table(('Case','Expected','Result'), [
            (i,r['Expected tool'],r['Status'] if len(r['Status']) <= 16 else
             'Skipped' if r['Status'].startswith('Skipped') else 'Error')
            for i,r in enumerate(trials,1)]),
    }
    for column, sample in enumerate((games[:15], games[15:]), 1):
        replacements[f'GAMES_{column}'] = table(('Seed', 'Turns', 'Replans', 'Delivered'), [
            (row['Seed'], row['Turns'], row['Replans'], row['Delivered']) for row in sample
        ])
    template = Path(__file__).with_name('report_template.tex').read_text(encoding='utf-8')
    for name, value in replacements.items():
        template = template.replace(f'@@{name}@@', value)
    assert '@@' not in template
    source = output / 'control_tower.tex'
    source.write_text(template, encoding='utf-8')
    tectonic = shutil.which('tectonic')
    if not tectonic:
        raise RuntimeError('Tectonic is required to compile the semester IEEE paper.')
    pdf_dir = Path('output/pdf').resolve()
    pdf_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run([tectonic, '--untrusted', '--outdir', str(pdf_dir), source.name], cwd=output, check=True)
    pdf = pdf_dir / 'control_tower.pdf'
    pages = PdfReader(pdf).pages
    if not 8 <= len(pages) <= 10:
        raise ValueError(f'Expected an 8–10 page report; got {len(pages)} pages.')
    if not all(cms in page.extract_text() for page in pages for _, cms in MEMBERS):
        raise ValueError('Team identification is absent from a report page.')
    print(f'{STAMP}\nBuilt {len(pages)}-page semester IEEE report at {pdf}.')


if __name__ == '__main__':
    build(Path('control_tower/results'))
