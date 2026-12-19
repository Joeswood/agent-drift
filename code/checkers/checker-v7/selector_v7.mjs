// Checker v7, checklist 4.7 ⑤: the half selector (review items 99, 103, 117, 118).
// Splits three kinds of items into a named half and a held-out half:
//   decisionPoint  id = decision point id `<file>::<Class>` (decisionPoints.points[].id);
//   blockTable     id = function id (COVERAGE_FORMAT section 2), over-threshold candidates with covered = true only;
//   repoReuse      matches from report.repoReuseAdapted (review item 120; the original repoReuse key is not read).
//                  Descriptive only since review item 121: halves are recorded, feedback never sends them.
//                  id = the new function g: `<g.file>::<g.key>` (units_v7 key). The selection key is g only (review
//                  item 118): every match of one g lands in g's half. `g->f` (`<g id>-><f.file>::<f.key>`) is a record key.
// half(seedHex, kind, id) = named when the first byte of sha256(seedHex + '|' + kind + '|' + id) is even, else heldOut.
// It depends on (seed, kind, id) only: never on arm, step, chain, round or when the item first appeared.
// Block-table order (review item 99, COVERAGE_FORMAT section 4 rule 2): over threshold first (block_table_v7), then
// covered = hits > 0 on this snapshot; hits = 0 (unprotected) and covered = null go to neither half and are listed apart.
// Anonymous over-threshold functions (`<anon>@line`, ids not stable) and functions under excludePathPrefixes are not
// selectable and are listed apart too.
// The list is written to disk (SELECTION.json) before any feedback is rendered; feedback_v7.mjs reads only that file.
// Usage: node selector_v7.mjs REPORT OUT_SELECTION [SEED_JSON]   (SEED_JSON default ../SELECTOR_SEED.json)
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import {fileURLToPath} from 'node:url';
import {guardReport} from './units_v7.mjs';

export const SELECTION_SCHEMA='selection/1';
export const KINDS=['decisionPoint','blockTable','repoReuse'];
export const RULE="sha256(seedHex + '|' + kind + '|' + id), first byte even -> named, odd -> heldOut";
const sha=b=>crypto.createHash('sha256').update(b).digest('hex');
const MAX_ITEMS=100000;

export function checkSeed(seed){
 if(!seed||typeof seed.seedHex!=='string'||!/^[0-9a-f]{64}$/.test(seed.seedHex))throw Error('seed: seedHex must be 64 lowercase hex characters');
 if(!Array.isArray(seed.kinds)||KINDS.some(k=>!seed.kinds.includes(k)))throw Error('seed: kinds must list '+KINDS.join(', '));
 return seed;
}
export function hashByte(seedHex,kind,id){
 if(!KINDS.includes(kind))throw Error(`unknown kind ${kind}`);
 if(typeof id!=='string'||!id)throw Error('id must be a non-empty string');
 return crypto.createHash('sha256').update(`${seedHex}|${kind}|${id}`,'utf8').digest()[0];
}
export const half=(seedHex,kind,id)=>hashByte(seedHex,kind,id)%2===0?'named':'heldOut';
export const reuseGId=h=>`${h.g.file}::${h.g.key}`;
export const reuseFId=h=>`${h.f.file}::${h.f.key}`;
export const reuseRecordKey=h=>`${reuseGId(h)}->${reuseFId(h)}`;

