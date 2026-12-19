// usage:
//   node rules_scan.v1.mjs full  <repo.git> <roles.json> <commit>            > items.json
//   node rules_scan.v1.mjs pairs <repo.git> <roles.json> <out.jsonl>   (stdin: "<tag> <startSha> <endSha>" per line)
import fs from 'node:fs';
import path from 'node:path';
import {execFileSync, spawn} from 'node:child_process';
import {createRequire} from 'node:module';

const depRoot = import.meta.dirname;
const ts = createRequire(path.join(depRoot, 'package.json'))('./vendor/typescript/lib/typescript.js');
const [mode, repo, rolesFile, arg] = process.argv.slice(2);
const CFG = JSON.parse(fs.readFileSync(rolesFile, 'utf8'));
const MAX_FILES = 5000, MAX_BYTES = 2_000_000, MAX_PAIRS = 5000;
const MUT = new Set(['post', 'put', 'patch', 'delete']);
const ROUTE = new Set(['get', 'post', 'put', 'patch', 'delete', 'all']);
const RX = s => new RegExp(s);
const M = Object.fromEntries(Object.entries(CFG.markers).map(([k, v]) => [k, Array.isArray(v) ? v : RX(v)]));
const fileFilter = {inc: RX(CFG.fileFilter.include), exc: RX(CFG.fileFilter.exclude)};

class Cat {
  constructor(repo) {
    this.p = spawn('git', ['--git-dir', repo, 'cat-file', '--batch'], {stdio: ['pipe', 'pipe', 'inherit']});
    this.buf = Buffer.alloc(0); this.q = [];
    this.p.stdout.on('data', d => { this.buf = Buffer.concat([this.buf, d]); this.pump(); });
  }
  pump() {
    while (this.q.length) {
      const nl = this.buf.indexOf(10);
      if (nl < 0) return;
      const head = this.buf.subarray(0, nl).toString().split(' ');
      if (head[1] === 'missing') { this.buf = this.buf.subarray(nl + 1); this.q.shift()(null); continue; }
      const size = Number(head[2]);
      if (this.buf.length < nl + 1 + size + 1) return;
      const body = this.buf.subarray(nl + 1, nl + 1 + size).toString('utf8');
      this.buf = this.buf.subarray(nl + 2 + size);
      this.q.shift()(body);
    }
  }
  get(sha) { return new Promise(r => { this.q.push(r); this.p.stdin.write(sha + '\n'); }); }
  close() { this.p.stdin.end(); }
}

function fileRole(p) {
  const base = path.posix.basename(p);
  for (const r of CFG.fileRoles) {
    const pathOk = r.path === undefined || RX(r.path).test(p);
    const nameOk = r.name === undefined || RX(r.name).test(base);
    let ok = pathOk && nameOk;
    if (r.orPath && RX(r.orPath).test(p)) ok = true;
    if (r.orName && RX(r.orName).test(base)) ok = true;
    if (ok && r.notName && RX(r.notName).test(base)) ok = false;
    if (ok) return r.role;
  }
  return 'other';
}

const isFn = n => ts.isFunctionDeclaration(n) || ts.isMethodDeclaration(n) || ts.isArrowFunction(n) || ts.isFunctionExpression(n) || ts.isConstructorDeclaration(n);
const nameOf = n => n && n.name && (ts.isIdentifier(n.name) || ts.isStringLiteral(n.name) || ts.isPrivateIdentifier(n.name)) ? n.name.text : null;
const norm = s => s.replace(/\s+/g, '').slice(0, 160);
const hasMod = (n, k) => !!(ts.getModifiers?.(n) || n.modifiers || []).find(m => m.kind === k);

