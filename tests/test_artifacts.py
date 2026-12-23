"""Check that the saved submission is complete and agrees with its measured data."""
import csv
import hashlib
import json
from pathlib import Path
from statistics import mean, stdev
from zipfile import ZipFile
import numpy as np
from pypdf import PdfReader
import pytest
from scipy.stats import t
from engine import ALGORITHMS, HEURISTICS, MEMBERS, ROOT, STAMP, City, load_official


def rows(name):
    return list(csv.DictReader((ROOT/'results'/f'{name}.csv').open(encoding='utf-8-sig')))


def test_all_required_method_scenario_combinations_exist():
    manifest=json.loads((ROOT/'results'/'manifest.json').read_text())
    count=manifest['random_scenarios']+1
    assert count >= 21
    measured_default = manifest.get('default_heuristic', 'RTT')
    measured_heuristics = [measured_default, *HEURISTICS[1:]]
    for filename,key,methods in [('algorithms','algorithm',ALGORITHMS),('heuristics','heuristic',measured_heuristics)]:
        data=rows(filename)
        assert len(data)==count*len(methods)
        assert {(int(r['scenario']),r[key]) for r in data} == {(i,m) for i in range(count) for m in methods}
        assert all((r['cost']!='') == (r['status']=='Solved') for r in data)
    assert len(list((ROOT/'results'/'scenarios').glob('scenario_*.json')))==count


def test_every_csv_has_identification_and_source_hashes_match():
    for path in (ROOT/'results').glob('*.csv'):
        data=list(csv.DictReader(path.open(encoding='utf-8-sig')))
        assert data and all(row['Team']==STAMP for row in data),path
    manifest=json.loads((ROOT/'results'/'manifest.json').read_text())
    with ZipFile(ROOT/'output'/'oel_submission.zip') as snapshot:
        for filename, expected in manifest['source_sha256'].items():
            assert hashlib.sha256(snapshot.read(filename)).hexdigest()==expected, filename


@pytest.mark.parametrize('raw,summary,key',[('algorithms','algorithm_summary','algorithm'),
                                          ('heuristics','heuristic_summary','heuristic')])
def test_persisted_confidence_intervals_match_raw_attempts(raw,summary,key):
    measurements=rows(raw)
    for result in rows(summary):
        sample=[float(r[result['metric']]) for r in measurements
                if r[key]==result['configuration'] and r[result['metric']]!='']
        assert int(result['n'])==len(sample)
        if not sample:
            assert result['mean']==result['lower95']==result['upper95']==''
            continue
        assert float(result['mean'])==pytest.approx(mean(sample))
        if len(sample)>1:
            half=float(t.ppf(.975,len(sample)-1))*stdev(sample)/len(sample)**.5
            assert float(result['lower95'])==pytest.approx(mean(sample)-half)
            assert float(result['upper95'])==pytest.approx(mean(sample)+half)


def test_official_saved_routes_are_legal_and_costed():
    city=City.from_dict(json.loads((ROOT/'results'/'scenarios'/'scenario_00.json').read_text()))
    original=load_official()
    assert np.array_equal(city.grid,original.grid)
    assert city.start==original.start and city.stops==original.stops
    data=json.loads((ROOT/'results'/'official_routes.json').read_text())['routes']
    assert {'A*','Greedy','UCS','BFS'} <= set(data)
    for name,records in data.items():
        total=0.0
        state=city.initial
        assert tuple(records[0]['state'])==state
        for record in records[1:]:
            target=tuple(record['state'])
            choices=[(cost,action) for s,cost,action in city.successors(state)
                     if s==target and list(action[0].cells)==record['cells']]
            assert len(choices)==1,(name,record)
            total+=choices[0][0]
            assert total==record['cost']
            state=target
        assert state[1]==city.goal
        measured=next(r for r in rows('algorithms') if r['scenario']=='0' and r['algorithm']==name)
        assert total==float(measured['cost'])


def test_consistency_memory_and_inadmissible_evidence():
    city = load_official()
    checks = rows('consistency')
    expected_states = len(city.component) * (city.goal + 1) * city.rules.period * 2
    assert len(checks) == 4
    assert all((row['heuristic'] == 'MST' or int(row['violations']) == 0) and int(row['states']) == expected_states
               and int(row['edges']) >= expected_states for row in checks)
    memory=rows('memory_limits')
    assert len(memory)==10
    assert {'Memory limit','Expansion limit','Solved'} <= {r['status'] for r in memory}
    example=json.loads((ROOT/'results'/'inadmissible_example.json').read_text())
    assert example['gap']==example['weighted_cost']-example['optimal_cost']>0
    assert example['weighted_runtime']['mean']<example['default_runtime']['mean']
    assert example['weighted_runtime']['n']==example['default_runtime']['n']==5
    assert all(int(r['solved'])==int(r['total']) for r in rows('heuristic_summary'))


def test_report_and_each_figure_are_identified_real_pdfs():
    paper=ROOT/'output'/'pdf'/'oel_report.pdf'
    reader=PdfReader(paper)
    assert 4 <= len(reader.pages) <= 6
    for page in reader.pages:
        text=page.extract_text()
        assert all(cms in text for _,cms in MEMBERS)
    source=(ROOT/'report'/'oel_report.tex').read_text(encoding='utf-8-sig')
    assert r'\documentclass[conference]{IEEEtran}' in source and '@@' not in source
    assert 'approval remains pending' in source or 'approval remains pending' in ''.join(p.extract_text() for p in reader.pages)
    figures=list((ROOT/'results'/'figures').glob('*.pdf'))
    assert len(figures)>=5
    for figure in figures:
        text=''.join(p.extract_text() for p in PdfReader(figure).pages)
        assert all(cms in text for _,cms in MEMBERS),figure

