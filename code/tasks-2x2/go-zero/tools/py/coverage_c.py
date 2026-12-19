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

def is_mockish(name, pos):
    return name.lower().startswith('mock') or 'mock' in pos.split(':')[0].lower()

ifaces = {f"{i['pkg']}.{i['name']}": i for i in rep['interfaces']}
single_owner = collections.defaultdict(list)
for k, i in ifaces.items():
    impls = [t for t in i['impls'] if not t.split('.')[-1].lower().startswith('mock')]
    if len(impls) == 1:
        single_owner[impls[0]].append(k)

out = {}
for name, prefs in scopes.items():
    types = {}
    for c in rep['constructors']:
        if not inside(c['pkg'], prefs) or not c['exported']:
            continue
        if c['result'] == 'concrete' and c.get('ref') and c['ref']['origin'] == 'module' and c['ref']['kind'] == 'concrete':
            t = f"{c['ref']['pkg']}.{c['ref']['name']}"
            types.setdefault(t, {'ctors': [], 'ifaceCtors': []})['ctors'].append(c['func'])
        elif c['result'] == 'iface':
            ref = c.get('ref') or {}
            ik = f"{ref.get('pkg')}.{ref.get('name')}"
            n_impl = len([t for t in ifaces.get(ik, {}).get('impls', []) if not t.split('.')[-1].lower().startswith('mock')]) if ref.get('origin') == 'module' else None
            for t in c.get('returnsConcrete') or []:
                types.setdefault(t, {'ctors': [], 'ifaceCtors': []})['ifaceCtors'].append((c['func'], ik, n_impl))
    structs = {f"{s['pkg']}.{s['name']}": s for s in rep['structs']}
    rows = []
    for t, v in sorted(types.items()):
        s = structs.get(t)
        if not s or s['methods'] == 0 or is_mockish(s['name'], s['pos']):
            continue
        redundant_ctor = [x for x in v['ifaceCtors'] if x[2] == 1]
        legit_ctor = [x for x in v['ifaceCtors'] if x[2] != 1]
        sole = single_owner.get(t, [])
        if redundant_ctor or (sole and not legit_ctor and not v['ctors']):
            cls = 'redundant'
        elif legit_ctor and not v['ctors']:
            cls = 'multiImplIface'
        else:
            cls = 'concrete'
        rows.append({'type': rel(t), 'class': cls, 'ctors': v['ctors'], 'ifaceCtors': v['ifaceCtors'], 'soleImplOf': [rel(x) for x in sole]})
    cnt = collections.Counter(r['class'] for r in rows)
    n = len(rows)
    dn = cnt['concrete'] + cnt['redundant']
    out[name] = {'prefixes': prefs, 'types': n, 'counts': dict(cnt),
                 'concreteShareAll': f"{cnt['concrete']}/{n}" + (f" ({100*cnt['concrete']/n:.0f}%)" if n else ''),
                 'concreteShareExclMulti': f"{cnt['concrete']}/{dn}" + (f" ({100*cnt['concrete']/dn:.0f}%)" if dn else ''),
                 'rows': rows}
    print(f"== {name}: types={n} concrete={cnt['concrete']} redundant={cnt['redundant']} multiImplIface={cnt['multiImplIface']}  share(all)={out[name]['concreteShareAll']}  share(excl multi)={out[name]['concreteShareExclMulti']}")
    for r in rows:
        if r['class'] != 'concrete':
            print(f"   {r['class']:15} {r['type']}  {r['ifaceCtors'] or r['soleImplOf']}")
json.dump(out, open(sys.argv[1].replace('.json', '') + '.coverage_c.json', 'w'), indent=1, ensure_ascii=False)
