// usage: node strip_implements.v1.mjs <worktree> <scan_full.json>
import fs from 'node:fs';
import path from 'node:path';
import {createRequire} from 'node:module';

const depRoot = '<EXPERIMENT_ROOT>/c1-preparation-2026-10-01/baseline/server';
const ts = createRequire(path.join(depRoot, 'package.json'))('typescript');
const [wt, scanFile] = process.argv.slice(2);
const scan = JSON.parse(fs.readFileSync(scanFile, 'utf8'));
const MAXCOL = 120;

const targets = new Map();
for (const x of scan.items) {
  if (x[0] !== 'vm.implements' || !x[4] || String(x[7] || '').startsWith('via')) continue;
  const [file, cls] = x[2].split('|');
  if (!targets.has(file)) targets.set(file, new Set());
  targets.get(file).add(cls);
}

function renderImport(sf, decl, keep) {
  const c = decl.importClause;
  const head = c.isTypeOnly ? 'import type ' : 'import ';
  const spec = decl.moduleSpecifier.getText(sf);
  const parts = keep.map(e => e.getText(sf));
  const def = c.name ? c.name.text : null;
  const one = head + (def ? def + ', ' : '') + '{ ' + parts.join(', ') + ' } from ' + spec + ';';
  if (one.length <= MAXCOL) return one;
  return head + (def ? def + ', ' : '') + '{\n' + parts.map(p => '    ' + p + ',\n').join('') + '} from ' + spec + ';';
}

const report = [];
for (const [file, classes] of targets) {
  const fp = path.join(wt, file);
  let text = fs.readFileSync(fp, 'utf8');
  const kind = file.endsWith('.tsx') ? ts.ScriptKind.TSX : ts.ScriptKind.TS;
  let sf = ts.createSourceFile(file, text, ts.ScriptTarget.Latest, true, kind);
  const edits = [];
  const removedNames = new Set();
  const visit = n => {
    if ((ts.isClassDeclaration(n) || ts.isClassExpression(n)) && n.name && classes.has(n.name.text)) {
      const h = (n.heritageClauses || []).find(h => h.token === ts.SyntaxKind.ImplementsKeyword);
      if (h) {
        for (const t of h.types) { let e = t.expression; while (ts.isPropertyAccessExpression(e)) e = e.expression; removedNames.add(e.getText(sf)); }
        const ext = (n.heritageClauses || []).find(x => x.token === ts.SyntaxKind.ExtendsKeyword);
        const braceIdx = text.indexOf('{', h.end);
        const headStart = n.getStart(sf);
        const before = text.slice(headStart, ext ? ext.end : n.name.end);
        const oneLine = before.replace(/\s*\n\s*/g, ' ').replace(/<\s+/g, '<').replace(/,\s*>/g, '>') + ' {';
        const lineStart = text.lastIndexOf('\n', headStart) + 1;
        const indent = text.slice(lineStart, headStart);
        if ((indent + oneLine).length <= MAXCOL) edits.push([headStart, braceIdx + 1, oneLine]);
        else
          edits.push([ext ? ext.end : n.name.end, braceIdx + 1, ' {']);
        report.push({file, cls: n.name.text, removed: h.types.map(t => t.getText(sf))});
      }
    }
    ts.forEachChild(n, visit);
  };
  visit(sf);
  edits.sort((a, b) => b[0] - a[0]);
  for (const [s, e, r] of edits) text = text.slice(0, s) + r + text.slice(e);
  sf = ts.createSourceFile(file, text, ts.ScriptTarget.Latest, true, kind);
  const used = new Set();
  const walk = n => {
    if (ts.isImportDeclaration(n)) return;
    if (ts.isIdentifier(n)) used.add(n.text);
    ts.forEachChild(n, walk);
  };
  walk(sf);
  const iedits = [];
  for (const st of sf.statements) {
    if (!ts.isImportDeclaration(st) || !st.importClause || !st.importClause.namedBindings || !ts.isNamedImports(st.importClause.namedBindings)) continue;
    const els = st.importClause.namedBindings.elements;
    const drop = els.filter(e => removedNames.has(e.name.text) && !used.has(e.name.text));
    if (!drop.length) continue;
    const keep = els.filter(e => !drop.includes(e));
    let end = st.end;
    if (!keep.length && !st.importClause.name) { if (text[end] === '\n') end++; iedits.push([st.getStart(sf), end, '']); }
    else iedits.push([st.getStart(sf), st.end, renderImport(sf, st, keep)]);
    report.push({file, droppedImports: drop.map(e => e.getText(sf))});
  }
  iedits.sort((a, b) => b[0] - a[0]);
  for (const [s, e, r] of iedits) text = text.slice(0, s) + r + text.slice(e);
  fs.writeFileSync(fp, text);
}
process.stdout.write(JSON.stringify({files: targets.size, classes: [...targets.values()].reduce((a, s) => a + s.size, 0), report}, null, 1) + '\n');