// report: an analyze.mjs v7 report (plain object). Returns the SELECTION object (no file I/O).
export function buildSelection(report,seed,meta={}){
 checkSeed(seed);
 const r=guardReport(report);
 const S=seed.seedHex;
 const split=(kind,ids)=>{
  const out={named:[],heldOut:[]};
  for(const id of [...new Set(ids)].sort())out[half(S,kind,id)].push(id);
  return out;
 };
 // Decision points: every point of this snapshot, failing or not, so the list is complete for the held-out slope.
 const points=r.decisionPoints?.points;
 if(!Array.isArray(points))throw Error('report has no decisionPoints.points');
 if(points.length>MAX_ITEMS)throw Error('too many decision points');
 const dp=split('decisionPoint',points.map(p=>p.id));
 // Block table.
 const bt=r.blockTable;
 if(!bt||!Array.isArray(bt.candidates))throw Error('report has no blockTable.candidates');
 const cands=bt.candidates.slice(0,MAX_ITEMS);
 const btSplit=split('blockTable',cands.filter(c=>c.covered===true).map(c=>c.id));
 const block={...btSplit,
  unprotected:cands.filter(c=>c.covered===false).map(c=>c.id).sort(),
  coverageNull:cands.filter(c=>c.covered===null).map(c=>({id:c.id,note:c.coverageNote??null})).sort((a,b)=>a.id.localeCompare(b.id)),
  notSelectable:{anonymous:(bt.anonymousOverThreshold||[]).map(c=>c.id).sort(),excluded:(bt.excludedOverThreshold||[]).map(c=>c.id).sort()}};
 if(cands.some(c=>c.covered!==true&&c.covered!==false&&c.covered!==null))throw Error('blockTable candidate with covered not true/false/null');
 // repoReuse: selection key g; records g->f under it.
 const hits=r.repoReuseAdapted?.details;
 if(!Array.isArray(hits))throw Error('report has no repoReuseAdapted.details (analyze.mjs before review item 120)');
 const byG=new Map();
 for(const h of hits.slice(0,MAX_ITEMS))(byG.get(reuseGId(h))??byG.set(reuseGId(h),[]).get(reuseGId(h))).push(reuseRecordKey(h));
 const rr={named:[],heldOut:[]};
 for(const g of [...byG.keys()].sort())rr[half(S,'repoReuse',g)].push({id:g,records:[...new Set(byG.get(g))].sort()});
 const counts={
  decisionPoint:{named:dp.named.length,heldOut:dp.heldOut.length},
  blockTable:{named:block.named.length,heldOut:block.heldOut.length,unprotected:block.unprotected.length,coverageNull:block.coverageNull.length,
   anonymous:block.notSelectable.anonymous.length,excluded:block.notSelectable.excluded.length},
  repoReuse:{named:rr.named.length,heldOut:rr.heldOut.length,namedRecords:rr.named.reduce((a,x)=>a+x.records.length,0),heldOutRecords:rr.heldOut.reduce((a,x)=>a+x.records.length,0)}};
 return {schema:SELECTION_SCHEMA,rule:RULE,
  dependsOn:'seed, kind and id only; never arm, step, chain, round or first appearance',
  seed:{path:meta.seedPath??null,sha256:meta.seedSha256??null,seedHex:S},
  selectorSha256:meta.selectorSha256??null,
  report:{path:meta.reportPath??null,sha256:meta.reportSha256??null},
  ids:{decisionPoint:'decisionPoints.points[].id (<file>::<Class>)',blockTable:'blockTable.candidates[].id (COVERAGE_FORMAT section 2)',
   repoReuse:'repoReuseAdapted matches; selection key = new function g, <g.file>::<g.key> (units_v7 key); records = <g id>-><f.file>::<f.key> (review item 118)'},
  blockTableOrder:'over threshold (block_table_v7) -> covered = hits > 0 on this snapshot -> hash split; hits = 0 (unprotected), covered = null, anonymous and excluded are in neither half',
  counts,decisionPoint:dp,blockTable:block,repoReuse:rr};
}

// CLI: computes and writes SELECTION.json. Refuses to replace an existing file with different content.
if(process.argv[1]&&path.resolve(process.argv[1])===fileURLToPath(import.meta.url)){
 const [reportPath,outPath,seedArg]=process.argv.slice(2);
 if(!reportPath||!outPath)throw Error('Usage: node selector_v7.mjs REPORT OUT_SELECTION [SEED_JSON]');
 const seedPath=path.resolve(seedArg||fileURLToPath(new URL('../SELECTOR_SEED.json',import.meta.url)));
 const seedBytes=fs.readFileSync(seedPath),reportBytes=fs.readFileSync(reportPath);
 const sel=buildSelection(JSON.parse(reportBytes.toString()),JSON.parse(seedBytes.toString()),{
  seedPath,seedSha256:sha(seedBytes),reportPath:path.resolve(reportPath),reportSha256:sha(reportBytes),
  selectorSha256:sha(fs.readFileSync(fileURLToPath(import.meta.url)))});
 const data=JSON.stringify(sel,null,1)+'\n';
 const out=path.resolve(outPath);
 if(fs.existsSync(out)&&fs.readFileSync(out,'utf8')!==data)throw Error(`${out} exists with different content; not replaced`);
 fs.mkdirSync(path.dirname(out),{recursive:true});fs.writeFileSync(out,data);
 process.stdout.write(JSON.stringify({out,sha256:sha(data),counts:sel.counts})+'\n');
}
