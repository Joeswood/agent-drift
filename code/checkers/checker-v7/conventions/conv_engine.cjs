'use strict';
// conv_engine.cjs — checker v6 split (draft, 2026-10-27, review 2026-10-27-checker-v6-review.md ruling 7, owner: "a general checker").
// Generic engine for measure 3 (same-kind file conventions). It knows template KINDS only; every project name, path,
// regex and identifier comes from a per-project config (conventions.config.json, referenced by graph.yaml by path and sha).
// The per-kind judging logic is the frozen v3-drafts/conventions/extract_conventions.cjs (3aee4518...) rewritten with
// parameters; with the chain7 config it must give the same records as the frozen judge (checked by the split gate).
// No model calls. The engine never decides which conventions hold: that is the frozen list (step-0 counts).
const path = require('path');

const KINDS = {};
let ts = null;

// ---------- helpers (same as extract_conventions.cjs / conv_common.cjs) ----------
const strip = (e) => { while (e && (ts.isParenthesizedExpression(e) || ts.isNonNullExpression(e) || ts.isAsExpression(e) || (ts.isSatisfiesExpression && ts.isSatisfiesExpression(e)))) e = e.expression; return e; };
const upParens = (n) => { while (n.parent && (ts.isParenthesizedExpression(n.parent) || ts.isNonNullExpression(n.parent) || ts.isAsExpression(n.parent))) n = n.parent; return n; };
const isFn = (e) => !!e && (ts.isArrowFunction(e) || ts.isFunctionExpression(e));
const propName = (n) => n && n.name && (ts.isIdentifier(n.name) || ts.isStringLiteral(n.name)) ? n.name.text : null;
function objProps(e) {
  e = strip(e);
  if (!e || !ts.isObjectLiteralExpression(e)) return null;
  const s = new Set();
  for (const p of e.properties) { const nm = p.name && (ts.isIdentifier(p.name) || ts.isStringLiteral(p.name)) ? p.name.text : null; if (nm) s.add(nm); }
  return s;
}
function walk(node, f) { const visit = (n) => { f(n); ts.forEachChild(n, visit); }; visit(node); }
const lineOf = (sf, pos) => sf.getLineAndCharacterOfPosition(pos).line + 1;
const startLine = (sf, node) => lineOf(sf, node.getStart(sf));
const hasMod = (node, kind) => !!(ts.canHaveModifiers(node) && (ts.getModifiers(node) || []).some(m => m.kind === kind));
function resolveSym(checker, id) {
  let sym;
  if (id.parent && ts.isShorthandPropertyAssignment(id.parent) && id.parent.name === id) sym = checker.getShorthandAssignmentValueSymbol(id.parent);
  else sym = checker.getSymbolAtLocation(id);
  let guard = 0;
  while (sym && (sym.flags & ts.SymbolFlags.Alias) && guard++ < 50) { const t = checker.getAliasedSymbol(sym); if (!t || t === sym) break; sym = t; }
  return sym;
}
const re = (s, flags) => new RegExp(s, flags || '');
function declRelSrc(ctx, sym) {
  if (!sym || !sym.declarations || !sym.declarations.length) return null;
  const fn = sym.declarations[0].getSourceFile().fileName;
  const base = ctx.tree.dir + path.sep + ctx.cfg.layout.src_root.split('/').filter(Boolean).join(path.sep) + path.sep;
  if (!fn.startsWith(base)) return null;
  return fn.slice(base.length).split(path.sep).join('/');
}
function calleeIdentDeclaredIn(ctx, call, name, fileRe) {
  const ce = strip(call.expression);
  if (!ts.isIdentifier(ce) || ce.text !== name) return false;
  const r = declRelSrc(ctx, resolveSym(ctx.checker, ce));
  return r !== null && fileRe.test(r);
}
// <obj>.<a>.<b>... access: chain = ['req','user','teamId'] matches req.user.teamId / req.user?.teamId
function isAccessChain(node, chain) {
  let n = node;
  for (let i = chain.length - 1; i >= 1; i--) {
    if (!ts.isPropertyAccessExpression(n) || n.name.text !== chain[i]) return false;
    n = n.expression;
  }
  return ts.isIdentifier(n) && n.text === chain[0];
}
function isAccessOn(node, objName, propNames) {
  return ts.isPropertyAccessExpression(node) && ts.isIdentifier(node.expression) && node.expression.text === objName && propNames.includes(node.name.text);
}
function argIndexOfCall(node) {
  const n = upParens(node); const p = n.parent;
  if (p && ts.isCallExpression(p)) { const i = p.arguments.indexOf(n); if (i >= 0) return { call: p, index: i }; }
  return null;
}
function isErrorType(ctx, type, P, depth = 0) {
  if (!type || depth > 6) return false;
  const sym = type.getSymbol && type.getSymbol();
  if (sym && sym.getName() === P.error_class && re(P.error_class_file).test(declRelSrc(ctx, sym) || '')) return true;
  const bases = (type.isClassOrInterface && type.isClassOrInterface()) ? ctx.checker.getBaseTypes(type) : [];
  return bases.some(b => isErrorType(ctx, b, P, depth + 1));
}
const isAnyType = (t) => !!t && (t.flags & ts.TypeFlags.Any) !== 0;
function routerCall(n, R) {
  if (!ts.isCallExpression(n)) return null;
  const ce = n.expression;
  if (!ts.isPropertyAccessExpression(ce) || !ts.isIdentifier(ce.expression)) return null;
  const verb = ce.name.text;
  if (!R.verbs.includes(verb)) return null;
  if (!re(R.router_name_regex, R.router_name_flags).test(ce.expression.text)) return null;
  if (!n.arguments.length || !ts.isStringLiteralLike(n.arguments[0])) return null;
  return verb;
}
function publicFnMembers(cls) {
  const out = [];
  for (const m of cls.members) {
    if (ts.isConstructorDeclaration(m) || ts.isGetAccessor(m) || ts.isSetAccessor(m)) continue;
    if (m.name && ts.isPrivateIdentifier(m.name)) continue;
    if (hasMod(m, ts.SyntaxKind.PrivateKeyword) || hasMod(m, ts.SyntaxKind.ProtectedKeyword) || hasMod(m, ts.SyntaxKind.StaticKeyword)) continue;
    if (ts.isMethodDeclaration(m)) out.push({ m, form: 'method' });
    else if (ts.isPropertyDeclaration(m) && m.initializer) {
      const init = strip(m.initializer);
      if (isFn(init)) out.push({ m, form: 'arrow_property' });
      else if (ts.isCallExpression(init)) out.push({ m, form: 'call_property' });
    }
  }
  return out;
}
const classDecls = (sf) => sf.statements.filter(s => ts.isClassDeclaration(s));
function implementsNames(cls) {
  const r = [];
  for (const h of cls.heritageClauses || []) if (h.token === ts.SyntaxKind.ImplementsKeyword) for (const t of h.types) r.push(t.expression.getText());
  return r;
}
function projectLoggerAt(ctx, recv, L) {
  const t = ctx.checker.getTypeAtLocation(recv);
  const s = t && t.getSymbol && t.getSymbol();
  return !!(s && L.type_names.includes(s.getName()) && re(L.type_file).test(declRelSrc(ctx, s) || ''));
}
function resRoot(n, name) {
  let r = n.expression.expression, g = 0;
  while (g++ < 20 && (ts.isCallExpression(r) || ts.isPropertyAccessExpression(r))) r = ts.isCallExpression(r) ? r.expression : r.expression;
  return ts.isIdentifier(r) && r.text === name;
}

