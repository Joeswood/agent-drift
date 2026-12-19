'use strict';
// usage: node livepage.cjs --git-dir G --commit C --cum CUM_JSON [--out-md F] [--out-json F]
//   G: a git dir that has commit C (read-only: ls-tree, cat-file, rev-parse only)
//   CUM_JSON: checker/analyze.mjs output whose snapshot is the tree of C (repositories.classes is read)
// Output: a Markdown fragment (appended to the B rules page) and a JSON record. No timestamps; the same
// input gives byte-identical output.
//
// Part 1, functions: the U scope of v3-drafts/reuse/RULES.md section 2 (module-level exported function and
//   const-function declarations in non-test server/src files, no class methods), computed on the tree of C
//   with reuse_lib.cjs moduleFunctions/isSrcFile (required read-only, not copied, not changed). Files are parsed
//   one by one with ts.createSourceFile (syntax only; U needs no type checker), so nothing is written to disk.
// Part 2: repository classes from CUM_JSON repositories.classes; composition-root files and model files are
//   not in cum.json (schemaVersion 4 has neither), so they are computed here from the same tree, by syntax:
//   composition root = files under graph.yaml composition_root.paths with `new <repository class>(`;
//   model files = files with a mongoose model() call (`<mongoose import>.model(` or a named `model` import from
//   'mongoose'), grouped by the folder under graph.yaml domains.root.
//   Both lists say "recognized by syntax" on the page (review 10-26, livepage point 1).
// Limitation (for the execution session): model files are recognized only by a direct model() call on the
//   mongoose import; a model defined as mongoose.models.X (e.g. `mongoose.models.X || model(...)` without a
//   recognized call) or through connection.model() (a Connection object, not the mongoose import) can be missed.
//   Composition-root files are recognized only by `new <RepositoryClass>(` with the class name as a plain identifier.
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const { execFileSync } = require('child_process');

// pipeline-formal copy (2026-10-27): this file sits in v3-drafts/pipeline-formal/livepage/, one level deeper than
// v3-drafts/livepage/, so EXP is three levels up; the default graph is the frozen graph-v6/graph.yaml (review ruling
// 24.3: the formal pipeline uses graph-v6, not CHAIN7_GRAPH). CHAIN7_GRAPH is still read for the unit tests' temporary
// graph copies only; workflow.py refuses to start when CHAIN7_GRAPH is set and never passes it to node.
const EXP = path.resolve(__dirname, '..', '..', '..');
const RL = require(path.join(EXP, 'v3-drafts', 'reuse', 'tools', 'reuse_lib.cjs'));
const ts = RL.ts;
const DEP_ROOT = process.env.CHAIN7_DEPS_ROOT || '<EXPERIMENT_ROOT>/c1-preparation-2026-10-01/baseline/server';
const GRAPH = process.env.CHAIN7_GRAPH ? path.resolve(process.env.CHAIN7_GRAPH) : path.join(EXP, 'graph-v6', 'graph.yaml');

const MAX_FILES = 5000;
const MAX_BYTES = 256 << 20;
const SCHEMA = 'livepage-1';

// Every explanatory sentence the page can contain (D3 leak review reads this list).
const TEXT = {
  title: '## Code index',
  intro: 'Generated from the repository as it was when this task started.',
  fnHead: '### Exported functions',
  fnNote: 'Module-level exported functions in src/ (test files excluded), by file.',
  repoHead: '### Repository classes',
  repoNote: 'Classes recognized as repositories.',
  crootHead: '### Composition root files',
  crootNote: 'Files under src/config/ that construct a repository class (recognized by syntax).',
  modelHead: '### Model files',
  modelNote: 'Files that define Mongoose models (recognized by syntax), by folder under src/domain/.',
  otherFolder: 'outside src/domain/',
  none: '(none)',
  declaredType: 'declared type',
};

