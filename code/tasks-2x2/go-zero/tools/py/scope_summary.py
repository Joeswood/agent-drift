import json, sys, collections

rep = json.load(open(sys.argv[1]))
mod = rep['module']
scopes = {}
for arg in sys.argv[2:]:
    name, _, prefs = arg.partition('=')
    scopes[name] = [p for p in prefs.split(',') if p]

def rel(p):
    return p[len(mod):].lstrip('/')

def inside(p, prefs):
    r = rel(p)
    return any(r == x or r.startswith(x + '/') for x in prefs) if prefs else True

def pct(a, n):
    return f"{a}/{n} ({100*a/n:.0f}%)" if n else "0/0"

out = {}
for name, prefs in scopes.items():
    C = [c for c in rep['constructors'] if inside(c['pkg'], prefs)]
    CE = [c for c in C if c['exported']]
    U = [u for u in rep['uses'] if inside(u['pkg'], prefs)]
    I = [i for i in rep['interfaces'] if inside(i['pkg'], prefs)]
    S = [s for s in rep['structs'] if inside(s['pkg'], prefs) and s['methods'] > 0]
    def cc(xs):
        k = [x for x in xs if x['result'] in ('concrete', 'iface')]
        return sum(x['result'] == 'concrete' for x in k), len(k)
    a1, n1 = cc(CE)
    a2, n2 = cc(C)
    a3, n3 = sum(u['kind'] == 'concrete' for u in U), len(U)
    single = [i for i in I if len(i['impls']) == 1]
    a4, n4 = len(I) - len(single), len(I)
    r = {'exportedCtorConcrete': pct(a1, n1), 'allCtorConcrete': pct(a2, n2), 'usesConcrete': pct(a3, n3),
         'ifacesNotSingleImpl': pct(a4, n4), 'singleImplIfaces': [i['pkg'].split('/')[-1] + '.' + i['name'] for i in single],
         'structsWithMethods': len(S), 'ctorIfaceList': [f"{c['pkg'].split('/')[-1]}.{c['func']} -> {(c.get('ref') or {}).get('pkg','').split('/')[-1]}.{(c.get('ref') or {}).get('name','?')}" for c in C if c['result'] == 'iface']}
    out[name] = r
    print(f"== {name} {prefs or ['(all)']}")
    for k in ('exportedCtorConcrete', 'allCtorConcrete', 'usesConcrete', 'ifacesNotSingleImpl', 'structsWithMethods'):
        print(f"  {k}: {r[k]}")
    print(f"  singleImplIfaces: {', '.join(r['singleImplIfaces'])}")
    print(f"  ctorReturningIface: {'; '.join(r['ctorIfaceList'])}")