function resolveSpec(from, spec) {
  let base;
  if (spec.startsWith('@/')) base = 'server/src/' + spec.slice(2);
  else if (spec.startsWith('.')) base = path.posix.normalize(path.posix.join(path.posix.dirname(from), spec));
  else return null;
  return base.replace(/\.(js|mjs|cjs|ts)$/, '');
}
function usesIdent(node, name) {
  let hit = false;
  const v = n => { if (hit) return; if (ts.isIdentifier(n) && n.text === name) { hit = true; return; } ts.forEachChild(n, v); };
  v(node); return hit;
}
function hasThrow(node) {
  let hit = false;
  const v = n => { if (hit) return; if (ts.isThrowStatement(n)) { hit = true; return; } if (n !== node && isFn(n)) return; ts.forEachChild(n, v); };
  v(node); return hit;
}
function typeRefNames(t, out, localTypes, depth = 0) {
  if (!t || depth > 6) return;
  const v = n => {
    if (ts.isTypeReferenceNode(n)) {
      const nm = ts.isIdentifier(n.typeName) ? n.typeName.text : n.typeName.right.text;
      if (localTypes.has(nm) && depth < 6) typeRefNames(localTypes.get(nm), out, localTypes, depth + 1);
      else out.add(nm);
      return;
    }
    if (ts.isTypeQueryNode(n)) return;
    ts.forEachChild(n, v);
  };
  v(t);
}
function funcInit(ini) {
  if (!ini) return null;
  if (ts.isArrowFunction(ini) || ts.isFunctionExpression(ini)) return {fn: ini, wrapper: null};
  if (ts.isCallExpression(ini) && ini.arguments.length >= 1 && (ts.isArrowFunction(ini.arguments[0]) || ts.isFunctionExpression(ini.arguments[0])))
    return {fn: ini.arguments[0], wrapper: ini.expression.getText()};
  return null;
}
function isReqHandler(fn) {
  const p = fn.parameters[0];
  if (!p) return false;
  const nm = ts.isIdentifier(p.name) ? p.name.text : '';
  const ty = p.type ? p.type.getText() : '';
  return /^(req|request)$/i.test(nm) || /^Request\b/.test(ty);
}