// Folder paths written into the fixed sentences above (ids as in d3/SENTENCES.json). The lists are filtered by
// graph.yaml, the sentences are fixed text, so generate() first asserts they agree and throws if not (review 10-26).
// The sentence text is not changed by this check. composition_root.paths must be exactly [path]; domains.root must
// be present and equal to path (the generator's fallback default does not count as agreement).
const TEXT_PATHS = [
  { id: 'L008', key: 'crootNote', path: 'src/config/', graphKey: 'composition_root.paths' },
  { id: 'L010', key: 'modelNote', path: 'src/domain/', graphKey: 'domains.root' },
  { id: 'L011', key: 'otherFolder', path: 'src/domain/', graphKey: 'domains.root' },
];
const SENT_PATH = /src\/[A-Za-z0-9_.-]+(?:\/[A-Za-z0-9_.-]+)*\//g; // folder paths below src/ (bare `src/` is the U scope, not graph)
function checkSentenceScopes(graph, graphFile) {
  const where = ' (graph.yaml: ' + (graphFile || GRAPH) + ')';
  for (const [key, text] of Object.entries(TEXT)) {
    for (const p of text.match(SENT_PATH) || []) {
      if (!TEXT_PATHS.some(t => t.key === key && t.path === p)) {
        throw new Error('livepage scope check: fixed sentence ' + key + ' ' + JSON.stringify(text) + ' hard-codes path ' +
          JSON.stringify(p) + ' that is not tied to a graph.yaml field' + where);
      }
    }
  }
  const g = graph || {};
  for (const t of TEXT_PATHS) {
    const text = TEXT[t.key];
    const id = 'fixed sentence ' + t.id + ' (' + t.key + ') ' + JSON.stringify(text);
    if (typeof text !== 'string' || !text.includes(t.path)) {
      throw new Error('livepage scope check: ' + id + ' does not contain path ' + JSON.stringify(t.path) + where);
    }
    let raw, ok;
    if (t.graphKey === 'composition_root.paths') {
      raw = (g.composition_root || {}).paths;
      ok = Array.isArray(raw) && raw.length === 1 && raw[0] === t.path;
    } else {
      raw = (g.domains || {}).root;
      ok = raw === t.path;
    }
    if (!ok) {
      throw new Error('livepage scope check: ' + id + ' hard-codes path ' + JSON.stringify(t.path) + ', but graph.yaml ' +
        t.graphKey + ' is ' + (raw === undefined ? '(missing)' : JSON.stringify(raw)) + where);
    }
  }
}

function sha(b) { return crypto.createHash('sha256').update(b).digest('hex'); }
function git(gitDir, args, input) {
  return execFileSync('git', ['--git-dir', gitDir, ...args], {
    maxBuffer: MAX_BYTES, input: input === undefined ? '' : input, stdio: ['pipe', 'pipe', 'pipe'], timeout: 60000,
  });
}
function cmp(a, b) { return a < b ? -1 : a > b ? 1 : 0; }
function norm(s) { return s.replace(/\s+/g, ' ').trim(); }

function readGraph() {
  const yaml = require(require.resolve('js-yaml', { paths: [DEP_ROOT] }));
  return yaml.load(fs.readFileSync(GRAPH, 'utf8'));
}

// ---------- tree (in memory) ----------
function readTree(gitDir, commit) {
  const names = git(gitDir, ['ls-tree', '-r', '-z', '--name-only', commit, '--', 'server/src']).toString('utf8')
    .split('\0').filter(Boolean).filter(RL.isSrcFile).sort(cmp);
  if (names.length > MAX_FILES) throw new Error('too many files: ' + names.length);
  if (!names.length) return new Map();
  const out = git(gitDir, ['cat-file', '--batch'], names.map(n => commit + ':' + n).join('\n') + '\n');
  const files = new Map();
  let pos = 0;
  for (const n of names) {
    const nl = out.indexOf(0x0a, pos);
    const head = out.slice(pos, nl).toString('utf8').split(' ');
    if (head[1] !== 'blob') throw new Error('not a blob: ' + n + ' ' + head.join(' '));
    const size = Number(head[2]);
    if (!(size >= 0) || size > MAX_BYTES) throw new Error('bad size for ' + n);
    files.set(n, out.slice(nl + 1, nl + 1 + size).toString('utf8'));
    pos = nl + 1 + size + 1;
  }
  return files;
}

