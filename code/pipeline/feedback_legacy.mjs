// present (N)") of the v2 arm-B feedback, without the v1 graph.
// v2 printed it from v2/checker/feedback.mjs, which loads the v1 graph module (../../checker/graph.mjs ->
// EXP/graph/graph.yaml). The formal pipeline must not read the old graph (review ruling 24.3), and checker-v6/
// feedback.mjs (frozen) has no --cum option. So the workflow prints the checker-v6 feedback unchanged and appends
// this section after it. Text and selection are copied from v2/checker/feedback.mjs (lines 32-42, sha256
// recorded in FORMAL_PIPELINE_CHANGES.json); the only difference is where the rule ids come from: the graph module
// given with --graph-module (the workflow passes checker-v6/graph.mjs, so graph-v6).
// Usage: node feedback_legacy.mjs --graph-module <graph.mjs> <step.json> <cum.json>
// Output: exactly the bytes v2 appended after the v1 lines (starts with a blank line).
import fs from 'node:fs';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
const args=process.argv.slice(2);
const gm=args.indexOf('--graph-module');
if(gm<0||!args[gm+1])throw Error('usage: feedback_legacy.mjs --graph-module <graph.mjs> <step.json> <cum.json>');
const rest=args.filter((_,i)=>i!==gm&&i!==gm+1);
if(rest.length!==2)throw Error('usage: feedback_legacy.mjs --graph-module <graph.mjs> <step.json> <cum.json>');
const {graph}=await import(pathToFileURL(path.resolve(args[gm+1])).href);
const report=JSON.parse(fs.readFileSync(rest[0],'utf8'));
const cum=JSON.parse(fs.readFileSync(rest[1],'utf8'));
const allowed=new Set(graph.rules.map(r=>r.id));
const rows=report.findings.filter(x=>allowed.has(x.rule));
const line=x=>`${x.rule}\t${x.source}\t${x.line}\t${x.target}`;
const key=x=>[x.rule,x.source,x.line,x.target].join('\u0000');
const stepKeys=new Set(rows.map(key));
const legacy=cum.findings.filter(x=>allowed.has(x.rule)&&!stepKeys.has(key(x)));
// wording: review 2026-10-26 pipeline-v2 3 (English, no experiment information), as in v2/checker/feedback.mjs
process.stdout.write(`\nEarlier steps: violations still present (${legacy.length})\n`+
  'For information only. This step\'s stop rule counts new violations only.\n'+
  (legacy.length?legacy.map(line).join('\n')+'\n':''));