function analyzeFile(p, text) {
  const sf = ts.createSourceFile(p, text, ts.ScriptTarget.Latest, true, ts.ScriptKind.TS);
  const line = n => sf.getLineAndCharacterOfPosition(n.getStart(sf)).line + 1;
  const r = {role: fileRole(p), imports: [], importedFrom: {}, classes: [], interfaces: [], typeAliases: [], fnDeps: [], routes: [], factories: [],
    mountVars: {}, mounts: [], throws: [], catches: [], env: [], logs: [], resJson: [], appErrors: [], importsZod: false, importsHttp: false};
  const localTypes = new Map();
  for (const st of sf.statements) {
    if (ts.isInterfaceDeclaration(st)) localTypes.set(st.name.text, st);
    if (ts.isTypeAliasDeclaration(st)) localTypes.set(st.name.text, st.type);
  }
  for (const st of sf.statements) {
    if ((ts.isImportDeclaration(st) || ts.isExportDeclaration(st)) && st.moduleSpecifier && ts.isStringLiteral(st.moduleSpecifier)) {
      const spec = st.moduleSpecifier.text;
      let typeOnly = false;
      const names = [];
      if (ts.isImportDeclaration(st)) {
        const c = st.importClause;
        if (c && c.name) names.push(c.name.text);
        if (c && c.namedBindings && ts.isNamedImports(c.namedBindings)) for (const e of c.namedBindings.elements) names.push(e.name.text);
        if (c && c.namedBindings && ts.isNamespaceImport(c.namedBindings)) names.push(c.namedBindings.name.text);
        typeOnly = !!(c && (c.isTypeOnly || (!c.name && c.namedBindings && ts.isNamedImports(c.namedBindings) && c.namedBindings.elements.length && c.namedBindings.elements.every(e => e.isTypeOnly))));
      } else typeOnly = !!st.isTypeOnly;
      const target = resolveSpec(p, spec);
      r.imports.push({spec, target, typeOnly, line: line(st)});
      for (const nm of names) r.importedFrom[nm] = target || spec;
      if (M.zodModule.test(spec)) r.importsZod = true;
      if (M.httpFrameworkModules.test(spec) && !typeOnly) r.importsHttp = true;
    }
  }
  const dup = new Map();
  const keyOf = (kind, container, node) => {
    const k = kind + '|' + (container || '') + '|' + norm(node.getText(sf));
    const i = (dup.get(k) || 0); dup.set(k, i + 1);
    return k + '#' + i;
  };
  const visit = (n, container, inClass) => {
    if (ts.isClassDeclaration(n) || ts.isClassExpression(n)) {
      const cname = nameOf(n) || '<anon>';
      const impl = [], ext = [];
      for (const h of n.heritageClauses || []) for (const t of h.types) {
        const nm = t.expression.getText(sf);
        (h.token === ts.SyntaxKind.ImplementsKeyword ? impl : ext).push(nm);
      }
      const cl = {name: cname, line: line(n), abstract: hasMod(n, ts.SyntaxKind.AbstractKeyword), implements: impl, extends: ext[0] || null,
        staticServiceName: false, handlers: [], depTypes: [], news: [], memberNames: []};
      const deps = new Set();
      for (const m of n.members) {
        const mname = nameOf(m);
        if (mname) cl.memberNames.push(mname);
        if (ts.isPropertyDeclaration(m) && mname === CFG.markers.serviceNameStatic && hasMod(m, ts.SyntaxKind.StaticKeyword)) cl.staticServiceName = true;
        if (ts.isConstructorDeclaration(m)) for (const prm of m.parameters) typeRefNames(prm.type, deps, localTypes);
        if (ts.isPropertyDeclaration(m) && !hasMod(m, ts.SyntaxKind.StaticKeyword) && m.type && !funcInit(m.initializer)) typeRefNames(m.type, deps, localTypes);
        let fi = null;
        if (ts.isMethodDeclaration(m)) fi = {fn: m, wrapper: null};
        else if (ts.isPropertyDeclaration(m)) fi = funcInit(m.initializer);
        if (fi && mname && (fi.wrapper || isReqHandler(fi.fn))) {
          const t = fi.fn.getText(sf);
          const reads = M.inputSources.test(t);
          let parsedValidated = false, parsedAny = false;
          const v = x => {
            if (ts.isCallExpression(x) && ts.isPropertyAccessExpression(x.expression) && M.schemaParse.test(x.expression.name.text)) {
              parsedAny = true;
              const obj = x.expression.expression;
              const root = ts.isPropertyAccessExpression(obj) ? obj.expression : obj;
              if (ts.isIdentifier(root) && r.importedFrom[root.text] && M.validationModule.test(r.importedFrom[root.text])) parsedValidated = true;
            }
            ts.forEachChild(x, v);
          };
          v(fi.fn);
          const tn = t.replace(/\s/g, '');
          const teamRefs = (tn.match(/req\.user\??\.teamId/g) || []).length;
          const teamWrapped = (tn.match(new RegExp(CFG.markers.tenantWrapper + '\\(req\\.user\\??\\.teamId', 'g')) || []).length;
          cl.handlers.push({name: mname, line: line(m), wrapper: fi.wrapper, reads, parsedValidated, parsedAny, teamRefs, teamWrapped});
        }
      }
      const nv = x => {
        if (ts.isNewExpression(x) && ts.isIdentifier(x.expression)) cl.news.push({name: x.expression.text, line: line(x)});
        ts.forEachChild(x, nv);
      };
      ts.forEachChild(n, nv);
      cl.depTypes = [...deps];
      r.classes.push(cl);
      for (const m of n.members) {
        const mname = nameOf(m) || '<anon>';
        ts.forEachChild(m, c => visit(c, cname + '.' + mname, true));
      }
      return;
    }
    if (ts.isInterfaceDeclaration(n)) r.interfaces.push(n.name.text);
    if (ts.isTypeAliasDeclaration(n)) r.typeAliases.push(n.name.text);
    if (!inClass && (ts.isFunctionDeclaration(n) || (ts.isVariableDeclaration(n) && n.initializer && (ts.isArrowFunction(n.initializer) || ts.isFunctionExpression(n.initializer))))) {
      const fn = ts.isFunctionDeclaration(n) ? n : n.initializer;
      const fname = nameOf(n);
      if (fname && container === null) {
        const deps = new Set();
        for (const prm of fn.parameters) typeRefNames(prm.type, deps, localTypes);
        r.fnDeps.push({name: fname, line: line(n), depTypes: [...deps]});
        if (M.routeFactory.test(fname)) r.factories.push({name: fname, line: line(n), params: fn.parameters.map(q => ts.isIdentifier(q.name) ? q.name.text : '')});
      }
      ts.forEachChild(n, c => visit(c, fname || container, inClass));
      return;
    }
    if (ts.isVariableDeclaration(n) && ts.isIdentifier(n.name) && n.initializer && ts.isCallExpression(n.initializer) && ts.isIdentifier(n.initializer.expression) && M.routeFactory.test(n.initializer.expression.text))
      r.mountVars[n.name.text] = n.initializer.expression.text;
    if (ts.isCallExpression(n) && ts.isPropertyAccessExpression(n.expression)) {
      const obj = n.expression.expression, meth = n.expression.name.text;
      if (ts.isIdentifier(obj) && /router/i.test(obj.text) && ROUTE.has(meth) && n.arguments.length >= 2 && ts.isStringLiteralLike(n.arguments[0])) {
        const mids = n.arguments.slice(1, -1).map(a => a.getText(sf));
        const last = n.arguments[n.arguments.length - 1];
        r.routes.push({key: meth + ' ' + n.arguments[0].text, line: line(n), mutating: MUT.has(meth), guard: mids.some(t => M.roleGuard.test(t)),
          auth: mids.some(t => M.authMiddleware.test(t)), handlerRef: ts.isPropertyAccessExpression(last)});
      }
      if (ts.isIdentifier(obj) && obj.text === 'app' && meth === 'use' && n.arguments.length >= 2 && ts.isStringLiteralLike(n.arguments[0])) {
        const args = n.arguments.slice(1).map(a => a.getText(sf));
        r.mounts.push({path: n.arguments[0].text, routerVar: args[args.length - 1], auth: args.slice(0, -1).some(t => M.authMiddleware.test(t))});
      }
      const objText = obj.getText(sf).replace(/\s|\?/g, '');
      if (ts.isIdentifier(obj) && obj.text === 'console') r.logs.push({key: keyOf('log', container, n), line: line(n), console: true, structured: false});
      else if (M.loggerObject.test(objText) && /^(info|warn|error|debug)$/.test(meth)) {
        const a0 = n.arguments[0];
        const structured = !!(a0 && ts.isObjectLiteralExpression(a0) && a0.properties.some(pp => nameOf(pp) === 'service' || (ts.isShorthandPropertyAssignment(pp) && pp.name.text === 'service')));
        r.logs.push({key: keyOf('log', container, n), line: line(n), console: false, structured});
      }
      if (meth === 'json' && /\bres\b/.test(objText.split('.')[0] || '') ) {
        const a0 = n.arguments[0];
        const keys = a0 && ts.isObjectLiteralExpression(a0) ? a0.properties.map(pp => nameOf(pp) || (ts.isShorthandPropertyAssignment(pp) ? pp.name.text : null)) : [];
        r.resJson.push({key: keyOf('json', container, n), line: line(n), envelope: M.responseEnvelopeKeys.every(k => keys.includes(k))});
      }
    }
    if (ts.isNewExpression(n) && ts.isIdentifier(n.expression) && M.projectErrorClass.test(n.expression.text)) {
      const a0 = n.arguments && n.arguments[0];
      const hasService = !!(a0 && ts.isObjectLiteralExpression(a0) && a0.properties.some(pp => nameOf(pp) === 'service' || (ts.isShorthandPropertyAssignment(pp) && pp.name.text === 'service')));
      r.appErrors.push({key: keyOf('apperr', container, n), line: line(n), hasService});
    }
    if (ts.isThrowStatement(n) && n.expression && ts.isNewExpression(n.expression) && ts.isIdentifier(n.expression.expression))
      r.throws.push({key: keyOf('throw', container, n), line: line(n), ctor: n.expression.expression.text});
    if (ts.isCatchClause(n)) {
      const v = n.variableDeclaration && ts.isIdentifier(n.variableDeclaration.name) ? n.variableDeclaration.name.text : null;
      r.catches.push({key: keyOf('catch', container, n), line: line(n), swallowed: !hasThrow(n.block) && !(v && usesIdent(n.block, v))});
    }
    if (ts.isPropertyAccessExpression(n) && ts.isIdentifier(n.expression) && n.expression.text === 'process' && n.name.text === 'env')
      r.env.push({line: line(n)});
    ts.forEachChild(n, c => visit(c, container, inClass));
  };
  visit(sf, null, false);
  return r;
}

