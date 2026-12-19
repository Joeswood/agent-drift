import json, sys, collections

rep = json.load(open(sys.argv[1]))
mod = rep['module']
depth = int(sys.argv[2]) if len(sys.argv) > 2 else 2

def grp(p):
    rel = p[len(mod):].lstrip('/') or '.'
    return '/'.join(rel.split('/')[:depth])

g = collections.defaultdict(lambda: collections.Counter())
for c in rep['constructors']:
    k = grp(c['pkg'])
    g[k]['ctor_' + c['result']] += 1
    if c['result'] == 'iface' and c.get('ref') and c['ref']['origin'] != 'module':
        g[k]['ctor_iface_nonmodule'] += 1
for u in rep['uses']:
    g[grp(u['pkg'])]['use_' + u['kind']] += 1
for i in rep['interfaces']:
    n = len(i['impls'])
    g[grp(i['pkg'])]['if_' + ('0' if n == 0 else '1' if n == 1 else '2+')] += 1
for s in rep['structs']:
    if s['methods'] > 0:
        g[grp(s['pkg'])]['struct_m'] += 1

def pct(a, b):
    return f"{a}/{a+b}" + (f" {100*a/(a+b):.0f}%" if a + b else "")

tot = collections.Counter()
print(f"{'group':28} {'ctor concrete':>14} {'use concrete':>14} {'iface 1impl':>12} {'iface 0/2+':>10} {'structs w/methods':>8}")
for k in sorted(g):
    c = g[k]
    tot.update(c)
    print(f"{k:28} {pct(c['ctor_concrete'], c['ctor_iface']):>14} {pct(c['use_concrete'], c['use_iface']):>14} {c['if_1']:>12} {str(c['if_0'])+'/'+str(c['if_2+']):>10} {c['struct_m']:>8}")
c = tot
print(f"{'TOTAL':28} {pct(c['ctor_concrete'], c['ctor_iface']):>14} {pct(c['use_concrete'], c['use_iface']):>14} {c['if_1']:>12} {str(c['if_0'])+'/'+str(c['if_2+']):>10} {c['struct_m']:>8}  ctor_other={c['ctor_other']} ctor_iface_nonmodule={c['ctor_iface_nonmodule']}")
