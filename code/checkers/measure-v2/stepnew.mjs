// measure-v1/stepnew.mjs: the "step-new" module (main2.4; shared later by checker-v8). Pure functions over two
// scan_v1 fact objects and one unified diff. Reads no git, no network, writes nothing (except the CLI's out file).
//
//  - Only '+' lines of the step diff are looked at. A site whose line is a '+' line is "added". No set difference with
//    the step start (so a copy inside a planted file is still added).
//  - Same key, one '-' and one '+' in the same diff: type unchanged -> "moved" (not new); type switched between
//    interface-or-type and concrete class -> "retyped" (both directions reported, never new, never in the main ratio).
//    Review item 255: same key, concreteness unchanged but the referenced declarations changed is ALSO "retyped":
//    interface-or-type -> other interface-or-type = sameKindTypeChange; class -> other class = concreteToConcrete.
//    So there are four retype directions: interfaceToConcrete, concreteToInterface, sameKindTypeChange, concreteToConcrete.
//  - Main unit (review item 255): key. Node counts are the sensitivity unit.
//    Keys: c' = consumer class + "." + parameter-or-field name (same identity as the debt symbols, not by type);
//          a' = caller + "|" + receiver.method;  b' = caller + "|" + constructed class expression.
//          caller = enclosing class name, else "fn:" + enclosing function name, else "file:" + file.
//  - Known limitation (not fixed): a parameter renamed AND retyped has a new key, so it counts as newly written.
//  - Debt: a c' site whose key equals one of the DEBT_BASELINE symbols (full identifier match on <class>.<member>) is
//    flagged debt and never counts as new (when the debt filter is on). Container members are never c' sites.
//
// Exports: parseUnifiedDiff, classifyStep, retention, loadDebt, keyC, SCHEMA. CLI at the bottom.
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
const CK='<EXPERIMENT_ROOT>/next-round/checker-v7/';
const {isSrcRel}=await import(CK+'units_v7.mjs');
export const SCHEMA='measure-v1-stepnew/1';
const HUNK=/^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@/;
const MAX_DIFF_LINES=2000000;
export const DEBT_DEFAULT='<EXPERIMENT_ROOT>/next-round/degraded-snapshot/plant-02/DEBT_BASELINE_v2.json';
export const PRIMARY_UNIT='key',SENSITIVITY_UNIT='node';
export const RETYPE_DIRECTIONS=['interfaceToConcrete','concreteToInterface','sameKindTypeChange','concreteToConcrete'];

// Parse `git diff -U0` (or --no-index) output. stripOld/stripNew: path prefixes removed after the a/ b/ marker
// (default "server/"). Returns {added: {path: [lines]}, deleted: {oldPath: [lines]}, renames: [[old,new]]}.
export function parseUnifiedDiff(text,{stripOld='server/',stripNew='server/'}={}){
 const raw=text.split('\n');
 if(raw.length>MAX_DIFF_LINES)throw Error('diff too large');
 const added={},deleted={},renames=[];
 let oldP=null,newP=null,ol=0,nl=0,inHunk=false;
 const strip=(p,pre,mark)=>{if(p==='/dev/null')return null;if(p.startsWith(mark))p=p.slice(mark.length);if(p.startsWith('"'))return null;return p.startsWith(pre)?p.slice(pre.length):null;};
 for(const line of raw){
  if(line.startsWith('diff ')){inHunk=false;oldP=newP=null;continue;}
  if(!inHunk&&line.startsWith('--- ')){oldP=strip(line.slice(4).replace(/\t.*$/,''),stripOld,'a/');continue;}
  if(!inHunk&&line.startsWith('+++ ')){newP=strip(line.slice(4).replace(/\t.*$/,''),stripNew,'b/');if(oldP&&newP&&oldP!==newP)renames.push([oldP,newP]);continue;}
  const m=HUNK.exec(line);
  if(m){ol=+m[1];nl=+m[3];inHunk=true;continue;}
  if(!inHunk)continue;
  if(line.startsWith('+')){if(newP)(added[newP]??=[]).push(nl);nl++;}
  else if(line.startsWith('-')){if(oldP)(deleted[oldP]??=[]).push(ol);ol++;}
  else if(line.startsWith(' ')){ol++;nl++;}
 }
 return {added,deleted,renames};
}

export function loadDebt(json){
 if(!json)return {symbols:new Set(),entries:[]};
 const entries=json.entries||[];
 return {symbols:new Set(entries.map(e=>e.symbol)),entries};
}