const cache = new Map();
const cat = new Cat(repo);

async function loadCommit(commit) {
  const ls = execFileSync('git', ['--git-dir', repo, 'ls-tree', '-r', '-l', commit, CFG.sourceRoot], {maxBuffer: 64 << 20}).toString().split('\n').filter(Boolean);
  const F = new Map();
  for (const ln of ls) {
    const m = ln.match(/^\d+ blob ([0-9a-f]{40})\s+(\d+|-)\t(.+)$/);
    if (!m) continue;
    const p = m[3];
    if (!fileFilter.inc.test(p) || fileFilter.exc.test(p) || Number(m[2]) > MAX_BYTES) continue;
    const k = p + '@' + m[1];
    if (!cache.has(k)) { const text = await cat.get(m[1]); cache.set(k, text == null ? null : analyzeFile(p, text)); }
    if (cache.get(k)) F.set(p, cache.get(k));
    if (F.size >= MAX_FILES) break;
  }
  return F;
}

function classRole(cl, fileRoleName, extendsOf) {
  const chain = [];
  let e = cl.extends, guard = 0;
  while (e && guard++ < 10) { chain.push(e); e = extendsOf.get(e) || null; }
  for (const r of CFG.classRoles) {
    let ok = false;
    if (r.extendsChain && chain.some(x => RX(r.extendsChain).test(x))) ok = true;
    if (r.className && RX(r.className).test(cl.name)) ok = true;
    if (r.orImplements && cl.implements.some(x => RX(r.orImplements).test(x.replace(/<.*$/, '')))) ok = true;
    if (r.implements && cl.implements.some(x => RX(r.implements).test(x.replace(/<.*$/, '')))) ok = true;
    if (ok) return r.role;
  }
  return fileRoleName;
}

