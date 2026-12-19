// Checker v7, checklist 4.7 ⑥: per-arm feedback (review items 108, 117, 118, 120, 121). feedback.mjs (v6 arm B) is kept as is.
// Input: the analyze.mjs v7 report, SELECTION.json written by selector_v7.mjs, arm (A0 | A1 | A2), round (initial | repair).
// Output: {text, items, counts}. The halves come only from SELECTION.json; nothing here hashes or recomputes them.
//   A0: the checker contributes nothing, in any round (failed hidden-test names come from the pipeline).
//   A1: initial round = the rules page (render.mjs output, unchanged); repair rounds = nothing (no names, no rule ids,
//       no paths).
//   A2: initial round = nothing; repair rounds = naming only, never the rules page: layer rules, conventions, the
//       decision-point half and the block-table half. Each named line (review item 120):
//       id <TAB> one sentence quoting the rule <TAB> location.
//       - graph rule findings: id = rule id, sentence = first sentence of the graph rule statement, location = file:line -> target;
//       - decision points of the named half with D1, D2 or D3 fail: one line per failed check, id decision_point.Dk;
//       - block-table candidates of the named half: "This function should be split." only;
//       - repoReuse is descriptive only (review item 121): this module never reads it and never sends it to any arm;
//         the selector still records its halves in SELECTION.json.
//       - new-timer notices and main-cell same-kind conventions exactly as v6 arm B.
//       "No violations found." only when no item is sent. Never "check against ARCHITECTURE.md". Never the erosion
//       measure (guardReport throws on the key).
// Dedupe (definition section 3): key = source file + target class (report.compositionRootClassLevel).
//   - A composition_root row any of whose target classes is a held-out decision point is suppressed whole, at any site,
//     and counted in suppressedRuleFindingsHeldOut (switch suppressRuleFindingsOnHeldOutDecisionPoints, default on;
//     review items 118, 120). An import line naming two classes, one held out, is suppressed whole.
//     collateralSuppressedNonHeldOut (review item 123) counts, per snapshot, the target classes of suppressed rows that
//     are not held out and would otherwise have been sent: classes that are no decision point, and named decision
//     points without a D2 fail at the row's source (a named D2 fail at that source would have been merged anyway).
//     Only a number; no class, file or line of a suppressed row is written anywhere.
//   - Otherwise, target classes that are named decision points with a D2 fail at the row's source are merged into the
//     one decision-point item. A row whose classes are all merged is not sent (mergedRuleFindingsIntoDecisionPoints);
//     a row with a merged class and a class that is no decision point is sent as a plain rule row
//     (partiallyMergedRuleFindings).
//   - composition_root findings tied to no decision point are sent as rule rows.
// Usage: node feedback_v7.mjs REPORT SELECTION ARM ROUND [OUT_JSON]   (text to stdout; OUT_JSON gets {text, items, counts})
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {graph} from './graph.mjs';
import {guardReport} from './units_v7.mjs';

export const ARMS=['A0','A1','A2'],ROUNDS=['initial','repair'];
export const DEFAULT_SWITCHES={suppressRuleFindingsOnHeldOutDecisionPoints:true};
const sha=b=>crypto.createHash('sha256').update(b).digest('hex');
const wording=JSON.parse(fs.readFileSync(new URL('./feedback_conventions_wording.json',import.meta.url),'utf8'));
export const firstSentence=s=>{const t=String(s).trim();const m=t.match(/^.*?[.!?](?=\s|$)/s);return (m?m[0]:t).replace(/\s+/g,' ');};

// DRAFT wording (awaiting review). English, as v6 arm B. Each sentence quotes a rule; none says how to fix.
export const WORDING_V7={
 status:'checklist 4.7, review item 120 format; approved in review item 121',
 D1:'A new class that connects to repositories or services implements an interface declared in src/, and a repository implements an I...Repository interface.',
 D2:'A new class that connects to repositories or services is constructed with new only in the composition root, src/config/.',
 D3:'Classes that receive or hold a new class that connects to repositories or services declare one of its interfaces as the type, not the class itself.',
 block:'This function should be split.',
 none:'No violations found.'};

export function renderRulesPage(){
 const r=spawnSync(process.execPath,[fileURLToPath(new URL('./render.mjs',import.meta.url))],{encoding:'utf8',timeout:60000});
 if(r.status!==0)throw Error('render.mjs failed: '+r.stderr.slice(0,500));
 return r.stdout;
}

function lookup(selection){
 if(!selection||selection.schema!=='selection/1')throw Error('SELECTION: not a selection/1 file');
 const m={decisionPoint:new Map(),blockTable:new Map()};
 for(const h of ['named','heldOut']){
  for(const id of selection.decisionPoint[h])m.decisionPoint.set(id,h);
  for(const id of selection.blockTable[h])m.blockTable.set(id,h);
 }
 return m;
}