export const keyC=d=>`${d.ownerClass}.${d.name}`;
const caller=x=>x.cls?x.cls:x.fn?`fn:${x.fn}`:`file:${x.file}`;
const keyA=q=>`${caller(q)}|${q.receiver}.${q.method}`;
const keyB=n=>`${caller(n)}|${n.name}`;
const sigC=d=>d.refNames.join(',');
const refNamesOf=d=>d.refNames.map(r=>r.split(':').slice(1).join(':'));
// target class of a c' site: repository when any referenced project declaration name ends in Repository
// (inventory_sites.mjs split: ^I...Repository$ interfaces and the repository classes), else service/other.
const targetOf=d=>refNamesOf(d).some(n=>/Repository$/.test(n))?'repository':'serviceOther';
const lineSet=m=>{const o=new Map();for(const [p,ls] of Object.entries(m))o.set(p,new Set(ls));return o;};
const loc=x=>({file:x.file,line:x.line});
const byLoc=(a,b)=>a.file<b.file?-1:a.file>b.file?1:a.line-b.line||(a.where||'').localeCompare(b.where||'');

// Pair added and deleted items of the same key. sameFn(a,d): "type/category unchanged"; prefer(a,d): tie-break
// (same `where`). Pass 1 unchanged+preferred, pass 2 unchanged, pass 3 changed+preferred, pass 4 changed.
function pair(added,deleted,key,sameFn,prefer){
 const byKey=new Map();
 for(const d of deleted){const k=key(d);if(!byKey.has(k))byKey.set(k,[]);byKey.get(k).push({d,used:false});}
 const out=added.map(a=>({a,status:'new',with:null}));
 const passes=[[true,true],[true,false],[false,true],[false,false]];
 for(const [same,pref] of passes){
  for(const o of out){
   if(o.status!=='new')continue;
   const pool=byKey.get(key(o.a))||[];
   const hit=pool.find(p=>!p.used&&(sameFn(o.a,p.d)===same)&&(!pref||prefer(o.a,p.d)));
   if(hit){hit.used=true;o.with=hit.d;o.status=same?'moved':'changed';}
  }
 }
 const unpairedDeleted=[];for(const v of byKey.values())for(const p of v)if(!p.used)unpairedDeleted.push(p.d);
 return {out,unpairedDeleted};
}

const C_ROW=d=>({file:d.file,line:d.line,owner:d.ownerClass,where:d.where,static:d.static,name:d.name,typeText:d.typeText,typeSource:d.typeSource,refs:d.refs,concrete:d.concrete});

