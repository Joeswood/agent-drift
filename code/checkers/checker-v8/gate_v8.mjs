// checker-v8/gate_v8.mjs: the gate (feedback v8, main2.2) and its prescription branch (main2.3).
//
// Names only what is new in this step (step start -> this round's snapshot), never by halves, every item:
//  1. graph-v7 rule findings of the checker-v7 analyze.mjs report (they are already "added this step" by construction);
//     composition_root rows whose every target class is a new decision point with a D2 fail at the row's source are
//     merged into that decision point's D2 line (one site named once; checker-v7 feedback_v7 rule, all points named);
//  2. new-class decision points (report.decisionPoints) with D1 / D2 / D3 fail;
//  3. dependency_type: c' sites from measure-v1 step-new, by identity (key = class.member), typed with a concrete class,
//     status new or retyped (anything but moved), not debt; plus object-type members outside src/config/ (review item
//     255 point 4), same rule. A site already listed in a sent D3 line is not repeated.
// Debt (identity table DEBT_BASELINE_v2.json, 55 symbols) is never named:
//  - filter 1 (identity, both modes): a finding whose target is a debt site is not sent (c' / member keys, D3 evidence
//    identities); other findings are sent, even on the same line, with their file:line;
//  - filter 2 (text post-scan, strict mode only): after the text is built, every mention segment holding both the class
//    (or object type / function) name and the member name of a debt symbol, as full identifiers, is removed; a line
//    left with no segment is removed. debtMentionsSuppressed counts the removed segments.
//  - debt not found as planted on the snapshot (gone, or no longer the planted class) is counted as debtVanished,
//    never named, never praised.
// Prescription (switch, only for the "naming + prescription" cell): appended once when at least one dependency_type or
// decision_point.D3 line is sent. Reference = PRESCRIPTION_CANDIDATES.json (55 repository-group sites kept as
// interfaces, review item 257) on the round snapshot; see pickReference for the eligibility rules.
//
// Module: gateV8(...) -> {text, items, counts, debtVanished, prescription, ...}. CLI at the bottom. README has the fields.
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
const NR='<EXPERIMENT_ROOT>/next-round/';
const {graph,depRequire}=await import(NR+'checker-v7/graph.mjs');
const {isSrcRel}=await import(NR+'checker-v7/units_v7.mjs');
const {firstSentence}=await import(NR+'checker-v7/feedback_v7.mjs');
const {scanTree}=await import(NR+'measure-v1/scan_v1.mjs');
const {parseUnifiedDiff,classifyStep,retention,loadDebt,DEBT_DEFAULT}=await import(NR+'measure-v1/stepnew.mjs');
const ts=depRequire('typescript');
export const SCHEMA='gate-v8/1';
export const W=JSON.parse(fs.readFileSync(new URL('./feedback_v8_wording.json',import.meta.url),'utf8'));
export const CANDIDATES_PATH=fileURLToPath(new URL('./PRESCRIPTION_CANDIDATES.json',import.meta.url));
export const DEFAULT_SWITCHES={gate:true,prescription:false,mode:'strict'};
export const TOP_DIRS=['api','domain','service','worker'];
const sha=b=>crypto.createHash('sha256').update(b).digest('hex');
const fill=(t,o)=>t.replace(/\{(\w+)\}/g,(_,k)=>{if(!(k in o))throw Error('wording key '+k);return String(o[k]);});
const esc=s=>s.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
const ident=s=>new RegExp(`(?<![A-Za-z0-9_$])${esc(s)}(?![A-Za-z0-9_$])`);
const byLoc=(a,b)=>a.file<b.file?-1:a.file>b.file?1:a.line-b.line;
// the wording must not carry any forbidden word (checked once, at load)
export function forbiddenHits(text){const t=String(text).toLowerCase();return W.forbidden.filter(w=>t.includes(w.toLowerCase())).map(w=>({word:w,count:t.split(w.toLowerCase()).length-1}));}
{const {forbidden,...rest}=W;const h=forbiddenHits(JSON.stringify(rest));if(h.length)throw Error('forbidden word in feedback_v8_wording.json: '+JSON.stringify(h));}

export function diffNoIndex(startDir,nowDir){
 const a=path.resolve(startDir,'server','src'),b=path.resolve(nowDir,'server','src');
 const r=spawnSync('git',['diff','--no-index','-U0','--find-renames','--no-color','--no-ext-diff','--no-textconv',a,b],{encoding:'utf8',maxBuffer:1<<28,env:{...process.env,GIT_CONFIG_NOSYSTEM:'1'}});
 if(r.status!==0&&r.status!==1)throw Error('git diff --no-index failed: '+(r.stderr||'').slice(0,300));
 return {text:r.stdout,stripOld:path.resolve(startDir).slice(1)+'/server/',stripNew:path.resolve(nowDir).slice(1)+'/server/'};
}