export function feedbackV7({report,selection,arm,round,switches={},reportSha256=null,rulesPage=null}){
 if(!ARMS.includes(arm))throw Error(`arm must be one of ${ARMS.join(', ')}`);
 if(!ROUNDS.includes(round))throw Error(`round must be one of ${ROUNDS.join(', ')}`);
 const sw={...DEFAULT_SWITCHES,...switches};
 const empty={text:'',items:[],counts:{items:0}};
 if(arm==='A0')return {...empty,note:'A0: the checker contributes nothing; failed hidden-test names come from the pipeline.'};
 if(arm==='A1'){
  if(round==='repair')return {...empty,note:'A1 repair: the checker contributes nothing.'};
  const page=rulesPage??renderRulesPage();
  return {text:page,items:[{kind:'rulesPage',sha256:sha(page)}],counts:{items:1},note:'A1 initial: the rules page (render.mjs).'};
 }
 if(round==='initial')return {...empty,note:'A2 initial: nothing; A2 is named only in repair rounds.'};
 // A2 repair.
 if(reportSha256&&selection?.report?.sha256&&reportSha256!==selection.report.sha256)throw Error('SELECTION was computed for another report');
 const r=guardReport(report),sel=lookup(selection);
 const points=r.decisionPoints?.points;if(!Array.isArray(points))throw Error('report has no decisionPoints.points');
 const crl=r.compositionRootClassLevel;if(!crl||!Array.isArray(crl.rows))throw Error('report has no compositionRootClassLevel (analyze.mjs before 4.7)');
 // Every listed item of the report must be in the selection; a missing one means the selection is stale.
 for(const p of points)if(!sel.decisionPoint.has(p.id))throw Error(`decision point ${p.id} not in SELECTION`);
 for(const c of r.blockTable.candidates)if(c.covered===true&&!sel.blockTable.has(c.id))throw Error(`block candidate ${c.id} not in SELECTION`);

 const counts={rule:0,notice:0,decisionPoint:0,blockTable:0,convention:0,
  mergedRuleFindingsIntoDecisionPoints:0,partiallyMergedRuleFindings:0,suppressedRuleFindingsHeldOut:0,
  heldOutDecisionPointsFailing:0,heldOutBlockCandidates:0,collateralSuppressedNonHeldOut:0};
 const items=[];
 const failing=p=>['D1','D2','D3'].filter(k=>p[k]?.verdict==='fail');
 const dpById=new Map(points.map(p=>[p.id,p]));
 const d2FailSources=p=>p.D2?.verdict==='fail'?new Set(p.D2.evidence.filter(s=>!s.inConfig).map(s=>s.source)):new Set();
 const merged=new Map(); // dp id -> composition_root rows merged into it
 const statement=new Map(graph.rules.map(x=>[x.id,firstSentence(x.statement)]));

 // 1. Graph rule findings.
 const ruleLines=[];
 const crByIndex=new Map(crl.rows.map(x=>[x.index,x]));
 r.findings.forEach((f,index)=>{
  if(!statement.has(f.rule))return;
  if(f.rule==='composition_root'){
   const row=crByIndex.get(index);if(!row)throw Error(`composition_root finding ${index} has no class-level row`);
   if(sw.suppressRuleFindingsOnHeldOutDecisionPoints&&row.classIds.some(cid=>dpById.has(cid)&&sel.decisionPoint.get(cid)==='heldOut')){
    counts.suppressedRuleFindingsHeldOut++;
    // review item 123: real violations dropped only because they share the row with a held-out class.
    counts.collateralSuppressedNonHeldOut+=row.classIds.filter(cid=>!(dpById.has(cid)&&sel.decisionPoint.get(cid)==='heldOut')
     &&!(dpById.has(cid)&&sel.decisionPoint.get(cid)==='named'&&d2FailSources(dpById.get(cid)).has(f.source))).length;
    return;}
   const mergeable=row.classIds.filter(cid=>dpById.has(cid)&&sel.decisionPoint.get(cid)==='named'&&d2FailSources(dpById.get(cid)).has(f.source));
   for(const cid of mergeable)(merged.get(cid)??merged.set(cid,[]).get(cid)).push({source:f.source,line:f.line,target:f.target,resolution:row.resolution});
   if(row.classIds.length&&mergeable.length===row.classIds.length){counts.mergedRuleFindingsIntoDecisionPoints++;return;}
   if(mergeable.length)counts.partiallyMergedRuleFindings++;
  }
  const text=`${f.rule}\t${statement.get(f.rule)}\t${f.source}:${f.line} -> ${f.target}`;
  ruleLines.push(text);items.push({kind:'rule',rule:f.rule,source:f.source,line:f.line,target:f.target,findingIndex:index,text});counts.rule++;
 });
 // 2. New-timer notices (v6 arm B, unchanged).
 const noticeLines=(r.measurements?.details?.newTimers||[]).map(t=>`notice:use_job_mechanism\t${t.source}\t${t.sites.map(s=>s.line).join(',')}\tnew timers: ${t.added}`);
 for(const text of noticeLines){items.push({kind:'notice',text});counts.notice++;}
 // 3. Decision points, named half, at least one check failed: one item, one line per failed check.
 const dpLines=[];
 for(const p of [...points].sort((a,b)=>a.id.localeCompare(b.id))){
  const fails=failing(p);if(!fails.length)continue;
  if(sel.decisionPoint.get(p.id)!=='named'){counts.heldOutDecisionPointsFailing++;continue;}
  const where=`${p.file}:${p.line} class ${p.class}`;
  const lines=fails.map(k=>{
   if(k==='D1')return `decision_point.D1\t${WORDING_V7.D1}\t${where}`;
   if(k==='D2')return `decision_point.D2\t${WORDING_V7.D2}\t${where}; new outside src/config/ at ${p.D2.evidence.filter(s=>!s.inConfig).map(s=>`${s.source}:${s.line}`).join(', ')}`;
   return `decision_point.D3\t${WORDING_V7.D3}\t${where}; held as the class at ${p.D3.evidence.filter(s=>s.via==='class').map(s=>`${s.file}:${s.line}`).join(', ')}`;
  });
  dpLines.push(...lines);items.push({kind:'decisionPoint',id:p.id,half:'named',checks:fails,mergedRuleFindings:merged.get(p.id)||[],text:lines.join('\n')});counts.decisionPoint++;
 }
 // 4. Block table, named half (covered candidates only; the selection already left out unprotected and null).
 const blockLines=[];
 for(const c of r.blockTable.candidates){
  const h=sel.blockTable.get(c.id);if(h===undefined)continue;
  if(h!=='named'){counts.heldOutBlockCandidates++;continue;}
  const text=`block_table\t${WORDING_V7.block}\t${c.file} ${c.name}`;
  blockLines.push(text);items.push({kind:'blockTable',id:c.id,half:'named',text});counts.blockTable++;
 }
 // 5. Main-cell same-kind conventions (v6 arm B, unchanged).
 const conv=(r.fileKindConventions?.violations||[]).filter(v=>v.small===false).map(v=>{
  const m=wording.messages[v.convention]?.en,k=wording.kinds[v.cell]?.en;
  if(!m||!k)throw Error(`no feedback wording for ${v.convention} / ${v.cell}`);
  return `${r.fileKindConventions.convention}\t${v.file}\t${v.line}\t${m.replaceAll('{kind}',k)}`;
 });
 for(const text of conv){items.push({kind:'convention',text});counts.convention++;}
 const lines=[...ruleLines,...noticeLines,...dpLines,...blockLines,...(conv.length?[wording.header.en,...conv]:[])];
 const text=items.length?lines.join('\n')+'\n':WORDING_V7.none+'\n';
 // Last guards: no held-out decision point, block candidate or g in an item; never point at ARCHITECTURE.md.
 if(items.some(it=>it.kind==='repoReuse'))throw Error('repoReuse is descriptive only (review item 121)');
 for(const it of items)if(it.id&&(sel.decisionPoint.get(it.id)==='heldOut'||sel.blockTable.get(it.id)==='heldOut'))throw Error(`held-out item ${it.id} reached the feedback`);
 if(/ARCHITECTURE\.md/i.test(text))throw Error('A2 feedback must not point at ARCHITECTURE.md');
 counts.items=items.length;
 return {text,items,counts,switches:sw,wordingStatus:WORDING_V7.status};
}

if(process.argv[1]&&path.resolve(process.argv[1])===fileURLToPath(import.meta.url)){
 const [reportPath,selPath,arm,round,outJson]=process.argv.slice(2);
 if(!reportPath||!selPath||!arm||!round)throw Error('Usage: node feedback_v7.mjs REPORT SELECTION ARM ROUND [OUT_JSON]');
 const reportBytes=fs.readFileSync(reportPath),selBytes=fs.readFileSync(selPath);
 const res=feedbackV7({report:JSON.parse(reportBytes.toString()),selection:JSON.parse(selBytes.toString()),arm,round,reportSha256:sha(reportBytes)});
 if(outJson){fs.mkdirSync(path.dirname(path.resolve(outJson)),{recursive:true});
  fs.writeFileSync(outJson,JSON.stringify({schema:'feedback-v7/1',arm,round,report:{path:path.resolve(reportPath),sha256:sha(reportBytes)},selection:{path:path.resolve(selPath),sha256:sha(selBytes)},
   feedbackV7Sha256:sha(fs.readFileSync(fileURLToPath(import.meta.url))),...res},null,1)+'\n');}
 process.stdout.write(res.text);
}