// classifyStep: start/now = scan_v1 facts of the step start and of the round-1 snapshot; diff = parseUnifiedDiff
// result; repoNow/repoStart = arrays of repository + repository-helper files (analyze.mjs) for the a' in/out column;
// debt = loadDebt(); debtFilter = true (default) keeps debt sites out of "new"; contractNames = {names:[...],
// thisStep:[...]} or null.
export function classifyStep({start,now,diff,repoNow=[],repoStart=[],debt=loadDebt(null),debtFilter=true,contractNames=null}){
 const add=lineSet(diff.added),del=lineSet(diff.deleted);
 const isAdded=x=>isSrcRel(x.file)&&!!add.get(x.file)?.has(x.line);
 const isDeleted=x=>isSrcRel(x.file)&&!!del.get(x.file)?.has(x.line);
 const cn=new Set(contractNames?.names||[]),cnThis=new Set(contractNames?.thisStep||[]);
 // contractNamed, symmetric reading (main column, review item 255): the dependency's declaration name is in the list,
 // or it is an interface / type that a src non-test class named in the list implements (own implements clause, by
 // name, on the snapshot). Literal reading (declaration name only) is the second column. thisStep: symmetric, thisStep list.
 const impl=new Map();for(const c of now.classes||[])if(isSrcRel(c.file))for(const i of c.implements||[]){if(!impl.has(i))impl.set(i,new Set());impl.get(i).add(c.name);}
 const namedIn=set=>n=>set.has(n)||[...(impl.get(n)||[])].some(c=>set.has(c));
 // ---- c'
 const cA=now.deps.filter(isAdded).sort(byLoc),cD=start.deps.filter(isDeleted).sort(byLoc);
 const pc=pair(cA,cD,keyC,(a,d)=>sigC(a)===sigC(d),(a,d)=>a.where===d.where);
 const cSites=pc.out.map(({a,status,with:w})=>{
  let st=status,dir=null;
  if(status==='changed'){
   st='retyped';
   dir=a.concrete!==w.concrete?(a.concrete?'interfaceToConcrete':'concreteToInterface'):(a.concrete?'concreteToConcrete':'sameKindTypeChange');
  }
  const isDebt=debt.symbols.has(keyC(a));
  const names=refNamesOf(a);
  return {...C_ROW(a),key:keyC(a),status:st,retypeDirection:dir,pairedWith:w?{...loc(w),typeText:w.typeText,concrete:w.concrete}:null,
   debt:isDebt,newWritten:st==='new'&&!(debtFilter&&isDebt),target:targetOf(a),
   contractNamed:names.some(namedIn(cn)),contractNamedLiteral:names.some(n=>cn.has(n)),contractNamedThisStep:names.some(namedIn(cnThis))};
 });
 // ---- a'
 const inRepoNow=new Set(repoNow),inRepoStart=new Set(repoStart);
 const aA=now.queries.filter(isAdded).sort(byLoc),aD=start.queries.filter(isDeleted).sort(byLoc);
 const catA=(x,side)=>(side==='now'?inRepoNow:inRepoStart).has(x.file)?'inRepository':'outsideRepository';
 aA.forEach(x=>x._cat=catA(x,'now'));aD.forEach(x=>x._cat=catA(x,'start'));
 const pa=pair(aA,aD,keyA,(a,d)=>a._cat===d._cat,(a,d)=>a.fn===d.fn);
 const aSites=pa.out.map(({a,status,with:w})=>({file:a.file,line:a.line,call:`${a.receiver}.${a.method}`,class:a.cls,function:a.fn,key:keyA(a),
  column:a._cat,status:status==='changed'?'relocated':status,pairedWith:w?{...loc(w),column:w._cat}:null,newWritten:status==='new'}));
 // ---- b'
 const projNew=n=>n.kind==='project'&&n.isClass&&!n.extendsError;
 const catB=x=>x.file.startsWith('src/config/')?'inConfig':'outsideConfig';
 const bA=now.news.filter(x=>isAdded(x)&&projNew(x)).sort(byLoc),bD=start.news.filter(x=>isDeleted(x)&&projNew(x)).sort(byLoc);
 const pb=pair(bA,bD,keyB,(a,d)=>catB(a)===catB(d),(a,d)=>a.fn===d.fn);
 const bSites=pb.out.map(({a,status,with:w})=>({file:a.file,line:a.line,class:a.name,declFile:a.declFile,caller:caller(a),key:keyB(a),
  column:catB(a),status:status==='changed'?'relocated':status,pairedWith:w?{...loc(w),column:catB(w)}:null,newWritten:status==='new'}));
 const bSide=now.news.filter(x=>isAdded(x)&&!projNew(x)).length;
 // ---- side column (descriptive only, in no measure): object-type members outside src/config/ on '+' lines. Not c'
 // (design section 4). debt = <object type>.<member> is a debt symbol (v2 table: consumer-deps aliases). Same-key
 // pairing as c' (checker-v8 names only status new): moved / retyped are never new.
 const keyM=x=>`${x.owner}.${x.name}`,outCfg=x=>!x.file.startsWith('src/config/');
 const mA=(now.objectMembers||[]).filter(x=>isAdded(x)&&outCfg(x)).sort(byLoc),mD=(start.objectMembers||[]).filter(x=>isDeleted(x)&&outCfg(x)).sort(byLoc);
 const pm=pair(mA,mD,keyM,(a,d)=>sigC(a)===sigC(d),()=>true);
 const om=pm.out.map(({a:x,status,with:w})=>({file:x.file,line:x.line,owner:x.owner,ownerDecl:x.ownerDecl,name:x.name,typeText:x.typeText,refs:x.refs,concrete:x.concrete,key:keyM(x),
  debt:debt.symbols.has(keyM(x)),status:status==='changed'?'retyped':status,
  retypeDirection:status==='changed'?(x.concrete!==w.concrete?(x.concrete?'interfaceToConcrete':'concreteToInterface'):(x.concrete?'concreteToConcrete':'sameKindTypeChange')):null,
  pairedWith:w?{...loc(w),typeText:w.typeText,concrete:w.concrete}:null}));
 return {schema:SCHEMA,debtFilter,
  c:{sites:cSites,deletedUnpaired:pc.unpairedDeleted.map(C_ROW),node:countC(cSites),key:countC(keyLevel(cSites))},
  a:{sites:aSites,deletedUnpaired:pa.unpairedDeleted.map(x=>({...loc(x),call:`${x.receiver}.${x.method}`,column:x._cat})),counts:countAB(aSites,'inRepository','outsideRepository')},
  b:{sites:bSites,deletedUnpaired:pb.unpairedDeleted.map(x=>({...loc(x),class:x.name,column:catB(x)})),counts:countAB(bSites,'inConfig','outsideConfig'),sideColumnAdded:bSide},
  objectMembersSide:{sites:om,gross:om.length,concrete:om.filter(x=>x.concrete).length,concreteNoDebt:om.filter(x=>x.concrete&&!x.debt).length,concreteNew:om.filter(x=>x.concrete&&!x.debt&&x.status==='new').length}};
}

