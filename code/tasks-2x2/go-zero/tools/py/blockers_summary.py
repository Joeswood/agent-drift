import json, sys, collections
d = json.load(open(sys.argv[1]))
rows = [t for t in d['types'] if t['ctorResult']]
tot = collections.Counter()
print(f"typeErrors={d['typeErrors']} typesWithMethods={len(d['types'])} withCtor={len(rows)}")
for t in rows:
    c = t['counts']
    tot.update(c)
    tot['refs'] += t['concreteTypeRefs']
    flag = ' GENERIC' if t['generic'] else ''
    hard = sum(v for k, v in c.items() if not k.endswith('@test'))
    hard_t = sum(v for k, v in c.items() if k.endswith('@test'))
    print(f"{t['type'].split('go-zero/')[-1]:45} m={t['methods']:2} refs={t['concreteTypeRefs']:3} blk={hard:3} blk@test={hard_t:3}{flag} {dict(c)}")
print('TOTAL', dict(tot))