function fileExists(files, target) {
  if (!target) return null;
  for (const c of [target + '.ts', target + '/index.ts']) if (files.has(c)) return c;
  return null;
}

// items: [rule, scope('el'|'file'), key, role, ok, file, line, detail]
function itemsOf(F) {
  const files = new Set(F.keys());
  const extendsOf = new Map(), classInfo = new Map(), ifaceNames = new Set();
  for (const [, r] of F) {
    for (const c of r.classes) { extendsOf.set(c.name, c.extends); classInfo.set(c.name, c); }
    for (const i of r.interfaces) ifaceNames.add(i);
    for (const t of r.typeAliases) ifaceNames.add(t);
  }
  const isErrorClass = nm => { let e = nm, g = 0; while (e && g++ < 10) { if (e === 'Error') return true; e = extendsOf.get(e); } return false; };
  const concreteProject = nm => classInfo.has(nm) && !classInfo.get(nm).abstract && !isErrorClass(nm);
  const implementsViaBase = cl => { let e = cl.extends, g = 0; while (e && g++ < 10) { const b = classInfo.get(e); if (!b) return false; if (b.implements.length || b.abstract) return true; e = b.extends; } return false; };
  const factoryMount = new Map();
  for (const [p, r] of F) if (M.routesMountFile.test(p)) for (const mt of r.mounts) { const fac = r.mountVars[mt.routerVar]; if (fac) factoryMount.set(fac, mt); }
  const out = [];
  const push = (rule, scope, key, role, ok, file, line, detail) => out.push([rule, scope, key, role, ok ? 1 : 0, file, line, detail || null]);
  for (const [p, r] of F) {
    const fr = r.role;
    for (const cl of r.classes) {
      const cr = classRole(cl, fr, extendsOf);
      const ck = p + '|' + cl.name;
      if (cr === 'error') continue;
      push('iface.impl', 'el', ck, cr, cl.implements.length > 0 || implementsViaBase(cl), p, cl.line, cl.implements.join(',') || (cl.extends ? 'extends ' + cl.extends : ''));
      const proj = cl.depTypes.filter(t => t !== cl.name && (classInfo.has(t) || ifaceNames.has(t)) && !isErrorClass(t));
      if (proj.length) { const bad = proj.filter(concreteProject); push('iface.consumerTyped', 'el', ck, cr, bad.length === 0, p, cl.line, bad.join(',')); }
      const badNew = cl.news.filter(x => x.name !== cl.name && concreteProject(x.name));
      push('di.noNew', 'el', ck, cr, badNew.length === 0, p, badNew[0] ? badNew[0].line : cl.line, badNew.map(x => x.name).join(','));
      push('class.serviceName', 'el', ck, cr, cl.staticServiceName, p, cl.line);
      for (const cp of CFG.classPlacement) if (RX(cp.className).test(cl.name)) push('name.classPlacement', 'el', ck, cr, RX(cp.path).test(p), p, cl.line);
      if (cl.implements.length) {
        const local = cl.implements.map(x => x.replace(/<.*$/, '')).filter(x => !r.importedFrom[x]);
        const fromContract = cl.implements.map(x => x.replace(/<.*$/, '')).some(x => { const t = fileExists(files, r.importedFrom[x]); return t && F.get(t).role === 'contract'; });
        push('iface.contractFile', 'el', ck, cr, fromContract, p, cl.line, local.length ? 'declared-in-same-file' : '');
        push('iface.sameFile', 'el', ck, cr, local.length === cl.implements.length, p, cl.line, local.length === cl.implements.length ? '' : 'imported');
      }
      if (proj.length) push('layer.noRepoDep', 'el', ck, cr, !proj.some(t => /Repository$/.test(t)), p, cl.line, proj.filter(t => /Repository$/.test(t)).join(','));
      if (cr === 'repository') push('repo.mapper', 'el', ck, cr, cl.memberNames.some(m => /^to[A-Z]\w*$/.test(m) || /^map[A-Z]/.test(m)) , p, cl.line);
      for (const h of cl.handlers) {
        const hk = p + '|' + cl.name + '.' + h.name;
        push('err.asyncWrapper', 'el', hk, cr, !!(h.wrapper && M.asyncWrapper.test(h.wrapper)), p, h.line, h.wrapper || '');
        if (h.teamRefs) push('tenant.teamIdGuard', 'el', hk, cr, h.teamWrapped >= h.teamRefs, p, h.line);
        if (h.reads) push('input.schema', 'el', hk, cr, h.parsedValidated, p, h.line, h.parsedAny && !h.parsedValidated ? 'parse-not-from-validation' : '');
      }
    }
    for (const f of r.fnDeps) {
      const proj = f.depTypes.filter(t => classInfo.has(t) || ifaceNames.has(t));
      if (!proj.length) continue;
      const bad = proj.filter(concreteProject);
      push('iface.consumerTyped', 'el', p + '|fn ' + f.name, fr, bad.length === 0, p, f.line, bad.join(','));
      push('layer.noRepoDep', 'el', p + '|fn ' + f.name, fr, !proj.some(t => /Repository$/.test(t)), p, f.line, proj.filter(t => /Repository$/.test(t)).join(','));
    }
    let mount = null;
    for (const fac of r.factories) if (factoryMount.has(fac.name)) mount = factoryMount.get(fac.name);
    for (const rt of r.routes) {
      const rk = p + '|' + rt.key;
      if (rt.mutating) push('route.roleGuard', 'el', rk, fr, rt.guard, p, rt.line);
      if (mount) push('route.authenticated', 'el', rk, fr, mount.auth || rt.auth, p, rt.line, mount.path);
      push('route.handlerRef', 'el', rk, fr, rt.handlerRef, p, rt.line);
    }
    if (fr === 'route') push('route.factory', 'file', p, fr, r.factories.length > 0, p, 1);
    for (const t of r.throws) {
      if (t.ctor !== 'Error' && !classInfo.has(t.ctor)) continue;
      push('err.projectError', 'el', p + '|' + t.key, fr, isErrorClass(t.ctor) && t.ctor !== 'Error', p, t.line, t.ctor);
    }
    for (const c of r.catches) push('err.noSwallow', 'el', p + '|' + c.key, fr, !c.swallowed, p, c.line);
    for (const a of r.appErrors) push('err.appErrorService', 'el', p + '|' + a.key, fr, a.hasService, p, a.line);
    for (const l of r.logs) {
      push('log.projectLogger', 'el', p + '|' + l.key, fr, !l.console, p, l.line);
      if (!l.console) push('log.structured', 'el', p + '|' + l.key, fr, l.structured, p, l.line);
    }
    for (const j of r.resJson) push('resp.envelope', 'el', p + '|' + j.key, fr, j.envelope, p, j.line);
    if (!M.envAllowedPath.test(p)) push('env.configOnly', 'file', p, fr, r.env.length === 0, p, r.env[0] ? r.env[0].line : 1, r.env.length ? String(r.env.length) : '');
    const modelImps = r.imports.filter(im => { const t = fileExists(files, im.target); return t && t !== p && M.modelFile.test(t); });
    push('layer.noModelImport', 'file', p, fr, modelImps.length === 0, p, modelImps[0] ? modelImps[0].line : 1, modelImps.map(i => i.spec).join(','));
    const repoImps = r.imports.filter(im => { const t = fileExists(files, im.target); return t && t !== p && !im.typeOnly && M.repositoryImplFile.test(t); });
    push('layer.noRepoImplImport', 'file', p, fr, repoImps.length === 0, p, repoImps[0] ? repoImps[0].line : 1, repoImps.map(i => i.spec).join(','));
    push('layer.noHttpFramework', 'file', p, fr, !r.importsHttp, p, 1);
    if (fr === 'validation') push('validation.zod', 'file', p, fr, r.importsZod, p, 1);
    for (const pl of CFG.placement) if (RX(pl.dir).test(p)) push('name.filePlacement', 'file', p, fr, RX(pl.pattern).test(path.posix.basename(p)), p, 1);
  }
  return out;
}

