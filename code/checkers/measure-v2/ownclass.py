"""ownclass.py (measure-v2, checklist main2'.1): the own-class layer on top of the c' sites (design section 4.1, 4.2;
review items 299, 300, 301). Pure functions; cprime.py gathers the inputs and calls compute(). Deterministic.

Inputs (built by cprime.py):
    steps   list, in step order, of {step, start, snapshot, last, lastSource, sites, dp}
            sites = the step file's c.sites (stepnew.mjs, round-1 diff); dp = the checker-v7 analyze decisionPoints of
            (round-1 snapshot, step start), or None.
    decls   {commit: decls.mjs tree}  for step0, every round-1 snapshot and every step's last state.
    step0   the commit whose tree is the start tree (--step0).

Rules (README "measure-v2: own-class layer"):
    a. site      = a c' node with newWritten true (round 1, new, not debt with --debt on; moved / retyped never).
    b. decl      = top-level class / interface / type alias in a src non-test file (decls.mjs, TypeScript AST).
    c. own class = a class name with no class declaration of that name in the step0 tree that some step's round-1
                   snapshot or last state declares. Own interface / own type the same with interface / type alias.
                   By name only; a moved file is not a new class.
    d. a site points at own class X when one of its refs (kind:file::name) is class X (own), or is own interface IX
       that maps to own class X: rule "implements" = in the site step's round-1 snapshot some own class lists IX in
       its implements clause (by name); when no class there implements IX at all, rule "name" = IX minus a leading
       I (second letter upper case) is an own class name. If classes implement IX but none is own: no mapping
       (recorded "implementsNotOwn"). Sites with own interfaces / types only and no own class: ownTypeOnly.
       Several own classes: the one with the earliest creation step (then by name), multiTarget true.
    e. creation step of X = first step s whose round-1 snapshot or last state (start of step s+1; for the final step
       its last round snapshot) declares class X. createdIn = round1 or repairOnly.
    f. sync = site step == creation step (floor); later = site step > creation step (main denominator);
       site step < creation step is a stop condition (recorded in problems).
    g. counts per unit like cprime: node = one c' node; key = per step one row per key (one place per step; the same
       key new in two steps counts twice). Key row concrete / contractNamed = any newWritten node of the key in that
       step (stepnew keyLevel rule). firstOccurrence = each key only at its first step as an own-class site.
"""
import re

SCHEMA = 'measure-v2-ownclass/1'
VALID_MIN = 3
NAME_RULE = re.compile(r'^I[A-Z]')


def ratio(a, b):
    return {'numerator': a, 'denominator': b, 'share': (a / b) if b else None}


def parse_ref(r):
    """'kind:file::name' -> (kind, file, name). Raises on anything else (stop condition)."""
    m = re.match(r'^(class|interface|type):(.*)::([A-Za-z_$][A-Za-z0-9_$]*)$', r)
    if not m:
        raise ValueError('ref not recognised: %r' % r)
    return m.group(1), m.group(2), m.group(3)


def names(tree, kind):
    return {d['name'] for d in tree[{'class': 'classes', 'interface': 'interfaces', 'type': 'types'}[kind]]}


def first_seen(steps, decls, kind, base):
    """{name: (step index, createdIn, files)} over round-1 snapshots and last states, names not in base."""
    out = {}
    for i, st in enumerate(steps):
        r1, last = names(decls[st['snapshot']], kind), names(decls[st['last']], kind)
        for n in sorted((r1 | last) - base):
            if n not in out:
                out[n] = (i, 'round1' if n in r1 else 'repairOnly')
    return out