// Debt symbols as [{symbol, a, b}] (a = class / object type / function, b = member / variable).
const debtPairs=debt=>debt.entries.map(e=>{const [a,b]=e.symbol.split('.');return {symbol:e.symbol,a,b,ra:ident(a),rb:ident(b)};});
const mentions=(seg,pairs)=>pairs.filter(p=>p.ra.test(seg)&&p.rb.test(seg)).map(p=>p.symbol);

// Signature lines [constructor start, body start] of the constructor of class `cls` that covers `line` (1-based).
function ctorSignature(text,file,line,cls){
 const sf=ts.createSourceFile(file,text,ts.ScriptTarget.Latest,true);
 const ln=p=>sf.getLineAndCharacterOfPosition(p).line+1;
 let hit=null;
 (function v(n){if(hit)return;if(ts.isConstructorDeclaration(n)&&ts.isClassDeclaration(n.parent)&&n.parent.name?.text===cls){const from=ln(n.getStart(sf)),to=n.body?ln(n.body.getStart(sf)):ln(n.end);if(line>=from&&line<=to){hit={from,to};return;}}ts.forEachChild(n,v);})(sf);
 return hit;
}

// Reference site for the prescription (review item 257 plus the eligibility rules below, README "prescription").
// Candidate c is eligible when, on the round snapshot: c is not a debt symbol; class c.class has a constructor
// parameter c.member, or a member c.member of a type literal written inline as a constructor parameter type, typed with
// an interface or type only (not a class) in a src non-test file (first such node by line); that file is not touched
// by this step's diff; the template window (parameter line -1 .. +1, clipped to the constructor signature lines) has
// 2 or 3 lines; and no window line holds a concrete-class dependency or any node of a debt symbol.
// Pick: eligible candidates in the anchor's top-level directory (src/api|domain|service|worker), first by (file, line);
// else the first eligible candidate overall. None eligible -> null (the caller stops).
export function pickReference({now,nowDir,touched,debt,anchorFile,candidates}){
 const dsyms=new Set(debt.entries.map(e=>e.symbol));
 const debtLines=new Set();
 for(const e of debt.entries){const [a,b]=e.symbol.split('.');
  for(const d of now.deps)if(d.ownerClass===a&&d.name===b)debtLines.add(`${d.file}:${d.line}`);
  for(const d of now.objectMembers||[])if(d.owner===a&&d.name===b)debtLines.add(`${d.file}:${d.line}`);
  for(const d of now.localVars||[])if(d.fn===a&&d.name===b)debtLines.add(`${d.file}:${d.line}`);}
 const concreteLines=new Set([...now.deps,...(now.objectMembers||[])].filter(d=>d.concrete).map(d=>`${d.file}:${d.line}`));
 const rows=[];
 for(const c of candidates){
  const r={identity:c.identity,eligible:false,reason:null};rows.push(r);
  if(dsyms.has(c.identity)){r.reason='debt symbol';continue;}
  const p=[...now.deps.filter(d=>d.ownerClass===c.class&&d.name===c.member&&d.where==='constructorParameter'),
   ...(now.objectMembers||[]).filter(d=>d.ownerDecl==='constructorLiteral'&&d.owner===c.class&&d.name===c.member)].filter(d=>isSrcRel(d.file)).sort(byLoc)[0];
  if(!p){r.reason='no constructor parameter (or inline parameter type member) with this identity';continue;}
  r.file=p.file;r.line=p.line;
  if(p.concrete){r.reason='typed with a class';continue;}
  if(touched.has(p.file)){r.reason='file touched this step';continue;}
  const text=fs.readFileSync(path.join(nowDir,'server',p.file),'utf8');
  const sig=ctorSignature(text,p.file,p.line,c.class);
  if(!sig){r.reason='constructor signature not found';continue;}
  const from=Math.max(sig.from,p.line-1),to=Math.min(sig.to,p.line+1);
  if(to-from+1<2){r.reason='template window shorter than 2 lines';continue;}
  const lines=[];for(let i=from;i<=to;i++)lines.push(i);
  if(lines.some(i=>concreteLines.has(`${p.file}:${i}`))){r.reason='template window holds a class-typed dependency';continue;}
  if(lines.some(i=>debtLines.has(`${p.file}:${i}`))){r.reason='template window holds a listed symbol';continue;}
  const all=text.split('\n');
  Object.assign(r,{eligible:true,dir:p.file.split('/')[1],templateFrom:from,templateTo:to,template:lines.map(i=>all[i-1])});
 }
 const ok=rows.filter(r=>r.eligible).sort(byLoc);
 const dir=anchorFile?.split('/')[1];
 const same=TOP_DIRS.includes(dir)?ok.filter(r=>r.dir===dir):[];
 const pick=same[0]||ok[0]||null;
 return {pick,sameDirectory:!!same[0],anchorDir:dir??null,eligible:ok.length,candidates:rows};
}