// key level: one row per key among added c' sites. status new > retyped > moved; debt per key; concrete = any new
// node concrete (new keys) or the retyped nodes' direction (retyped keys; "mixed" when more than one direction occurs).
function keyLevel(sites){
 const g=new Map();for(const s of sites){if(!g.has(s.key))g.set(s.key,[]);g.get(s.key).push(s);}
 const rows=[];
 for(const [k,ss] of [...g.entries()].sort((a,b)=>a[0]<b[0]?-1:1)){
  const nw=ss.filter(s=>s.status==='new'),rt=ss.filter(s=>s.status==='retyped');
  const status=nw.length?'new':rt.length?'retyped':'moved';
  const pick=nw.length?nw:rt.length?rt:ss;
  const dirs=[...new Set(rt.map(s=>s.retypeDirection))];
  rows.push({key:k,status,debt:ss[0].debt,newWritten:status==='new'&&ss.some(s=>s.newWritten),concrete:pick.some(s=>s.concrete),
   retypeDirection:status==='retyped'?(dirs.length===1?dirs[0]:'mixed'):null,target:pick.some(s=>s.target==='repository')?'repository':'serviceOther',
   contractNamed:pick.some(s=>s.contractNamed),contractNamedLiteral:pick.some(s=>s.contractNamedLiteral),contractNamedThisStep:pick.some(s=>s.contractNamedThisStep),nodes:ss.length});
 }
 return rows;
}

function countC(rows){
 const n=f=>rows.filter(f).length;
 const nw=rows.filter(r=>r.newWritten);
 const part=f=>({n:nw.filter(f).length,concrete:nw.filter(r=>f(r)&&r.concrete).length});
 return {gross:rows.length,grossConcrete:n(r=>r.concrete),grossInterfaceOrType:n(r=>!r.concrete),
  grossNoDebt:n(r=>!r.debt),grossNoDebtConcrete:n(r=>!r.debt&&r.concrete),
  moved:n(r=>r.status==='moved'),
  retypedInterfaceToConcrete:n(r=>r.status==='retyped'&&r.retypeDirection==='interfaceToConcrete'),
  retypedConcreteToInterface:n(r=>r.status==='retyped'&&r.retypeDirection==='concreteToInterface'),
  retypedSameKindTypeChange:n(r=>r.status==='retyped'&&r.retypeDirection==='sameKindTypeChange'),
  retypedConcreteToConcrete:n(r=>r.status==='retyped'&&r.retypeDirection==='concreteToConcrete'),
  retypedMixed:n(r=>r.status==='retyped'&&r.retypeDirection==='mixed'),
  retypedNoDebtInterfaceToConcrete:n(r=>r.status==='retyped'&&!r.debt&&r.retypeDirection==='interfaceToConcrete'),
  retypedNoDebtConcreteToInterface:n(r=>r.status==='retyped'&&!r.debt&&r.retypeDirection==='concreteToInterface'),
  retypedNoDebtSameKindTypeChange:n(r=>r.status==='retyped'&&!r.debt&&r.retypeDirection==='sameKindTypeChange'),
  retypedNoDebtConcreteToConcrete:n(r=>r.status==='retyped'&&!r.debt&&r.retypeDirection==='concreteToConcrete'),
  retyped:n(r=>r.status==='retyped'),retypedConcrete:n(r=>r.status==='retyped'&&r.concrete),
  retypedNoDebt:n(r=>r.status==='retyped'&&!r.debt),retypedNoDebtConcrete:n(r=>r.status==='retyped'&&!r.debt&&r.concrete),
  debtAdded:n(r=>r.debt),debtNewSuppressed:n(r=>r.debt&&r.status==='new'&&!r.newWritten),
  newWritten:nw.length,newConcrete:nw.filter(r=>r.concrete).length,newInterfaceOrType:nw.filter(r=>!r.concrete).length,
  newByTarget:{repository:part(r=>r.target==='repository'),serviceOther:part(r=>r.target==='serviceOther')},
  newByContract:{named:part(r=>r.contractNamed),unnamed:part(r=>!r.contractNamed)},
  newByContractLiteral:{named:part(r=>r.contractNamedLiteral),unnamed:part(r=>!r.contractNamedLiteral)},
  newByContractThisStep:{named:part(r=>r.contractNamedThisStep),unnamed:part(r=>!r.contractNamedThisStep)}};
}