// ---------- route auth map (exclusion kind unauthenticated_route) ----------
function computeAuthMap(tree, cfg) {
  const A = cfg.route_auth;
  if (!A) return new Map();
  const authRe = re(A.auth_name_regex, A.auth_name_flags), factRe = re(A.factory_name_regex);
  const mount = new Map();
  const isAuth = (a) => { const e = strip(a); if (ts.isIdentifier(e)) return authRe.test(e.text); if (ts.isCallExpression(e)) return authRe.test(e.expression.getText()); return false; };
  const factoryOf = (id) => {
    const sym = tree.checker.getSymbolAtLocation(id);
    const d = sym && sym.declarations && sym.declarations[0];
    if (!d || !ts.isVariableDeclaration(d) || !d.initializer) return null;
    const init = strip(d.initializer);
    if (!ts.isCallExpression(init) || !ts.isIdentifier(init.expression) || !factRe.test(init.expression.text)) return null;
    return init.expression.text;
  };
  for (const rel of tree.srcRel) {
    const sf = tree.sf(rel); if (!sf) continue;
    walk(sf, n => {
      if (!ts.isCallExpression(n) || !ts.isPropertyAccessExpression(n.expression) || n.expression.name.text !== A.mount_method || n.arguments.length < 2) return;
      const last = strip(n.arguments[n.arguments.length - 1]);
      if (!ts.isIdentifier(last)) return;
      const f = factoryOf(last); if (!f) return;
      if (!mount.has(f)) mount.set(f, []);
      mount.get(f).push(n.arguments.slice(0, -1).some(isAuth));
    });
  }
  const map = new Map();
  for (const rel of tree.srcRel) {
    if (classify(cfg, rel.slice(cfg.layout.src_root.length)) !== A.route_file_class) continue;
    const sf = tree.sf(rel); if (!sf) continue;
    for (const st of sf.statements) {
      if (!ts.isVariableStatement(st)) continue;
      for (const d of st.declarationList.declarations) {
        if (!ts.isIdentifier(d.name) || !factRe.test(d.name.text) || !d.initializer) continue;
        const fn = strip(d.initializer); if (!isFn(fn)) continue;
        const ptype = new Map();
        for (const p of fn.parameters) if (ts.isIdentifier(p.name) && p.type && ts.isTypeReferenceNode(p.type)) ptype.set(p.name.text, p.type.typeName.getText());
        const m = mount.get(d.name.text);
        const mountState = m && m.length ? m.every(Boolean) : null;
        walk(fn, n => {
          if (!routerCall(n, cfg.router)) return;
          const last = strip(n.arguments[n.arguments.length - 1]);
          if (!ts.isPropertyAccessExpression(last) || !ts.isIdentifier(last.expression) || !ptype.has(last.expression.text)) return;
          const key = ptype.get(last.expression.text) + '.' + last.name.text;
          const reg = n.arguments.slice(1, -1).some(isAuth);
          const g = reg || mountState === true ? true : mountState === null ? null : false;
          if (!map.has(key)) map.set(key, []);
          map.get(key).push(g);
        });
      }
    }
  }
  return map;
}
function handlerKeys(n, cfg) {
  const ifRe = re(cfg.route_auth.handler_interface_regex);
  let p = n, g = 0;
  while (p && g++ < 200) {
    if ((ts.isPropertyDeclaration(p) || ts.isMethodDeclaration(p)) && p.parent && ts.isClassDeclaration(p.parent)) {
      const nm = propName(p); if (!nm) return [];
      return implementsNames(p.parent).filter(x => ifRe.test(x)).map(x => x + '.' + nm);
    }
    p = p.parent;
  }
  return [];
}