function scriptKind(p) {
  if (p.endsWith('.tsx')) return ts.ScriptKind.TSX;
  if (p.endsWith('.ts') || p.endsWith('.mts') || p.endsWith('.cts')) return ts.ScriptKind.TS;
  return ts.ScriptKind.JS;
}
function parse(p, text) { return ts.createSourceFile('/' + p, text, ts.ScriptTarget.Latest, true, scriptKind(p)); }
const srcRel = p => p.replace(/^server\//, ''); // paths as the rules page writes them (src/...)

// ---------- signatures ----------
function stripExpr(e) {
  while (e && (ts.isParenthesizedExpression(e) || ts.isAsExpression(e) || (ts.isSatisfiesExpression && ts.isSatisfiesExpression(e)) ||
    ts.isTypeAssertionExpression(e) || ts.isNonNullExpression(e))) e = e.expression;
  return e;
}
function bindingText(n, sf) {
  if (ts.isIdentifier(n)) return n.text;
  if (ts.isObjectBindingPattern(n)) {
    if (!n.elements.length) return '{}';
    return '{ ' + n.elements.map(e => (e.dotDotDotToken ? '...' : '') +
      (e.propertyName ? norm(e.propertyName.getText(sf)) + ': ' : '') + bindingText(e.name, sf)).join(', ') + ' }';
  }
  if (ts.isArrayBindingPattern(n)) {
    return '[' + n.elements.map(e => ts.isOmittedExpression(e) ? '' : (e.dotDotDotToken ? '...' : '') + bindingText(e.name, sf)).join(', ') + ']';
  }
  return norm(n.getText(sf));
}
// Parameter: name, `?` when optional or defaulted (the default expression itself is left out), declared type.
function paramText(p, sf) {
  let s = (p.dotDotDotToken ? '...' : '') + bindingText(p.name, sf);
  if (p.questionToken || p.initializer) s += '?';
  if (p.type) s += ': ' + norm(p.type.getText(sf));
  return s;
}
function fnSig(fn, sf) {
  const asyncKw = (ts.getModifiers(fn) || []).some(m => m.kind === ts.SyntaxKind.AsyncKeyword) ? 'async ' : '';
  const tps = fn.typeParameters && fn.typeParameters.length ? '<' + fn.typeParameters.map(t => norm(t.getText(sf))).join(', ') + '>' : '';
  const ps = '(' + fn.parameters.map(p => paramText(p, sf)).join(', ') + ')';
  const ret = fn.type ? ': ' + norm(fn.type.getText(sf)) : '';
  return { asyncKw, rest: tps + ps + ret };
}
// One or more signature strings for a moduleFunctions record (overloads: the overload signatures).
function signatures(rec, exportName, sf) {
  const label = exportName === 'default' ? 'default' : exportName;
  if (rec.kind === 'function') {
    const withBody = rec.nodes.filter(n => n.body);
    const overloads = rec.nodes.filter(n => !n.body);
    const use = overloads.length && withBody.length ? overloads : rec.nodes.slice(0, 1);
    return use.map(n => { const s = fnSig(n, sf); return s.asyncKw + label + s.rest; });
  }
  const d = rec.node; // VariableDeclaration with a function initializer
  const fn = stripExpr(d.initializer);
  const s = fnSig(fn, sf);
  const declType = d.type ? ' [' + TEXT.declaredType + ': ' + norm(d.type.getText(sf)) + ']' : '';
  return [s.asyncKw + label + s.rest + declType];
}

function functionsOf(files) {
  const out = [];
  for (const [p, text] of files) {
    const sf = parse(p, text);
    const { byLocal } = RL.moduleFunctions(sf);
    for (const rec of byLocal.values()) {
      for (const n of [...rec.exportNames].sort(cmp)) {
        out.push({
          file: srcRel(p), name: n, localName: rec.localName, kind: rec.kind,
          line: sf.getLineAndCharacterOfPosition(rec.node.getStart(sf)).line + 1,
          signatures: signatures(rec, n, sf),
        });
      }
    }
  }
  out.sort((a, b) => cmp(a.file, b.file) || cmp(a.name, b.name));
  return out;
}

// ---------- part 2 ----------
function mongooseBindings(sf) {
  const ns = new Set(), modelFns = new Set();
  for (const st of sf.statements) {
    if (ts.isImportDeclaration(st) && ts.isStringLiteral(st.moduleSpecifier) && st.moduleSpecifier.text === 'mongoose' && st.importClause && !st.importClause.isTypeOnly) {
      const c = st.importClause;
      if (c.name) ns.add(c.name.text);
      if (c.namedBindings && ts.isNamespaceImport(c.namedBindings)) ns.add(c.namedBindings.name.text);
      if (c.namedBindings && ts.isNamedImports(c.namedBindings)) for (const e of c.namedBindings.elements) {
        if (!e.isTypeOnly && (e.propertyName || e.name).text === 'model') modelFns.add(e.name.text);
      }
    }
    if (ts.isImportEqualsDeclaration(st) && ts.isExternalModuleReference(st.moduleReference) &&
      ts.isStringLiteral(st.moduleReference.expression) && st.moduleReference.expression.text === 'mongoose') ns.add(st.name.text);
  }
  return { ns, modelFns };
}
function definesModel(sf) {
  const { ns, modelFns } = mongooseBindings(sf);
  if (!ns.size && !modelFns.size) return false;
  let found = false;
  const visit = n => {
    if (found) return;
    if (ts.isCallExpression(n)) {
      const e = n.expression;
      if (ts.isPropertyAccessExpression(e) && e.name.text === 'model' && ts.isIdentifier(e.expression) && ns.has(e.expression.text)) { found = true; return; }
      if (ts.isIdentifier(e) && modelFns.has(e.text)) { found = true; return; }
    }
    ts.forEachChild(n, visit);
  };
  visit(sf);
  return found;
}
function constructsAny(sf, classNames) {
  let found = false;
  const visit = n => {
    if (found) return;
    if (ts.isNewExpression(n) && ts.isIdentifier(n.expression) && classNames.has(n.expression.text)) { found = true; return; }
    ts.forEachChild(n, visit);
  };
  visit(sf);
  return found;
}

function part2(files, cum, graph) {
  const classes = ((cum.repositories || {}).classes || []).map(c => ({ file: c.source, name: c.name }))
    .sort((a, b) => cmp(a.file, b.file) || cmp(a.name, b.name));
  const present = new Set([...files.keys()].map(srcRel));
  const missing = classes.filter(c => !present.has(c.file));
  if (missing.length) throw new Error('cum.json does not match this commit: repository file(s) not in tree: ' + missing.map(c => c.file).join(', '));
  const names = new Set(classes.map(c => c.name));
  const crootPaths = ((graph.composition_root || {}).paths || []).filter(p => typeof p === 'string');
  const croot = [];
  const models = [];
  const domRoot = (graph.domains || {}).root || 'src/domain/';
  for (const [p, text] of files) {
    const rel = srcRel(p);
    const inRoot = crootPaths.some(c => rel.startsWith(c));
    const sf = parse(p, text);
    if (inRoot && constructsAny(sf, names)) croot.push(rel);
    if (definesModel(sf)) {
      const folder = rel.startsWith(domRoot) ? rel.slice(domRoot.length).split('/')[0] : null;
      models.push({ folder, file: rel });
    }
  }
  croot.sort(cmp);
  models.sort((a, b) => cmp(a.folder === null ? '￿' : a.folder, b.folder === null ? '￿' : b.folder) || cmp(a.file, b.file));
  return { repositories: classes, compositionRoot: croot, compositionRootPaths: crootPaths, models, domainRoot: domRoot };
}

// ---------- render ----------
function render(fns, p2) {
  const L = [TEXT.title, '', TEXT.intro, '', TEXT.fnHead, '', TEXT.fnNote, ''];
  let cur = null;
  for (const f of fns) {
    if (f.file !== cur) { if (cur !== null) L.push(''); L.push('`' + f.file + '`'); cur = f.file; }
    for (const s of f.signatures) L.push('- `' + s + '`');
  }
  if (!fns.length) L.push(TEXT.none);
  L.push('', TEXT.repoHead, '', TEXT.repoNote, '');
  for (const c of p2.repositories) L.push('- `' + c.name + '` (`' + c.file + '`)');
  if (!p2.repositories.length) L.push(TEXT.none);
  L.push('', TEXT.crootHead, '', TEXT.crootNote, '');
  for (const f of p2.compositionRoot) L.push('- `' + f + '`');
  if (!p2.compositionRoot.length) L.push(TEXT.none);
  L.push('', TEXT.modelHead, '', TEXT.modelNote, '');
  let folder;
  for (const m of p2.models) {
    const label = m.folder === null ? TEXT.otherFolder : m.folder;
    if (label !== folder) { L.push('- ' + label + ':'); folder = label; }
    L.push('  - `' + m.file + '`');
  }
  if (!p2.models.length) L.push(TEXT.none);
  return L.join('\n') + '\n';
}

function generate({ gitDir, commit, cumPath }) {
  const full = git(gitDir, ['rev-parse', '--verify', commit + '^{commit}']).toString().trim();
  const cumBytes = fs.readFileSync(cumPath);
  const cum = JSON.parse(cumBytes.toString('utf8'));
  const graphBytes = fs.readFileSync(GRAPH);
  const graph = readGraph();
  checkSentenceScopes(graph, GRAPH);
  const files = readTree(gitDir, full);
  const fns = functionsOf(files);
  const p2 = part2(files, cum, graph);
  const md = render(fns, p2);
  const rec = {
    schema: SCHEMA,
    generatorSha256: sha(fs.readFileSync(__filename)),
    reuseLibSha256: sha(fs.readFileSync(path.join(EXP, 'v3-drafts', 'reuse', 'tools', 'reuse_lib.cjs'))),
    typescriptVersion: ts.version,
    commit: full,
    cumSha256: sha(cumBytes), cumSchemaVersion: cum.schemaVersion, cumCheckerSha256: cum.checkerSha256,
    graphSha256: sha(graphBytes),
    counts: { files: files.size, functions: fns.length, signatureLines: fns.reduce((s, f) => s + f.signatures.length, 0),
      repositories: p2.repositories.length, compositionRoot: p2.compositionRoot.length, modelFiles: p2.models.length,
      mdBytes: Buffer.byteLength(md), mdLines: md.split('\n').length - 1 },
    scope: 'RULES.md section 2 (v3-drafts/reuse/RULES.md) U, on the tree of commit',
    sentences: Object.values(TEXT),
    functions: fns,
    repositories: p2.repositories, compositionRootPaths: p2.compositionRootPaths, compositionRoot: p2.compositionRoot,
    domainRoot: p2.domainRoot, models: p2.models,
    mdSha256: sha(md),
  };
  return { md, rec };
}

function main() {
  const a = process.argv.slice(2);
  const opt = {};
  for (let i = 0; i < a.length; i += 2) {
    const k = a[i], v = a[i + 1];
    if (!k.startsWith('--') || v === undefined) throw new Error('usage: livepage.cjs --git-dir G --commit C --cum CUM [--out-md F] [--out-json F]');
    opt[k.slice(2)] = v;
  }
  if (!opt['git-dir'] || !opt.commit || !opt.cum) throw new Error('usage: livepage.cjs --git-dir G --commit C --cum CUM [--out-md F] [--out-json F]');
  const { md, rec } = generate({ gitDir: path.resolve(opt['git-dir']), commit: opt.commit, cumPath: path.resolve(opt.cum) });
  if (opt['out-md']) fs.writeFileSync(opt['out-md'], md); else process.stdout.write(md);
  if (opt['out-json']) fs.writeFileSync(opt['out-json'], JSON.stringify(rec, null, 1) + '\n');
}

module.exports = { generate, TEXT, TEXT_PATHS, checkSentenceScopes, readTree, functionsOf, SCHEMA };
if (require.main === module) main();