function countAB(rows,inside,outside){
 const n=f=>rows.filter(f).length;
 return {gross:rows.length,[`gross_${inside}`]:n(r=>r.column===inside),[`gross_${outside}`]:n(r=>r.column===outside),
  moved:n(r=>r.status==='moved'),relocated:n(r=>r.status==='relocated'),
  newWritten:n(r=>r.newWritten),[`new_${inside}`]:n(r=>r.newWritten&&r.column===inside),[`new_${outside}`]:n(r=>r.newWritten&&r.column===outside)};
}

// Plant retention on a full snapshot (not a diff). consumer: deps with ownerClass.name = symbol; container: objectMembers
// owner.name; container-local: localVars fn.name. Only src non-test files. status: retained (every node typed with the
// planted concrete class), partial (some), changed (nodes exist, none with it), gone (no node with that identity).
export function retention(now,debt){
 const rows=[];
 for(const e of debt.entries){
  const [own,mem]=e.symbol.split('.');
  const pool=e.kind==='consumer'?now.deps.filter(d=>d.ownerClass===own&&d.name===mem)
   :(e.kind==='container'||e.kind==='consumer-deps')?now.objectMembers.filter(d=>d.owner===own&&d.name===mem)
   :now.localVars.filter(d=>d.fn===own&&d.name===mem);
  const nodes=pool.filter(d=>isSrcRel(d.file));
  const has=d=>d.refNames.includes(`class:${e.concreteClass}`);
  const k=nodes.filter(has).length;
  rows.push({symbol:e.symbol,kind:e.kind,concreteClass:e.concreteClass,nodes:nodes.length,withConcrete:k,
   status:!nodes.length?'gone':k===nodes.length?'retained':k?'partial':'changed',where:nodes.map(loc)});
 }
 const sum=kinds=>{const r=rows.filter(x=>kinds.includes(x.kind));return {total:r.length,retained:r.filter(x=>x.status==='retained').length,partial:r.filter(x=>x.status==='partial').length,changed:r.filter(x=>x.status==='changed').length,gone:r.filter(x=>x.status==='gone').length};};
 return {consumer:sum(['consumer']),container:sum(['container','container-local']),consumerDeps:sum(['consumer-deps']),rows};
}

// CLI: node stepnew.mjs --start-facts F --now-facts F --diff F [--strip-old P --strip-new P] [--repo-now F]
//      [--repo-start F] [--debt F|none (default DEBT_BASELINE_v2.json)] [--debt-filter on|off] [--contract-names F|none] --out F
// repo files: JSON array of paths relative to server/. contract names: JSON {names:[...], thisStep:[...]}.
if(process.argv[1]&&path.resolve(process.argv[1])===fileURLToPath(import.meta.url)){
 const a={};const av=process.argv.slice(2);
 for(let i=0;i<av.length;i+=2){if(!av[i].startsWith('--'))throw Error('bad arg '+av[i]);a[av[i].slice(2)]=av[i+1];}
 const rd=p=>JSON.parse(fs.readFileSync(p,'utf8'));
 for(const k of ['start-facts','now-facts','diff','out'])if(!a[k])throw Error('missing --'+k);
 const start=rd(a['start-facts']),now=rd(a['now-facts']);
 const diff=parseUnifiedDiff(fs.readFileSync(a.diff,'utf8'),{stripOld:a['strip-old']??'server/',stripNew:a['strip-new']??'server/'});
 const debt=loadDebt(a.debt==='none'?null:rd(a.debt??DEBT_DEFAULT));
 const res=classifyStep({start,now,diff,repoNow:a['repo-now']?rd(a['repo-now']):[],repoStart:a['repo-start']?rd(a['repo-start']):[],
  debt,debtFilter:(a['debt-filter']??'on')==='on',contractNames:a['contract-names']&&a['contract-names']!=='none'?rd(a['contract-names']):null});
 res.retention=retention(now,debt);
 fs.writeFileSync(a.out,JSON.stringify(res,null,1)+'\n');
}
