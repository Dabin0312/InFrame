"""Audit released observations offline. Python 3.9+, no model, hardware or network."""
import csv
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent / 'study'


def read(file):
    if file.endswith('.csv'):
        with (ROOT / file).open(encoding='utf-8-sig', newline='') as f:
            return list(csv.DictReader(f))
    return json.loads((ROOT / file).read_text(encoding='utf8'))


def check():
    trials = read('trials.csv')
    strategies = read('strategies.json')
    cases = {t['case'] for t in trials}
    assert len(cases) == 18 and len(trials) == 72
    for case in cases:
        paired = [t for t in trials if t['case'] == case]
        assert {t['method'] for t in paired} == set(strategies)
        assert len({(t['first_frame'], t['reference']) for t in paired}) == 1
    for name, stats in strategies.items():
        rows = [t for t in trials if t['method'] == name]
        hits = sum(t['status'] == t['reference'] for t in rows)
        moves = sum(int(t['stations']) > 1 for t in rows)
        assert hits == stats['tp'] + stats['tn'] and moves == stats['move']
        print(name, hits, '/', len(rows), 'second stops', moves)
    gains = Counter()
    for name in ['clear', 'screen', 'cover']:
        hits = [sum(t['status'] == t['reference'] for t in trials
                    if t['visibility'] == name and t['method'] == m)
                for m in ['burst', 'conditional']]
        gains[name] = hits[1] - hits[0]
    assert gains == {'clear': 1, 'screen': 4, 'cover': 0}
    print('Additional readings', dict(gains))
    extra = read('additional-trials.csv')
    assert len(extra) == 18
    for m in ('single', 'fixed', 'conditional'):
        subset = [t for t in extra if t['method'] == m]
        assert len(subset) == 6 and sum(t['truth'] == t['decision'] for t in subset) == 1
    print('Separate layouts: 1/6 each')
    facility = read('facility-results.json')
    for group in ('old', 'a', 'b'):
        rows = [r for r in facility['rows'] if r['group'] == group]
        for model in ('qwen2','qwen3','ogr','head','before','final'):
            hits = sum(r[model] == r['truth'] for r in rows)
            assert hits == facility['groups'][group][model]['correct']
        print('Facility', group, hits, '/', len(rows))
    floors = read('patrol.json')
    queues = Counter()
    assert len(floors) == 2
    for f in floors:
        run = read('floor-%d-mission.json' % f['floor'])
        assert run['completed'] and f['returned']
        assert any(r['event']=='return_complete' for r in run['events'])
        matches = {r['asset'] for r in run['events'] if r['event']=='asset_check' and r['matched']==1}
        assert len(matches)==2 and matches == {v['asset'] for v in f['visits']}
        queues.update(v['queue'] for v in f['visits'])
    assert queues == {'outside':1, 'review':3}
    print('MuJoCo: 4 assets, 2 returns', dict(queues))


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Use Python without -O')
    check()
