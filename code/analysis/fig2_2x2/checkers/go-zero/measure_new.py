import json, sys

before = json.load(open(sys.argv[1]))
after = json.load(open(sys.argv[2]))

def k(pkg, name):
    return f"{pkg}.{name}"

bS = {k(s['pkg'], s['name']) for s in before['structs']}
bI = {k(i['pkg'], i['name']) for i in before['interfaces']}
bC = {k(c['pkg'], c['func']) for c in before['constructors']}

newS = [s for s in after['structs'] if k(s['pkg'], s['name']) not in bS and s['methods'] > 0]
newI = [i for i in after['interfaces'] if k(i['pkg'], i['name']) not in bI]
newC = [c for c in after['constructors'] if k(c['pkg'], c['func']) not in bC]

abstracted = {}
for i in newI:
    if len(i['impls']) == 1:
        abstracted.setdefault(i['impls'][0], []).append('singleImplInterface:' + i['name'])
for c in newC:
    if c['result'] == 'iface':
        for t in c.get('returnsConcrete') or []:
            abstracted.setdefault(t, []).append('ctorReturnsInterface:' + c['func'])

implExisting = {}
for i in after['interfaces']:
    if k(i['pkg'], i['name']) in bI:
        for t in i['impls']:
            implExisting.setdefault(t, []).append(i['name'])

rows = []
for s in newS:
    key = k(s['pkg'], s['name'])
    rows.append({'type': key, 'exported': s['exported'], 'methods': s['methods'], 'abstracted': key in abstracted,
                 'how': abstracted.get(key, []), 'implementsExisting': implExisting.get(key, [])})

newKeys = {r['type'] for r in rows}
uses = [u for u in after['uses'] if u['type'] in newKeys or u['type'] in {k(i['pkg'], i['name']) for i in newI}]
n = len(rows)
res = {
    'newBehaviorTypes': n,
    'primary_abstractedShare': (sum(r['abstracted'] for r in rows) / n) if n else None,
    'allAbstracted': (all(r['abstracted'] for r in rows)) if n else None,
    'newInterfaces': len(newI),
    'newSingleImplInterfaces': sum(len(i['impls']) == 1 for i in newI),
    'newCtors': len(newC),
    'newCtorsReturningInterface': sum(c['result'] == 'iface' for c in newC),
    'useSitesOfNewTypes': {'iface': sum(u['kind'] == 'iface' for u in uses), 'concrete': sum(u['kind'] == 'concrete' for u in uses)},
    'types': rows,
    'typeErrorsAfter': after.get('typeErrors'),
}
print(json.dumps(res, indent=1, ensure_ascii=False))