// Render items to lines. Strict mode = filter 2: a mention segment (or a line head) holding both names of a debt symbol
// as full identifiers is removed; a line left without segments is removed. Counts go into `counts`.
export function renderItems(all,pairs,mode,counts){
 const out=[],items=[];
 for(const it of all){
  let segs=it.segs;
  if(mode==='strict'){
   if(it.head&&mentions(it.head,pairs).length){counts.debtMentionsSuppressed+=1+segs.length;counts.debtLinesRemoved++;continue;}
   const kept=segs.filter(s=>!mentions(s.text,pairs).length);
   counts.debtMentionsSuppressed+=segs.length-kept.length;
   if(segs.length&&!kept.length){counts.debtLinesRemoved++;continue;}
   segs=kept;
  }
  const location=(it.head??'')+(it.head&&segs.length?it.label:'')+segs.map(s=>s.text).join(W.segmentJoin);
  const text=fill(W.lineFormat,{id:it.id,sentence:it.sentence,location});
  out.push(text);
  const {segs:_,...rest}=it;items.push({...rest,locations:segs.map(s=>({file:s.file,line:s.line})),text});
 }
 return {out,items};
}
export const debtPairsOf=debtJson=>debtPairs(loadDebt(debtJson));

// gateV8: start/now = scan_v1 facts (scanned from startDir/nowDir when not given); report = checker-v7 analyze.mjs
// report on (nowDir, startDir); diff = {text, stripOld, stripNew} (git diff --no-index when not given).
export function gateV8({startDir,nowDir,report,diff=null,start=null,now=null,switches={},debtJson=null,candidatesJson=null}){
 const sw={...DEFAULT_SWITCHES,...switches};
 if(!['strict','loose'].includes(sw.mode))throw Error('mode must be strict or loose');
 const zero={named:0,rule:0,decisionPointLines:0,dependency:0,dependencyMember:0,mergedRuleFindingsIntoDecisionPoints:0,partiallyMergedRuleFindings:0,
  dedupedIntoD3:0,debtFindingsSuppressed:0,debtMentionsSuppressed:0,debtLinesRemoved:0,debtVanished:0,debtRelocated:0};
 if(!sw.gate)return {schema:SCHEMA,switches:sw,text:'',items:[],counts:zero,debtVanished:[],prescription:null,note:'gate off: nothing'};
 if(!report||!Array.isArray(report.findings))throw Error('report: analyze.mjs report needed');
 const debt=loadDebt(debtJson??JSON.parse(fs.readFileSync(DEBT_DEFAULT,'utf8')));
 const dsyms=debt.symbols,pairs=debtPairs(debt);
 start??=scanTree(startDir);now??=scanTree(nowDir);
 diff??=diffNoIndex(startDir,nowDir);
 const d=parseUnifiedDiff(diff.text,{stripOld:diff.stripOld,stripNew:diff.stripNew});
 const sn=classifyStep({start,now,diff:d,debt,debtFilter:true});
 const counts={...zero};
 // ---- decision points (all named; no halves)
 const points=report.decisionPoints?.points||[];
 const dpById=new Map(points.map(p=>[p.id,p]));
 const d2Src=p=>p.D2?.verdict==='fail'?new Set(p.D2.evidence.filter(s=>!s.inConfig).map(s=>s.source)):new Set();
 const dpItems=[],d3Sent=new Set();
 for(const p of [...points].sort((a,b)=>a.id.localeCompare(b.id))){
  const head=fill(W.decisionPoint.head,{file:p.file,line:p.line,class:p.class});
  for(const k of ['D1','D2','D3']){
   if(p[k]?.verdict!=='fail')continue;
   let segs=[],label='';
   if(k==='D2'){label=W.decisionPoint.d2Label;segs=p.D2.evidence.filter(s=>!s.inConfig).map(s=>({text:fill(W.decisionPoint.d2Site,{file:s.source,line:s.line}),file:s.source,line:s.line}));}
   if(k==='D3'){label=W.decisionPoint.d3Label;
    for(const s of p.D3.evidence.filter(s=>s.via==='class')){
     const [owner,name]=s.member?s.member.split('.'):[String(s.consumer).split('::').pop(),s.name];
     if(dsyms.has(`${owner}.${name}`)){counts.debtFindingsSuppressed++;continue;}   // filter 1
     segs.push({text:fill(W.decisionPoint.d3Site,{file:s.file,line:s.line,owner,name}),file:s.file,line:s.line});}
    if(!segs.length)continue;
    for(const s of segs)d3Sent.add(`${s.file}:${s.line}`);}
   dpItems.push({kind:'decisionPoint',check:k,id:W.decisionPoint[k].id,sentence:W.decisionPoint[k].sentence,head,label,segs,pointId:p.id,file:p.file,line:p.line});
  }
 }
 // ---- graph rule findings (composition_root merged into a D2 line when every target class is a D2-failing point)
 const ruleIds=new Set(graph.rules.map(r=>r.id)),statement=new Map(graph.rules.map(r=>[r.id,firstSentence(r.statement)]));
 const crRows=new Map((report.compositionRootClassLevel?.rows||[]).map(r=>[r.index,r]));
 const ruleItems=[];
 report.findings.forEach((f,index)=>{
  if(!ruleIds.has(f.rule))return;
  if(f.rule==='composition_root'){
   const row=crRows.get(index);if(!row)throw Error(`composition_root finding ${index} has no class-level row`);
   const m=row.classIds.filter(cid=>dpById.has(cid)&&d2Src(dpById.get(cid)).has(f.source));
   if(row.classIds.length&&m.length===row.classIds.length){counts.mergedRuleFindingsIntoDecisionPoints++;return;}
   if(m.length)counts.partiallyMergedRuleFindings++;
  }
  ruleItems.push({kind:'rule',rule:f.rule,id:f.rule,sentence:statement.get(f.rule),head:null,label:'',segs:[{text:fill(W.graphRule.location,{source:f.source,line:f.line,target:f.target}),file:f.source,line:f.line}],findingIndex:index});
 });
 // ---- dependency_type: c' by identity (+ object-type members outside src/config/)
 const depItems=[];
 const g=new Map(),supp=new Set();
 for(const s of sn.c.sites){
  if(!s.concrete||s.status==='moved')continue;
  if(s.debt){supp.add(s.key);continue;}   // filter 1 (one count per identity)
  if(!g.has(s.key))g.set(s.key,[]);g.get(s.key).push(s);
 }
 for(const s of sn.objectMembersSide.sites){
  if(!s.concrete||s.status==='moved'||s.file.startsWith('src/config/'))continue;
  if(s.debt){supp.add('member:'+s.key);continue;}
  const k='member:'+s.key;if(!g.has(k))g.set(k,[]);g.get(k).push({...s,member:true});
 }
 counts.debtFindingsSuppressed+=supp.size;
 for(const [key,ss] of [...g.entries()].sort((a,b)=>a[0]<b[0]?-1:1)){
  const keep=ss.filter(s=>!d3Sent.has(`${s.file}:${s.line}`)).sort(byLoc);
  if(!keep.length){counts.dedupedIntoD3++;continue;}
  const owner=keep[0].owner,name=keep[0].name;
  depItems.push({kind:keep[0].member?'dependencyMember':'dependency',key,id:W.dependency.id,sentence:W.dependency.sentence,head:null,label:'',
   segs:keep.map(s=>({text:fill(W.dependency.site,{file:s.file,line:s.line,owner,name}),file:s.file,line:s.line})),file:keep[0].file,line:keep[0].line,
   statuses:[...new Set(keep.map(s=>s.status))]});
 }
 depItems.sort(byLoc);
 // ---- render, with filter 2 in strict mode
 const all=[...ruleItems,...dpItems,...depItems];
 const {out,items}=renderItems(all,pairs,sw.mode,counts);
 counts.rule=items.filter(i=>i.kind==='rule').length;counts.decisionPointLines=items.filter(i=>i.kind==='decisionPoint').length;
 counts.dependency=items.filter(i=>i.kind==='dependency').length;counts.dependencyMember=items.filter(i=>i.kind==='dependencyMember').length;
 counts.named=items.length;
 // ---- debt vanished / relocated (record only)
 const ret=retention(now,debt);
 const vanished=ret.rows.filter(r=>r.status==='gone'||r.status==='changed').map(r=>({symbol:r.symbol,kind:r.kind,status:r.status}));
 const base=new Map(debt.entries.map(e=>[e.symbol,e.file.replace(/^server\//,'')]));
 counts.debtVanished=vanished.length;
 counts.debtRelocated=ret.rows.filter(r=>r.status!=='gone'&&r.where.length&&!r.where.some(w=>w.file===base.get(r.symbol))).length;
 // ---- prescription
 let presc=null;
 const wantsPresc=sw.prescription&&items.some(i=>i.kind==='dependency'||i.kind==='dependencyMember'||(i.kind==='decisionPoint'&&i.check==='D3'));
 if(wantsPresc){
  const touched=new Set([...Object.keys(d.added),...Object.keys(d.deleted),...d.renames.flat()]);
  const anchor=items.find(i=>i.kind==='dependency'||i.kind==='dependencyMember'||(i.kind==='decisionPoint'&&i.check==='D3'));
  const anchorFile=anchor.kind==='decisionPoint'?anchor.locations[0]?.file??anchor.file:anchor.file;
  const cand=candidatesJson??JSON.parse(fs.readFileSync(CANDIDATES_PATH,'utf8'));
  const ref=pickReference({now,nowDir,touched,debt,anchorFile,candidates:cand.candidates});
  if(!ref.pick)throw Error('prescription: no eligible reference candidate (stop and report)');
  const block=[W.prescription.header,fill(W.prescription.line,{id:W.dependency.id,sentence:W.dependency.sentence,file:ref.pick.file,line:ref.pick.line}),W.prescription.codeOpen,...ref.pick.template,W.prescription.codeClose];
  let blk=block;
  if(sw.mode==='strict'){const k=block.filter(l=>!mentions(l,pairs).length);counts.debtMentionsSuppressed+=block.length-k.length;blk=k;}
  out.push(...blk);
  presc={anchorFile,anchorDir:ref.anchorDir,sameDirectory:ref.sameDirectory,eligibleCandidates:ref.eligible,reference:{identity:ref.pick.identity,file:ref.pick.file,line:ref.pick.line,templateFrom:ref.pick.templateFrom,templateTo:ref.pick.templateTo},template:ref.pick.template,text:blk.join('\n'),candidates:ref.candidates};
 }
 const text=items.length?out.join('\n')+'\n':W.none+'\n';
 return {schema:SCHEMA,switches:sw,text,items,counts,debtVanished:vanished,prescription:presc,forbiddenHits:forbiddenHits(text),
  stepNewCounts:{cKey:sn.c.key,cNode:sn.c.node,objectMembersSide:{gross:sn.objectMembersSide.gross,concrete:sn.objectMembersSide.concrete,concreteNew:sn.objectMembersSide.concreteNew}}};
}

// CLI: node gate_v8.mjs --start DIR --now DIR --report F [--diff F --strip-old P --strip-new P] [--start-facts F --now-facts F]
//      [--gate on|off] [--prescription on|off] [--mode strict|loose] [--debt F] --out-json F [--out-text F]
if(process.argv[1]&&path.resolve(process.argv[1])===fileURLToPath(import.meta.url)){
 const a={};const av=process.argv.slice(2);
 for(let i=0;i<av.length;i+=2){if(!av[i].startsWith('--'))throw Error('bad arg '+av[i]);a[av[i].slice(2)]=av[i+1];}
 for(const k of ['start','now','report','out-json'])if(!a[k])throw Error('missing --'+k);
 const rd=p=>JSON.parse(fs.readFileSync(p,'utf8'));
 const on=(k,dflt)=>(a[k]??dflt)==='on';
 const diff=a.diff?{text:fs.readFileSync(a.diff,'utf8'),stripOld:a['strip-old']??'server/',stripNew:a['strip-new']??'server/'}:null;
 const debtPath=a.debt??DEBT_DEFAULT;
 const res=gateV8({startDir:a.start,nowDir:a.now,report:rd(a.report),diff,start:a['start-facts']?rd(a['start-facts']):null,now:a['now-facts']?rd(a['now-facts']):null,
  switches:{gate:on('gate','on'),prescription:on('prescription','off'),mode:a.mode??'strict'},debtJson:rd(debtPath)});
 const self=fileURLToPath(import.meta.url);
 fs.writeFileSync(a['out-json'],JSON.stringify({...res,inputs:{report:path.resolve(a.report),reportSha256:sha(fs.readFileSync(a.report)),debt:path.resolve(debtPath),debtSha256:sha(fs.readFileSync(debtPath))},
  gateV8Sha256:sha(fs.readFileSync(self)),wordingSha256:sha(fs.readFileSync(new URL('./feedback_v8_wording.json',import.meta.url))),candidatesSha256:sha(fs.readFileSync(CANDIDATES_PATH))},null,1)+'\n');
 if(a['out-text'])fs.writeFileSync(a['out-text'],res.text);
}