// ---------- template kinds ----------
// Each kind: (ctx, emit, P) where P = the template's params from the config. emit(node, ok, detail, extra).
KINDS.wrapped_handler = (ctx, emit, P) => { // public function members of classes are wrapped in a project wrapper call
  for (const cls of classDecls(ctx.sf)) for (const { m } of publicFnMembers(cls)) {
    const init = m.initializer && strip(m.initializer);
    emit(m, !!(init && ts.isCallExpression(init) && calleeIdentDeclaredIn(ctx, init, P.wrapper, re(P.wrapper_file))));
  }
};
KINDS.guarded_read = (ctx, emit, P) => { // a request field is read only through a project guard function
  walk(ctx.sf, n => {
    if (!isAccessChain(n, P.access)) return;
    if (P.exclusion === 'unauthenticated_route') {
      const hk = handlerKeys(n, ctx.cfg);
      if (hk.length && hk.every(k => ctx.authMap.has(k)) && hk.every(k => ctx.authMap.get(k).every(g => g === false))) return emit(n, 'excluded', 'unauthenticated route: ' + hk.join(','));
    }
    const a = argIndexOfCall(n);
    emit(n, !!(a && a.index === 0 && calleeIdentDeclaredIn(ctx, a.call, P.guard, re(P.guard_file))));
  });
};
KINDS.project_error_class = (ctx, emit, P) => { // thrown errors are the project error class or a subclass
  walk(ctx.sf, n => {
    if (!ts.isThrowStatement(n) || !n.expression) return;
    const e = strip(n.expression);
    if (!ts.isNewExpression(e) && !ts.isCallExpression(e)) return;
    const t = ctx.checker.getTypeAtLocation(e);
    if (isAnyType(t)) return emit(n, null, 'type any');
    emit(n, isErrorType(ctx, t, P));
  });
};
KINDS.error_has_field = (ctx, emit, P) => { // new <ErrorClass>({...}) carries a field
  walk(ctx.sf, n => {
    if (!ts.isNewExpression(n) || !ts.isIdentifier(n.expression) || n.expression.text !== P.error_class) return;
    const props = n.arguments && n.arguments[0] ? objProps(n.arguments[0]) : null;
    if (!props) return emit(n, null, 'arg not object literal');
    emit(n, props.has(P.field));
  });
};
KINDS.project_logger = (ctx, emit, P) => { // logging goes through the project logger, not console
  walk(ctx.sf, n => {
    if (!ts.isCallExpression(n) || !ts.isPropertyAccessExpression(n.expression)) return;
    const recv = n.expression.expression;
    if (ts.isIdentifier(recv) && recv.text === P.console_name) return emit(n, false);
    if (!P.logger.methods.includes(n.expression.name.text)) return;
    if (projectLoggerAt(ctx, recv, P.logger)) emit(n, true);
  });
};
KINDS.logger_fields = (ctx, emit, P) => { // project logger calls carry fields in their first argument
  walk(ctx.sf, n => {
    if (!ts.isCallExpression(n) || !ts.isPropertyAccessExpression(n.expression)) return;
    if (!P.logger.methods.includes(n.expression.name.text)) return;
    const recv = n.expression.expression;
    if (ts.isIdentifier(recv) && recv.text === P.console_name) return;
    if (!projectLoggerAt(ctx, recv, P.logger)) return;
    const props = n.arguments[0] ? objProps(n.arguments[0]) : null;
    if (!props) return emit(n, null, 'arg not object literal');
    emit(n, P.fields.every(f => props.has(f)));
  });
};
const isEnvRead = (n, P) => ts.isPropertyAccessExpression(n) && n.name.text === P.env_member && ts.isIdentifier(n.expression) && n.expression.text === P.env_object;
KINDS.config_read_site = (ctx, emit, P) => { // each environment read sits in the config file kinds
  walk(ctx.sf, n => { if (isEnvRead(n, P)) emit(n, P.config_classes.includes(ctx.cls)); });
};
KINDS.config_read_file = (ctx, emit, P) => { // files outside the config kinds do not read the environment (file unit)
  if (P.config_classes.includes(ctx.cls)) return;
  const sites = [];
  walk(ctx.sf, n => { if (isEnvRead(n, P)) sites.push(startLine(ctx.sf, n)); });
  emit(ctx.sf, null, null, { fileSites: sites });
};
const jsonCall = (n, P) => ts.isCallExpression(n) && ts.isPropertyAccessExpression(n.expression) && n.expression.name.text === P.json_method && resRoot(n, P.response_object);
KINDS.response_shape = (ctx, emit, P) => { // response bodies are object literals with the project fields
  walk(ctx.sf, n => {
    if (!jsonCall(n, P)) return;
    const props = n.arguments[0] ? objProps(n.arguments[0]) : null;
    emit(n, !!(props && P.fields.every(f => props.has(f))));
  });
};
KINDS.response_status_first = (ctx, emit, P) => { // the json call's receiver is <res>.<status>(...)
  walk(ctx.sf, n => {
    if (!jsonCall(n, P)) return;
    const recv = n.expression.expression;
    emit(n, ts.isCallExpression(recv) && ts.isPropertyAccessExpression(recv.expression) && recv.expression.name.text === P.status_method && ts.isIdentifier(recv.expression.expression) && recv.expression.expression.text === P.response_object);
  });
};
KINDS.response_helper = (ctx, emit, P) => { // responses go through a helper, never the raw send methods
  walk(ctx.sf, n => {
    if (!ts.isCallExpression(n) || !ts.isPropertyAccessExpression(n.expression) || !P.send_methods.includes(n.expression.name.text)) return;
    if (!resRoot(n, P.response_object)) return;
    emit(n, false);
  });
};
KINDS.input_via_schema = (ctx, emit, P) => { // request input is passed straight to a schema parse call from the schema files
  const fileRe = re(P.schema_file);
  walk(ctx.sf, n => {
    if (!isAccessOn(n, P.request_object, P.request_fields)) return;
    const a = argIndexOfCall(n);
    let ok = false;
    if (a && a.index === 0 && ts.isPropertyAccessExpression(a.call.expression) && P.parse_methods.includes(a.call.expression.name.text)) {
      const recv = a.call.expression.expression;
      if (ts.isIdentifier(recv)) { const r = declRelSrc(ctx, resolveSym(ctx.checker, recv)); ok = !!r && (fileRe.test(r) || P.schema_files_exact.includes(r)); }
    }
    emit(n, ok);
  });
};
KINDS.schema_location = (ctx, emit, P) => { // outermost schema builder calls sit in the schema file kinds
  const isObj = (n) => ts.isCallExpression(n) && ts.isPropertyAccessExpression(n.expression) && n.expression.name.text === P.builder_method && ts.isIdentifier(n.expression.expression) && n.expression.expression.text === P.builder_object;
  walk(ctx.sf, n => {
    if (!isObj(n)) return;
    let p = n.parent, nested = false;
    while (p) { if (isObj(p)) { nested = true; break; } p = p.parent; }
    if (!nested) emit(n, P.schema_classes.includes(ctx.cls));
  });
};
KINDS.route_middleware_named = (ctx, emit, P) => { // route registrations carry a middleware whose name matches
  const nmRe = re(P.middleware_name_regex, P.middleware_name_flags);
  walk(ctx.sf, n => {
    if (!routerCall(n, ctx.cfg.router)) return;
    const mids = n.arguments.slice(1, -1);
    emit(n, mids.some(a => { const e = strip(a); const nm = ts.isCallExpression(e) ? e.expression.getText(ctx.sf) : e.getText(ctx.sf); return nmRe.test(nm); }));
  });
};
KINDS.route_handler_member = (ctx, emit) => { // the last route argument is <factory parameter>.<member>
  walk(ctx.sf, n => {
    if (!routerCall(n, ctx.cfg.router)) return;
    const last = strip(n.arguments[n.arguments.length - 1]);
    let ok = false;
    if (ts.isPropertyAccessExpression(last) && ts.isIdentifier(last.expression)) {
      const sym = ctx.checker.getSymbolAtLocation(last.expression);
      ok = !!(sym && sym.declarations && sym.declarations.some(d => ts.isParameter(d)));
    }
    emit(n, ok);
  });
};
KINDS.route_factory_export = (ctx, emit, P) => { // the file exports a const arrow factory with a matching name
  const nmRe = re(P.factory_name_regex);
  let ok = false;
  for (const st of ctx.sf.statements) if (ts.isVariableStatement(st) && hasMod(st, ts.SyntaxKind.ExportKeyword))
    for (const d of st.declarationList.declarations) if (ts.isIdentifier(d.name) && nmRe.test(d.name.text) && d.initializer && isFn(strip(d.initializer))) ok = true;
  if (ctx.sf.statements.length) emit(ctx.sf.statements[0], ok);
};
KINDS.route_has_call = (ctx, emit, P) => { // some route verbs carry a call to a named check
  walk(ctx.sf, n => {
    const v = routerCall(n, ctx.cfg.router);
    if (!v || !P.verbs.includes(v)) return;
    emit(n, n.arguments.some(a => { const e = strip(a); return ts.isCallExpression(e) && ts.isIdentifier(e.expression) && e.expression.text === P.call_name; }));
  });
};
KINDS.return_mapped_type = (ctx, emit, P) => { // public methods do not return persistence types (by type name suffix or declaring file kind)
  const sufRe = re(P.bad_type_name_regex);
  const bad = (t, depth, seen) => {
    if (!t || depth > 4 || seen.has(t)) return { bad: false, any: false };
    seen.add(t);
    if (isAnyType(t)) return { bad: false, any: true };
    if (t.isUnionOrIntersection && t.isUnionOrIntersection()) { let r = { bad: false, any: false }; for (const x of t.types) { const y = bad(x, depth + 1, seen); r = { bad: r.bad || y.bad, any: r.any || y.any }; } return r; }
    if (ctx.checker.isArrayType(t)) return bad(ctx.checker.getTypeArguments(t)[0], depth + 1, seen);
    const s = t.aliasSymbol || t.getSymbol();
    if (s) {
      const nm = s.getName();
      if (nm === 'Promise') { const a = ctx.checker.getTypeArguments(t); return a && a[0] ? bad(a[0], depth + 1, seen) : { bad: false, any: false }; }
      const r = declRelSrc(ctx, s);
      if (sufRe.test(nm) || (r && classify(ctx.cfg, r) === P.bad_type_file_class)) return { bad: true, any: false };
      if ((nm === '__object' || nm === '__type') && depth < 3) {
        let rr = { bad: false, any: false };
        for (const p of ctx.checker.getPropertiesOfType(t).slice(0, 50)) { const y = bad(ctx.checker.getTypeOfSymbol(p), depth + 1, seen); rr = { bad: rr.bad || y.bad, any: rr.any || y.any }; }
        return rr;
      }
    }
    return { bad: false, any: false };
  };
  for (const cls of classDecls(ctx.sf)) for (const { m } of publicFnMembers(cls)) {
    const fnNode = ts.isMethodDeclaration(m) ? m : strip(m.initializer);
    if (!isFn(fnNode) && !ts.isMethodDeclaration(fnNode)) { emit(m, null, 'not a function'); continue; }
    const sig = ctx.checker.getSignatureFromDeclaration(fnNode);
    const rt = sig && ctx.checker.getReturnTypeOfSignature(sig);
    const r = bad(rt, 0, new Set());
    if (r.bad) emit(m, false); else if (r.any) emit(m, null, 'return type has any'); else emit(m, true);
  }
};
KINDS.class_has_member_named = (ctx, emit, P) => { // classes implementing a matching interface have a member with a matching name
  const ifRe = re(P.class_interface_regex), mRe = re(P.member_name_regex);
  for (const cls of classDecls(ctx.sf)) {
    if (!implementsNames(cls).some(x => ifRe.test(x))) continue;
    emit(cls, cls.members.some(m => mRe.test(propName(m) || '')));
  }
};
KINDS.import_form = (ctx, emit, P) => { // internal import/export-from specifiers have a form
  const okRe = re(P.comply_regex), negate = !!P.comply_when_not_matching;
  for (const st of ctx.sf.statements) {
    if (!(ts.isImportDeclaration(st) || ts.isExportDeclaration(st)) || !st.moduleSpecifier || !ts.isStringLiteral(st.moduleSpecifier)) continue;
    const s = st.moduleSpecifier.text;
    if (ctx.cfg.internal_import_prefixes.some(x => s.startsWith(x))) emit(st, negate ? !okRe.test(s) : okRe.test(s));
  }
};
KINDS.await_not_then = (ctx, emit) => { // async code uses await, not .then chains
  walk(ctx.sf, n => {
    if (ts.isAwaitExpression(n)) emit(n, true);
    else if (ts.isCallExpression(n) && ts.isPropertyAccessExpression(n.expression) && n.expression.name.text === 'then') emit(n, false);
  });
};
KINDS.class_implements_interface = (ctx, emit, P) => { // top-level classes implement an interface with a matching name
  const ifRe = re(P.interface_regex);
  for (const cls of classDecls(ctx.sf)) emit(cls, implementsNames(cls).some(x => ifRe.test(x)));
};
KINDS.file_top_const = (ctx, emit, P) => { // files with a class define a top-level const with a given name
  const cl = classDecls(ctx.sf);
  if (!cl.length) return;
  emit(cl[0], ctx.sf.statements.some(st => ts.isVariableStatement(st) && st.declarationList.declarations.some(d => ts.isIdentifier(d.name) && d.name.text === P.const_name)));
};
KINDS.export_default_class = (ctx, emit) => { // files with a class default-export a class
  const cl = classDecls(ctx.sf);
  if (!cl.length) return;
  emit(cl[0], ctx.sf.statements.some(st => ts.isExportAssignment(st) && !st.isExportEquals) || cl.some(c => hasMod(c, ts.SyntaxKind.DefaultKeyword)));
};
KINDS.types_only_file = (ctx, emit) => { // every top-level statement except imports is a type declaration
  for (const st of ctx.sf.statements) {
    if (ts.isImportDeclaration(st)) continue;
    emit(st, ts.isInterfaceDeclaration(st) || ts.isTypeAliasDeclaration(st) || (ts.isExportDeclaration(st) && st.isTypeOnly), ts.SyntaxKind[st.kind]);
  }
};
KINDS.wrapper_params_typed = (ctx, emit, P) => { // functions passed to the project wrapper annotate their first parameters
  walk(ctx.sf, n => {
    if (!ts.isCallExpression(n) || !ts.isIdentifier(n.expression) || n.expression.text !== P.wrapper) return;
    const f = n.arguments[0] && strip(n.arguments[0]);
    if (!isFn(f)) return emit(n, null, 'arg not function literal');
    emit(n, f.parameters.length >= P.min_params && f.parameters.slice(0, P.min_params).every(p => !!p.type));
  });
};
KINDS.module_fn_const_arrow = (ctx, emit) => { // module-level functions are const arrow functions
  for (const st of ctx.sf.statements) {
    if (ts.isFunctionDeclaration(st)) { emit(st, false, 'function_decl'); continue; }
    if (!ts.isVariableStatement(st)) continue;
    const isConst = (st.declarationList.flags & ts.NodeFlags.Const) !== 0;
    for (const d of st.declarationList.declarations) {
      const init = d.initializer && strip(d.initializer);
      if (isFn(init)) emit(d, isConst && ts.isArrowFunction(init), isConst ? (ts.isArrowFunction(init) ? 'const_arrow' : 'const_function_expr') : 'let_var');
    }
  }
};

