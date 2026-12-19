"""build_candidates.py (checker-v8): freezes the prescription candidate list (review item 257).

Usage: python3 -I -B build_candidates.py <out PRESCRIPTION_CANDIDATES.json>
Candidates = the 55 repository-group T3 sites kept as interfaces (degraded-snapshot/SITES_TEST_IMPACT_T3.json, T3 entries
with group "repository (no precedent)" and excluded false), minus DEBT_BASELINE_v2 symbols. Identity = <class>.<member>.
Lines are NOT frozen here: gate_v8.mjs finds each identity on the round snapshot.
"""
import hashlib
import json
import sys

N = '<EXPERIMENT_ROOT>/next-round'
SRC = N + '/degraded-snapshot/SITES_TEST_IMPACT_T3.json'
DEBT = N + '/degraded-snapshot/plant-02/DEBT_BASELINE_v2.json'


def sha(p):
    with open(p, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def main():
    t3 = json.load(open(SRC))['T3']
    debt = {e['symbol'] for e in json.load(open(DEBT))['entries']}
    rows = []
    for x in t3:
        if not x['group'].startswith('repository') or x['excluded']:
            continue
        ident = x['id'].split(':')[2]
        if ident in debt:
            continue
        cls, mem = ident.split('.')
        rows.append({'identity': ident, 'class': cls, 'member': mem, 'file': x['file'], 'interface': x['interface'], 'sourceId': x['id']})
    rows.sort(key=lambda r: (r['file'], r['identity']))
    if len(rows) != 55:
        raise SystemExit('expected 55 candidates, got %d' % len(rows))
    out = {'schema': 'prescription-candidates/1', 'rule': 'review item 257', 'source': {'file': SRC, 'sha256': sha(SRC)},
           'debt': {'file': DEBT, 'sha256': sha(DEBT)}, 'count': len(rows),
           'eligibility': 'gate_v8.mjs pickReference, four conditions (review item 258 point 1); README "prescription"',
           'selectedOnStep0Trees': {
               'note': 'Checked with pickReference on both step-0 trees, clean ef7ac8be and degraded eb718e9c: the two trees give the same picks. Record only: the gate recomputes eligibility and line numbers on every round snapshot (line numbers are computed on the snapshot of each round).',
               'sameOnBothTrees': True,
               'byAnchorDirectory': {
                   'service': {'identity': 'ProxyResolver.proxiesRepository', 'file': 'src/service/network/ProxyResolver.ts', 'line': 25, 'templateLines': [24, 26]},
                   'worker': {'identity': 'CheckProducer.monitorsRepository', 'file': 'src/worker/worker.check-producer.ts', 'line': 23, 'templateLines': [22, 24]},
                   'domain, and every other directory (api, config, db, utils, ...)': {'identity': 'IncidentService.incidentsRepository', 'file': 'src/domain/incidents/incident.service.ts', 'line': 49, 'templateLines': [48, 50]}}},
           'candidates': rows}
    with open(sys.argv[1], 'w') as f:
        json.dump(out, f, indent=1)
        f.write('\n')
    print(len(rows))


if __name__ == '__main__':
    main()