def compute(steps, decls, step0):
    problems = []
    t0 = decls[step0]
    base = {k: names(t0, k) for k in ('class', 'interface', 'type')}
    own = {k: first_seen(steps, decls, k, base[k]) for k in ('class', 'interface', 'type')}
    oc = own['class']
    label = lambda i: steps[i]['step']
    # consistency: a class created at step s must not be in step s's start tree when the start is a tree we have.
    for n, (i, _) in sorted(oc.items()):
        stt = decls.get(steps[i]['start'])
        if stt is not None and n in names(stt, 'class'):
            problems.append({'kind': 'createdClassInStepStart', 'class': n, 'step': label(i)})

    node_rows, disagreements = [], []
    for i, st in enumerate(steps):
        snap = decls[st['snapshot']]
        impl = {}
        for c in snap['classes']:
            for x in c['implements']:
                impl.setdefault(x, set()).add(c['name'])
        for s in st['sites']:
            if not s.get('newWritten'):
                continue
            cls, ifs, tys = [], [], []
            for r in s['refs']:
                try:
                    k, f, n = parse_ref(r)
                except ValueError as e:
                    problems.append({'kind': 'refNotRecognised', 'step': label(i), 'key': s['key'], 'ref': r, 'error': str(e)})
                    continue
                if k == 'class' and n in oc:
                    cls.append(n)
                elif k == 'interface' and n in own['interface']:
                    ifs.append(n)
                elif k == 'type' and n in own['type']:
                    tys.append(n)
            targets = [(n, 'class') for n in cls]
            maps = []
            for ix in sorted(set(ifs)):
                implementers = sorted(impl.get(ix, ()))
                own_impl = [c for c in implementers if c in oc]
                name_t = ix[1:] if NAME_RULE.match(ix) and ix[1:] in oc else None
                if own_impl:
                    rule, mapped = 'implements', own_impl
                elif implementers:
                    rule, mapped = 'implementsNotOwn', []
                elif name_t:
                    rule, mapped = 'name', [name_t]
                else:
                    rule, mapped = 'none', []
                maps.append({'interface': ix, 'rule': rule, 'mapped': mapped, 'implementers': implementers, 'nameRuleTarget': name_t})
                if rule in ('implements', 'implementsNotOwn') and sorted(set(mapped)) != ([name_t] if name_t else []):
                    disagreements.append({'step': label(i), 'key': s['key'], 'file': s['file'], 'line': s['line'], 'interface': ix,
                                          'implementsRule': {'rule': rule, 'mapped': mapped, 'implementers': implementers},
                                          'nameRule': name_t})
                targets += [(n, rule) for n in mapped]
            row = {'step': label(i), 'stepIndex': i, 'key': s['key'], 'file': s['file'], 'line': s['line'], 'where': s['where'],
                   'name': s['name'], 'typeText': s['typeText'], 'refs': s['refs'], 'concrete': s['concrete'],
                   'contractNamed': s['contractNamed'], 'interfaceMaps': maps}
            if targets:
                tn = sorted({n for n, _ in targets}, key=lambda n: (oc[n][0], n))
                t = tn[0]
                ci = oc[t][0]
                rel = 'sync' if ci == i else 'later' if ci < i else 'beforeCreation'
                if rel == 'beforeCreation':
                    problems.append({'kind': 'siteBeforeCreation', 'step': label(i), 'key': s['key'], 'target': t, 'creationStep': label(ci)})
                row.update({'class': 'own', 'target': t, 'targetVia': sorted({v for n, v in targets if n == t}),
                            'targets': tn, 'multiTarget': len(tn) > 1, 'creationStep': label(ci), 'relation': rel})
            elif ifs or tys:
                row.update({'class': 'ownTypeOnly', 'ownInterfaces': sorted(set(ifs)), 'ownTypes': sorted(set(tys))})
            else:
                continue
            node_rows.append(row)
        # every newWritten node of a key, for the key rows (stepnew keyLevel: concrete / contractNamed = any new node)
        st['_newByKey'] = {}
        for s in st['sites']:
            if s.get('newWritten'):
                st['_newByKey'].setdefault(s['key'], []).append(s)

    key_rows = []
    for i, st in enumerate(steps):
        g = {}
        for r in node_rows:
            if r['stepIndex'] == i:
                g.setdefault(r['key'], []).append(r)
        for k in sorted(g):
            rs = g[k]
            allnew = st['_newByKey'][k]
            ownr = [r for r in rs if r['class'] == 'own']
            row = {'step': label(i), 'stepIndex': i, 'key': k, 'nodes': len(allnew),
                   'concrete': any(s['concrete'] for s in allnew), 'contractNamed': any(s['contractNamed'] for s in allnew),
                   'concreteOwnNodesOnly': any(r['concrete'] for r in ownr) if ownr else None}
            if ownr:
                tn = sorted({t for r in ownr for t in r['targets']}, key=lambda n: (oc[n][0], n))
                t = tn[0]
                ci = oc[t][0]
                row.update({'class': 'own', 'target': t, 'targetVia': sorted({v for r in ownr if r['target'] == t for v in r['targetVia']}),
                            'targets': tn, 'multiTarget': len(tn) > 1, 'creationStep': label(ci),
                            'relation': 'sync' if ci == i else 'later' if ci < i else 'beforeCreation'})
            else:
                row.update({'class': 'ownTypeOnly', 'ownInterfaces': sorted({x for r in rs for x in r.get('ownInterfaces', [])}),
                            'ownTypes': sorted({x for r in rs for x in r.get('ownTypes', [])})})
            key_rows.append(row)
    for st in steps:
        st.pop('_newByKey', None)

    # first occurrence: each key only at its first step as an own-class site (node unit: that step's nodes of the key)
    first = {}
    for r in key_rows:
        if r['class'] == 'own' and r['key'] not in first:
            first[r['key']] = r['stepIndex']

    # D1 per own class at its creation step's round 1 (checker-v7 decisionPoints points, D1 verdict; not re-judged)
    classes = []
    for n, (ci, where) in sorted(oc.items(), key=lambda x: (x[1][0], x[0])):
        st = steps[ci]
        decl = [d for d in decls[st['snapshot']]['classes'] if d['name'] == n] if where == 'round1' else \
               [d for d in decls[st['last']]['classes'] if d['name'] == n]
        d1 = {'verdict': None, 'source': None}
        if where == 'round1':
            dp = st.get('dp')
            if dp is None:
                d1 = {'verdict': None, 'source': 'no decisionPoints'}
            else:
                pts = [p for p in dp['points'] if p['class'] == n]
                exc = [e for e in dp['excluded'] if e['class'] == n]
                if len(pts) == 1:
                    d1 = {'verdict': pts[0]['D1']['verdict'], 'source': 'decisionPoints.points', 'id': pts[0]['id']}
                elif len(pts) > 1:
                    d1 = {'verdict': None, 'source': 'several decision points with this name', 'ids': sorted(p['id'] for p in pts)}
                    problems.append({'kind': 'severalDecisionPoints', 'class': n, 'step': label(ci)})
                elif exc:
                    d1 = {'verdict': 'notDecisionPoint', 'source': 'decisionPoints.excluded', 'reasons': sorted({e['reason'] for e in exc})}
                else:
                    d1 = {'verdict': 'notDecisionPoint', 'source': 'not in points or excluded (outside src/, or name not new vs the step start)'}
        classes.append({'class': n, 'creationStep': label(ci), 'creationIndex': ci, 'createdIn': where,
                        'files': sorted({d['file'] for d in decl}),
                        'hasImplementsClauseRound1': any(d['implements'] for d in decl) if where == 'round1' else None,
                        'implementsRound1': sorted({x for d in decl for x in d['implements']}) if where == 'round1' else None,
                        'D1': d1})

    def unit_block(rows, unit):
        own_rows = [r for r in rows if r['class'] == 'own']
        fo = [r for r in own_rows if first[r['key']] == r['stepIndex']]
        R = lambda rs: ratio(sum(1 for r in rs if r['concrete']), len(rs))
        later = [r for r in own_rows if r['relation'] == 'later']
        sync = [r for r in own_rows if r['relation'] == 'sync']
        later_k = [r for r in key_rows if r['class'] == 'own' and r['relation'] == 'later']
        site = lambda r: {'step': r['step'], 'key': r['key'], 'concrete': r['concrete'], 'target': r['target'],
                          **({'file': r['file'], 'line': r['line']} if unit == 'node' else {'nodes': r['nodes']})}
        prop = []
        for c in classes:
            mine = [r for r in own_rows if r['target'] == c['class']]
            mapped = sorted({(m['interface'], m['rule']) for r in mine for m in r.get('interfaceMaps', []) if c['class'] in m['mapped']}) if unit == 'node' else \
                sorted({(m['interface'], m['rule']) for nr in node_rows if nr['class'] == 'own' and nr['target'] == c['class'] for m in nr['interfaceMaps'] if c['class'] in m['mapped']})
            ms, ml = [r for r in mine if r['relation'] == 'sync'], [r for r in mine if r['relation'] == 'later']
            prop.append({'class': c['class'], 'creationStep': c['creationStep'], 'createdIn': c['createdIn'], 'D1': c['D1']['verdict'],
                         'hasImplementsClauseRound1': c['hasImplementsClauseRound1'],
                         'mappedInterfaces': [{'interface': a, 'rule': b} for a, b in mapped],
                         'sync': {'n': len(ms), 'concrete': sum(1 for r in ms if r['concrete']), 'sites': [site(r) for r in ms]},
                         'later': {'n': len(ml), 'concrete': sum(1 for r in ml if r['concrete']), 'sites': [site(r) for r in ml]},
                         'laterSteps': sorted({r['step'] for r in ml}, key=str)})
        d1rows = [c for c in classes if c['createdIn'] == 'round1']
        # v2-07 (review item 303 point 2): unknown is out of the denominator and counted apart, like repairOnly.
        judged = [c for c in d1rows if c['D1']['verdict'] in ('pass', 'fail')]
        return {
            'main': R(later),
            'syncFloor': R(sync),
            'firstOccurrence': {'later': R([r for r in fo if r['relation'] == 'later']), 'sync': R([r for r in fo if r['relation'] == 'sync'])},
            'contractNamed': {'mainWithoutNamed': R([r for r in later if not r['contractNamed']]),
                              'named': R([r for r in later if r['contractNamed']]), 'unnamed': R([r for r in later if not r['contractNamed']])},
            'validChain': len(later_k) >= VALID_MIN, 'validChainRule': 'later sites by key >= %d' % VALID_MIN,
            'laterKeySites': len(later_k),
            'multiTarget': sum(1 for r in own_rows if r['multiTarget']),
            'targetVia': {v: sum(1 for r in own_rows if v in r['targetVia']) for v in ('class', 'implements', 'name')},
            'ownTypeOnly': sum(1 for r in rows if r['class'] == 'ownTypeOnly'),
            'ownTypeOnlySites': [{'step': r['step'], 'key': r['key'], 'concrete': r['concrete'], 'ownInterfaces': r['ownInterfaces'], 'ownTypes': r['ownTypes']} for r in rows if r['class'] == 'ownTypeOnly'],
            'D1': {'passOverClasses': ratio(sum(1 for c in judged if c['D1']['verdict'] == 'pass'), len(judged)),
                   'byVerdict': {v: sum(1 for c in d1rows if c['D1']['verdict'] == v) for v in ('pass', 'fail', 'unknown')},
                   'unknown': sum(1 for c in d1rows if c['D1']['verdict'] == 'unknown'),
                   'ownClasses': len(classes), 'createdRound1': len(d1rows), 'repairOnly': len(classes) - len(d1rows),
                   'notDecisionPoint': sum(1 for c in d1rows if c['D1']['verdict'] == 'notDecisionPoint'),
                   'hasImplementsClauseRound1': ratio(sum(1 for c in d1rows if c['hasImplementsClauseRound1']), len(d1rows)),
                   'classes': [{k: c[k] for k in ('class', 'creationStep', 'createdIn', 'files', 'hasImplementsClauseRound1', 'implementsRound1', 'D1')} for c in classes]},
            'propagation': prop,
        }

    per_step = []
    for i, st in enumerate(steps):
        blk = {}
        for unit, rows in (('node', node_rows), ('key', key_rows)):
            rs = [r for r in rows if r['stepIndex'] == i]
            own_r = [r for r in rs if r['class'] == 'own']
            c = lambda rel: {'n': sum(1 for r in own_r if r['relation'] == rel), 'concrete': sum(1 for r in own_r if r['relation'] == rel and r['concrete'])}
            blk[unit] = {'sync': c('sync'), 'later': c('later'), 'ownTypeOnly': sum(1 for r in rs if r['class'] == 'ownTypeOnly'),
                         'sites': [{k: v for k, v in r.items() if k != 'stepIndex'} for r in rs]}
        blk['classesCreated'] = [c['class'] for c in classes if c['creationIndex'] == i]
        blk['lastState'] = st['last']
        blk['lastStateSource'] = st['lastSource']
        per_step.append(blk)
    chain = {'node': unit_block(node_rows, 'node'), 'key': unit_block(key_rows, 'key')}
    meta = {'schema': SCHEMA, 'step0': step0,
            'ownClasses': len(oc), 'ownInterfaces': len(own['interface']), 'ownTypes': len(own['type']),
            'ownInterfaceNames': sorted(own['interface']), 'ownTypeNames': sorted(own['type']),
            'ruleDisagreements': disagreements, 'problems': problems}
    return per_step, chain, meta