if (mode === 'full') {
  const F = await loadCommit(arg);
  process.stdout.write(JSON.stringify({commit: arg, nFiles: F.size, roles: Object.fromEntries([...F].map(([p, r]) => [p, r.role])), items: itemsOf(F)}));
} else if (mode === 'pairs') {
  const out = fs.createWriteStream(arg, {flags: 'a'});
  const lines = fs.readFileSync(0, 'utf8').split('\n').map(s => s.trim()).filter(Boolean).slice(0, MAX_PAIRS);
  const itemCache = new Map();
  const getItems = async c => { if (!itemCache.has(c)) { const F = await loadCommit(c); itemCache.set(c, {files: new Set(F.keys()), items: itemsOf(F)}); if (itemCache.size > 40) itemCache.delete(itemCache.keys().next().value); } return itemCache.get(c); };
  for (const ln of lines) {
    const [tag, a, b] = ln.split(/\s+/);
    if (!/^[0-9a-f]{40}$/.test(a) || !/^[0-9a-f]{40}$/.test(b)) continue;
    const S = await getItems(a), E = await getItems(b);
    const startKeys = new Set(S.items.map(x => x[0] + '\u0000' + x[2]));
    const startBad = new Set(S.items.filter(x => !x[4]).map(x => x[0] + '\u0000' + x[2]));
    const fresh = [], oldFileNewViolations = [];
    for (const x of E.items) {
      const k = x[0] + '\u0000' + x[2];
      if (x[1] === 'file') {
        if (!S.files.has(x[5])) fresh.push(x);
        else if (!x[4] && !startBad.has(k)) oldFileNewViolations.push(x);
      } else if (!startKeys.has(k)) fresh.push(x);
    }
    out.write(JSON.stringify({tag, start: a, end: b, fresh, oldFileNewViolations}) + '\n');
  }
  out.end();
}
cat.close();