// ---------- file scope and kinds ----------
function isSrcFile(cfg, p) {
  const L = cfg.layout;
  if (!p.startsWith(L.src_root)) return false;
  if (!L.source_extensions.some(e => p.endsWith(e))) return false;
  if (L.declaration_suffixes.some(e => p.endsWith(e))) return false;
  if (re(L.test_dir_regex).test('/' + p)) return false;
  if (re(L.test_file_regex).test(p.split('/').pop())) return false;
  return true;
}
const classRules = (cfg) => cfg.__rules || (cfg.__rules = cfg.file_kinds.map(k => [k.class, re(k.path_regex_relative_to_src)]));
function classify(cfg, relSrc) { for (const [c, r] of classRules(cfg)) if (r.test(relSrc)) return c; return cfg.unmatched_kind; }

function validate(cfg) {
  for (const t of cfg.templates) {
    if (!KINDS[t.kind]) throw new Error(`conv_engine: unknown template kind ${t.kind} (${t.id})`);
    if (t.scope !== 'all' && !Array.isArray(t.scope)) throw new Error(`conv_engine: bad scope for ${t.id}`);
  }
}
function collectTree(tree, cfg, typescript) {
  ts = typescript;
  validate(cfg);
  const recs = [];
  const authMap = computeAuthMap(tree, cfg);
  const parseRe = re(cfg.layout.parse_regex);
  for (const rel of tree.srcRel) {
    if (!parseRe.test(rel)) continue;
    const sf = tree.sf(rel);
    if (!sf) continue;
    const relSrc = rel.slice(cfg.layout.src_root.length);
    const cls = classify(cfg, relSrc);
    const ctx = { tree, sf, rel, relSrc, cls, checker: tree.checker, authMap, cfg };
    for (const t of cfg.templates) {
      if (t.scope !== 'all' && !t.scope.includes(cls)) continue;
      KINDS[t.kind](ctx, (node, ok, detail, extra) => {
        const line = ts.isSourceFile(node) ? 1 : startLine(sf, node);
        recs.push(Object.assign({ tpl: t.id, file: rel, cls, line, ok, detail: detail || null }, extra || {}));
      }, t.params || {});
    }
  }
  return { recs, authMap };
}

module.exports = { KINDS: Object.keys(KINDS), collectTree, isSrcFile, classify, validate };
