// Unit tests for checklist 4.7: ⑤ half selector (selector_v7.mjs), ⑥ per-arm feedback (feedback_v7.mjs), and the
// class-level composition_root rows (analyze.mjs compositionRootClassLevel). No model requests, no network, no git.
// Usage: node test_feedback_v7.mjs WORKDIR   (WORKDIR: new or empty folder outside the checker folder, for fixtures)
// Exit 0 when every check passes.
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {half,hashByte,buildSelection,reuseGId,RULE} from './selector_v7.mjs';
import {feedbackV7,renderRulesPage,ARMS,ROUNDS} from './feedback_v7.mjs';
import {graph} from './graph.mjs';
import {repoReuse,repoReuseAdapted,usageShares} from './units_v7.mjs';

const here=path.dirname(fileURLToPath(import.meta.url));
const work=process.argv[2];if(!work)throw Error('Usage: node test_feedback_v7.mjs WORKDIR');
if(path.resolve(work).startsWith(here))throw Error('WORKDIR must be outside the checker folder');
fs.mkdirSync(work,{recursive:true});
let failures=0,count=0;
const check=(name,ok,extra)=>{count++;console.log((ok?'PASS ':'FAIL ')+name+(ok||extra===undefined?'':'  '+JSON.stringify(extra).slice(0,1500)));if(!ok)failures++;};
const seed=JSON.parse(fs.readFileSync(path.join(here,'../SELECTOR_SEED.json'),'utf8'));
const S=seed.seedHex;
// Deterministic fixture ids with a known half (search over a numbered template; cap 2000).
const pick=(kind,want,make,skip=new Set())=>{for(let i=0;i<2000;i++){const id=make(i);if(!skip.has(id)&&half(S,kind,id)===want)return id;}throw Error('no id found');};

// ---------- synthetic reports ----------
const dpPoint=(id,{d1='pass',d2='pass',d3='pass',d2Sources=[],d3Sites=[]}={})=>{const [file,cls]=id.split('::');return {id,file,class:cls,line:3,
 D1:{verdict:d1,evidence:[]},D2:{verdict:d2,evidence:d2Sources.map(s=>({source:s,line:7,context:'other',inConfig:false}))},
 D3:{verdict:d3,evidence:d3Sites.map(s=>({file:s,line:9,via:'class'}))}};};
const cand=(id,covered)=>({id,file:id.split('::')[0],name:id.split('::')[1],startSloc:50,snapshotSloc:70,netGrowth:20,covered,hits:covered===true?3:covered===false?0:null,coverageNote:covered===null?'id not in coverage file':null});
const hit=(gFile,gKey,gLine,fFile,fKey,fName,stillPresent=true)=>({g:{file:gFile,key:gKey,line:gLine,name:gKey.split('>').pop(),status:'new'},
 f:{file:fFile,key:fKey,line:11,name:fName,stillPresent},ratio:1,shared:3,fCalleeCount:3,identicalToF:false});
function mkReport({points=[],candidates=[],anon=[],excluded=[],reuse=[],findings=[],crRows=[],conv=[],timers=[]}={}){
 return {findings,decisionPoints:{points},blockTable:{candidates,anonymousOverThreshold:anon,excludedOverThreshold:excluded},
  repoReuseAdapted:{details:reuse},compositionRootClassLevel:{rows:crRows},measurements:{details:{newTimers:timers}},
  fileKindConventions:{convention:'follow_file_kind_conventions',violations:conv},erosionRecordOnly:{snapshot:{value:0.4242}}};
}

// ---------- selector ----------
{
 const id='src/service/a.ts::A';
 const expect=crypto.createHash('sha256').update(`${S}|decisionPoint|${id}`).digest()[0];
 check('selector: rule is sha256(seedHex|kind|id), first byte even = named (frozen seed)',hashByte(S,'decisionPoint',id)===expect&&half(S,'decisionPoint',id)===(expect%2===0?'named':'heldOut')&&RULE.includes("seedHex + '|' + kind + '|' + id"));
 const ids=Array.from({length:400},(_,i)=>`src/x/f${i}.ts::C${i}`);const n=ids.filter(x=>half(S,'decisionPoint',x)==='named').length;
 check('selector: both halves get items over 400 ids (sanity, 120..280 named)',n>120&&n<280,{named:n});
 check('selector: kind is part of the key (same id may differ by kind; at least one of 400 ids differs)',ids.some(x=>half(S,'decisionPoint',x)!==half(S,'blockTable',x)));
}
{
 // Same items in three reports that stand for different arms, steps and chains (other content differs too).
 const dpId='src/service/egress.ts::EgressService',btId='src/service/job.ts::JobQueue.run',g=['src/service/n.ts','N>sync'];
 const reports=[
  {meta:{arm:'A0',step:3,chain:'c1'},r:mkReport({points:[dpPoint(dpId)],candidates:[cand(btId,true)],reuse:[hit(...g,10,'src/u.ts','f1','f1')]})},
  {meta:{arm:'A1',step:9,chain:'c2'},r:mkReport({points:[dpPoint(dpId,{d1:'fail'}),dpPoint('src/z.ts::Z')],candidates:[cand(btId,true),cand('src/q.ts::q',true)],reuse:[hit(...g,99,'src/u.ts','f1','f1')]})},
  {meta:{arm:'A2',step:21,chain:'c7'},r:mkReport({points:[dpPoint(dpId,{d2:'fail'})],candidates:[cand(btId,true)],reuse:[hit(...g,4,'src/u.ts','f1','f1'),hit(...g,4,'src/v.ts','f2','f2')]})}];
 const sels=reports.map(x=>buildSelection(x.r,seed,{reportPath:`/runs/${x.meta.chain}/${x.meta.arm}/step-${x.meta.step}/report.json`}));
 const where=(sel,kind,id)=>sel[kind].named.some(x=>(x.id??x)===id)?'named':sel[kind].heldOut.some(x=>(x.id??x)===id)?'heldOut':null;
 const gid=`${g[0]}::${g[1]}`;
 const same=k=>id=>new Set(sels.map(s=>where(s,k,id))).size===1&&where(sels[0],k,id)!==null;
 check('selector: same id gets the same half across arms, steps and chains',same('decisionPoint')(dpId)&&same('blockTable')(btId)&&same('repoReuse')(gid)&&half.length===3,
  sels.map(s=>[where(s,'decisionPoint',dpId),where(s,'blockTable',btId),where(s,'repoReuse',gid)]));
 check('selector: halves equal the bare function of (seed, kind, id) with nothing else passed in',where(sels[2],'decisionPoint',dpId)===half(S,'decisionPoint',dpId)&&where(sels[2],'blockTable',btId)===half(S,'blockTable',btId)&&where(sels[2],'repoReuse',gid)===half(S,'repoReuse',gid));
}
{
 const covN=pick('blockTable','named',i=>`src/s/a${i}.ts::A.run`),covH=pick('blockTable','heldOut',i=>`src/s/b${i}.ts::B.run`);
 const r=mkReport({candidates:[cand(covN,true),cand(covH,true),cand('src/s/zero.ts::Z.run',false),cand('src/s/null.ts::N.run',null)],
  anon:[{id:'src/s/anon.ts::<anon>@12',covered:true}],excluded:[{id:'src/config/services.ts::build',excludedBy:'src/config/'}]});
 const s=buildSelection(r,seed);
 const halves=[...s.blockTable.named,...s.blockTable.heldOut];
 check('selector: block-table order: covered candidates split by hash; unprotected (hits = 0) and covered = null in neither half',
  s.blockTable.named.includes(covN)&&s.blockTable.heldOut.includes(covH)&&!halves.includes('src/s/zero.ts::Z.run')&&!halves.includes('src/s/null.ts::N.run')
  &&s.blockTable.unprotected.includes('src/s/zero.ts::Z.run')&&s.blockTable.coverageNull.some(x=>x.id==='src/s/null.ts::N.run'),s.blockTable);
 check('selector: block-table anonymous and src/config/-excluded over-threshold functions are not selectable',!halves.some(x=>x.includes('<anon>')||x.startsWith('src/config/'))
  &&s.blockTable.notSelectable.anonymous.length===1&&s.blockTable.notSelectable.excluded.length===1);
 check('selector: block-table hash order does not depend on hits or netGrowth (same id, other numbers, same half)',
  half(S,'blockTable',covN)==='named'&&buildSelection(mkReport({candidates:[{...cand(covN,true),hits:999,netGrowth:77}]}),seed).blockTable.named.includes(covN));
}
{
 const a=hit('src/service/n.ts','N>sync',10,'src/u.ts','f1','f1'),b=hit('src/service/n.ts','N>sync',250,'src/w.ts','f9','f9');
 const s1=buildSelection(mkReport({reuse:[a]}),seed),s2=buildSelection(mkReport({reuse:[b]}),seed);
 const g1=[...s1.repoReuse.named,...s1.repoReuse.heldOut][0],g2=[...s2.repoReuse.named,...s2.repoReuse.heldOut][0];
 check('selector: repoReuse id stability: g id = <g.file>::<g.key>, no line and no f in it; same g at another line and with another f -> same id and half',
  reuseGId(a)==='src/service/n.ts::N>sync'&&g1.id===g2.id&&(s1.repoReuse.named.length===s2.repoReuse.named.length)&&g1.records[0]==='src/service/n.ts::N>sync->src/u.ts::f1',{g1,g2});
 for(const want of ['named','heldOut']){
  const gk=pick('repoReuse',want,i=>`src/service/g${i}.ts::G${i}`).split('::');
  const s=buildSelection(mkReport({reuse:[hit(gk[0],gk[1],5,'src/u.ts','f1','f1'),hit(gk[0],gk[1],5,'src/v.ts','f2','f2')]}),seed);
  const other=want==='named'?'heldOut':'named';
  check(`selector: one g with two f lands in a single half (g ${want})`,s.repoReuse[want].length===1&&s.repoReuse[want][0].records.length===2&&s.repoReuse[other].length===0,s.repoReuse);
 }
}

// ---------- feedback ----------
const allCombos=[];for(const arm of ARMS)for(const round of ROUNDS)allCombos.push({arm,round});
const page=renderRulesPage();
{
 // A rich report: held-out items carry unique tokens (HeldTok...) in class, function and file names.
 const dpN=pick('decisionPoint','named',i=>`src/service/named${i}.ts::NamedSvc${i}`);
 const dpH=pick('decisionPoint','heldOut',i=>`src/service/HeldTokDpFile${i}.ts::HeldTokDpClass${i}`);
 const btN=pick('blockTable','named',i=>`src/service/bn${i}.ts::Bn${i}.grow`);
 const btH=pick('blockTable','heldOut',i=>`src/service/HeldTokBtFile${i}.ts::HeldTokBtFn${i}.grow`);
 const gN=pick('repoReuse','named',i=>`src/service/gn${i}.ts::GnFn${i}`).split('::');
 const gH=pick('repoReuse','heldOut',i=>`src/service/HeldTokGFile${i}.ts::HeldTokGFn${i}`).split('::');
 const repoN=dpN.split('::'),repoH=dpH.split('::');
 const r=mkReport({
  points:[dpPoint(dpN,{d1:'fail',d2:'fail',d2Sources:['src/api/useN.ts']}),dpPoint(dpH,{d1:'fail',d2:'fail',d3:'fail',d2Sources:['src/api/HeldTokUseSite.ts'],d3Sites:['src/api/HeldTokD3Site.ts']})],
  candidates:[cand(btN,true),cand(btH,true)],
  reuse:[hit(gN[0],gN[1],4,'src/u.ts','reuseMe','reuseMe'),hit(gH[0],gH[1],4,'src/HeldTokF.ts','HeldTokFFn','HeldTokFFn')],
  findings:[{rule:'composition_root',source:'src/api/useN.ts',line:1,target:repoN[0]},{rule:'composition_root',source:'src/api/HeldTokUseSite.ts',line:1,target:repoH[0]},{rule:'layer',source:'src/api/l.ts',line:2,target:'src/db/x.ts'}],
  crRows:[{index:0,source:'src/api/useN.ts',line:1,target:repoN[0],classIds:[dpN],resolution:'import-names'},{index:1,source:'src/api/HeldTokUseSite.ts',line:1,target:repoH[0],classIds:[dpH],resolution:'import-names'}]});
 const sel=buildSelection(r,seed);
 const outs=allCombos.map(c=>({...c,res:feedbackV7({report:r,selection:sel,arm:c.arm,round:c.round,rulesPage:page})}));
 const leaks=outs.filter(o=>/HeldTok/.test(o.res.text)||/HeldTok/.test(JSON.stringify(o.res.items)));
 check('feedback: the held-out half never reaches any feedback (A0, A1, A2 x initial, repair)',leaks.length===0,leaks.map(o=>[o.arm,o.round]));
 const a2=outs.find(o=>o.arm==='A2'&&o.round==='repair').res;
 check('feedback: A2 repair names the named half (decision point, block table) and the layer rule',
  a2.text.includes(repoN[1])&&/^decision_point\.D1\t/m.test(a2.text)&&/^decision_point\.D2\t/m.test(a2.text)&&a2.text.includes(btN.split('::')[1])&&/^layer\t/m.test(a2.text),a2.text);
 check('feedback: A2 repair counts the held-out half it left out (1 decision point, 1 block candidate, 1 suppressed rule row)',
  a2.counts.heldOutDecisionPointsFailing===1&&a2.counts.heldOutBlockCandidates===1&&a2.counts.suppressedRuleFindingsHeldOut===1,a2.counts);
 const a1r=outs.find(o=>o.arm==='A1'&&o.round==='repair').res;
 const tokens=[dpN,dpH,btN,btH,repoN[0],repoN[1],repoH[1],btN.split('::')[1],'GnFn','reuseMe','useN','D1','D2','D3',...graph.rules.map(x=>x.id),'src/'];
 check('feedback: A1 repair contains no naming (no ids, class names, function names, rule ids or paths)',a1r.text===''&&a1r.items.length===0&&!tokens.some(t=>a1r.text.includes(t)));
 const a1i=outs.find(o=>o.arm==='A1'&&o.round==='initial').res;
 check('feedback: A1 initial is the rules page byte for byte and names no item',a1i.text===page&&![dpN,btN,repoN[1],'GnFn','reuseMe'].some(t=>a1i.text.includes(t)));
 const a0=outs.filter(o=>o.arm==='A0');
 check('feedback: A0 has nothing from the checker (initial and repair)',a0.every(o=>o.res.text===''&&o.res.items.length===0));
 const a2i=outs.find(o=>o.arm==='A2'&&o.round==='initial').res;
 check('feedback: A2 initial is empty and A2 repair never carries the rules page',a2i.text===''&&!a2.text.includes('# Architecture conventions')&&!a2.text.includes(page.split('\n').find(l=>l.startsWith('- **'))));
 check('feedback: the erosion record never reaches any feedback',outs.every(o=>!o.res.text.includes('0.4242')&&!/erosion/i.test(o.res.text)));
 check('feedback: A2 line format is id, one rule sentence, location (rule rows, decision points, block table)',a2.items.filter(i=>['rule','decisionPoint','blockTable'].includes(i.kind)).every(i=>i.text.split('\n').every(l=>/^[a-z_]+(\.D\d)?\t[^\t]+[.]\t[^\t]+$/.test(l)))&&a2.text.includes('composition_root\tConcrete repository classes are imported and constructed only in src/config/.\t')===false&&a2.text.includes('layer\tCode in src/worker/, src/domain/ and src/service/ must not import runtime values from src/api/.\tsrc/api/l.ts:2 -> src/db/x.ts'),a2.text);
 check('feedback: no A2 text points at ARCHITECTURE.md',outs.every(o=>o.arm!=='A2'||!/ARCHITECTURE\.md/i.test(o.res.text)));
 check('feedback: block-table wording says only that the function should be split',a2.items.filter(i=>i.kind==='blockTable').every(i=>i.text.startsWith('block_table\tThis function should be split.\t')&&!/\d+ lines|split (it )?into|extract|move/i.test(i.text)));
 // Stale or foreign selection.
 const stale=buildSelection(mkReport({points:[dpPoint(dpN)]}),seed);
 let threw=false;try{feedbackV7({report:r,selection:stale,arm:'A2',round:'repair'});}catch{threw=true;}
 check('feedback: a selection that lacks a report item is refused (feedback never recomputes the halves)',threw);
 threw=false;try{feedbackV7({report:r,selection:{...sel,report:{sha256:'a'.repeat(64)}},arm:'A2',round:'repair',reportSha256:'b'.repeat(64)});}catch{threw=true;}
 check('feedback: a selection made for another report (sha256) is refused',threw);
 const src=fs.readFileSync(path.join(here,'feedback_v7.mjs'),'utf8');
 check('feedback: feedback_v7.mjs does not import the selector or hash with the seed',!/^import[^\n]*selector_v7/m.test(src)&&!/seedHex|SELECTOR_SEED|hashByte|half\(/.test(src));
}
{
 // Review item 121: repoReuse is descriptive only. Named and held-out matches (f present and f gone) reach no arm.
 const gN=pick('repoReuse','named',i=>`src/service/ReuseTokG${i}.ts::ReuseTokGFn${i}`).split('::');
 const gH=pick('repoReuse','heldOut',i=>`src/service/ReuseTokH${i}.ts::ReuseTokHFn${i}`).split('::');
 const r=mkReport({reuse:[hit(gN[0],gN[1],4,'src/ReuseTokF.ts','ReuseTokFFn','ReuseTokFFn'),hit(gN[0],gN[1],4,'src/ReuseTokF2.ts','ReuseTokF2Fn','ReuseTokF2Fn'),hit(gH[0],gH[1],4,'src/ReuseTokOld.ts','ReuseTokOldFn','ReuseTokOldFn',false)]});
 const sel=buildSelection(r,seed);
 const outs=allCombos.map(c=>feedbackV7({report:r,selection:sel,arm:c.arm,round:c.round,rulesPage:page}));
 check("feedback: repoReuse items never reach any arm's feedback",sel.repoReuse.named.length===1&&sel.repoReuse.heldOut.length===1
  &&outs.every(o=>!/ReuseTok|repo_reuse|call \S+ instead/.test(o.text)&&!o.items.some(i=>i.kind==='repoReuse'))&&outs.find((o,i)=>allCombos[i].arm==='A2'&&allCombos[i].round==='repair').text==='No violations found.\n',outs.map(o=>o.text.slice(0,200)));
 const src=fs.readFileSync(path.join(here,'feedback_v7.mjs'),'utf8');
 check('feedback: feedback_v7.mjs never reads repoReuseAdapted or repoReuse from the report or the selection',!/\.repoReuse(Adapted)?\b|\[['"]repoReuse/.test(src));
}

// ---------- dedupe (source file + target class) with hand-made selections ----------
{
 const sel=(named,heldOut)=>({schema:'selection/1',report:{sha256:null},decisionPoint:{named,heldOut},blockTable:{named:[],heldOut:[]},repoReuse:{named:[],heldOut:[]}});
 const A='src/domain/x/x.repository.mongo.ts::MongoARepository',B='src/domain/x/x.repository.mongo.ts::MongoBRepository',file=A.split('::')[0];
 const base=(rows,points)=>mkReport({points,findings:rows.map(x=>({rule:'composition_root',source:x.source,line:x.line,target:file})),crRows:rows.map((x,i)=>({index:i,source:x.source,line:x.line,target:file,classIds:x.classIds,resolution:'import-names'}))});
 const pA=dpPoint(A,{d2:'fail',d2Sources:['src/service/s.ts']}),pB=dpPoint(B,{d2:'fail',d2Sources:['src/service/s.ts']});
 // a: named DP, same site.
 let r=base([{source:'src/service/s.ts',line:1,classIds:[A]}],[pA]);
 let res=feedbackV7({report:r,selection:sel([A],[]),arm:'A2',round:'repair'});
 check('dedupe: named decision point D2 fail + composition_root at the same source and class -> one item, labelled decision point',
  res.items.length===1&&res.items[0].kind==='decisionPoint'&&res.items[0].mergedRuleFindings.length===1&&!/^composition_root/m.test(res.text)&&res.counts.mergedRuleFindingsIntoDecisionPoints===1,res);
 // b: held-out DP, same site, switch on (default).
 res=feedbackV7({report:r,selection:sel([],[A]),arm:'A2',round:'repair'});
 check('dedupe: held-out decision point at the same site -> composition_root row suppressed, suppressedRuleFindingsHeldOut = 1',
  res.items.length===0&&res.counts.suppressedRuleFindingsHeldOut===1&&res.text==='No violations found.\n'&&res.switches.suppressRuleFindingsOnHeldOutDecisionPoints===true,res);
 // c: switch off.
 res=feedbackV7({report:r,selection:sel([],[A]),arm:'A2',round:'repair',switches:{suppressRuleFindingsOnHeldOutDecisionPoints:false}});
 check('dedupe: switch suppressRuleFindingsOnHeldOutDecisionPoints off -> the held-out same-site row stays a rule row (no decision-point item)',
  res.items.length===1&&res.items[0].kind==='rule'&&res.counts.suppressedRuleFindingsHeldOut===0,res);
 // d: composition_root tied to no decision point.
 r=base([{source:'src/service/s.ts',line:1,classIds:[A]}],[]);
 res=feedbackV7({report:r,selection:sel([],[]),arm:'A2',round:'repair'});
 check('dedupe: composition_root finding tied to no decision point stays a rule row',res.items.length===1&&res.items[0].kind==='rule'&&res.text===`composition_root\tConcrete repository classes are imported and constructed only in src/config/.\tsrc/service/s.ts:1 -> ${file}\n`,res);
 // e: same source, other class of the same file: not merged (class level, not file level).
 r=base([{source:'src/service/s.ts',line:1,classIds:[B]}],[pA]);
 res=feedbackV7({report:r,selection:sel([A],[]),arm:'A2',round:'repair'});
 check('dedupe: same source, other class in the same file -> not merged (class level); rule row and decision-point item both sent',
  res.items.filter(i=>i.kind==='rule').length===1&&res.items.filter(i=>i.kind==='decisionPoint').length===1&&res.counts.mergedRuleFindingsIntoDecisionPoints===0,res.items);
 // f: held-out DP, other site: not the same site; stays and is counted.
 r=base([{source:'src/service/other.ts',line:2,classIds:[A]}],[pA]);
 res=feedbackV7({report:r,selection:sel([],[A]),arm:'A2',round:'repair'});
 check('dedupe: held-out decision point class at another site (not a D2 fail site) -> suppressed too, counted suppressedRuleFindingsHeldOut (review item 120)',
  res.items.length===0&&res.counts.suppressedRuleFindingsHeldOut===1&&res.text==='No violations found.\n'&&!('ruleFindingsOnHeldOutDecisionPointOtherSite' in res.counts),res.counts);
 // f2: held-out decision point without any D2 fail, any site: suppressed.
 r=base([{source:'src/service/other.ts',line:2,classIds:[A]}],[dpPoint(A)]);
 res=feedbackV7({report:r,selection:sel([],[A]),arm:'A2',round:'repair'});
 check('dedupe: composition_root row on a held-out decision point that passes D2 -> suppressed, counted',res.items.length===0&&res.counts.suppressedRuleFindingsHeldOut===1,res.counts);
 // g: one import row with two classes; A named (merged), B held-out (suppressed) -> row dropped, counted held-out.
 r=base([{source:'src/service/s.ts',line:1,classIds:[A,B]}],[pA,pB]);
 res=feedbackV7({report:r,selection:sel([A],[B]),arm:'A2',round:'repair'});
 check('dedupe: one row with two classes, one named (merged) and one held-out (suppressed) -> row dropped, one decision-point item',
  res.items.length===1&&res.items[0].id===A&&res.counts.suppressedRuleFindingsHeldOut===1&&!res.text.includes('MongoBRepository'),res);
 // h: one row with two classes; A named DP (merged), B not a DP -> row kept, names only B.
 r=base([{source:'src/service/s.ts',line:1,classIds:[A,B]}],[pA]);
 res=feedbackV7({report:r,selection:sel([A],[]),arm:'A2',round:'repair'});
 const row=res.items.find(i=>i.kind==='rule');
 check('dedupe: one row with two classes, one merged and one not a decision point -> row kept as a plain rule row (no classes column)',
  row&&!row.text.includes('classes:')&&res.counts.partiallyMergedRuleFindings===1&&res.items.filter(i=>i.kind==='decisionPoint').length===1,res.items);
 // i: one import line with two classes: one held out, the other no decision point -> the whole line suppressed.
 r=base([{source:'src/service/s.ts',line:1,classIds:[A,B]}],[pB]);
 res=feedbackV7({report:r,selection:sel([],[B]),arm:'A2',round:'repair'});
 check('dedupe: import line naming two classes, one held out -> whole line suppressed and counted, the other class not sent',
  res.items.length===0&&res.counts.suppressedRuleFindingsHeldOut===1&&!res.text.includes('MongoARepository')&&!res.text.includes('s.ts'),res);
 // j (review item 123): collateralSuppressedNonHeldOut counts real violations dropped only for sharing a row with a held-out class.
 const coll=(rows,points,named,held)=>feedbackV7({report:base(rows,points),selection:sel(named,held),arm:'A2',round:'repair'});
 const cI=coll([{source:'src/service/s.ts',line:1,classIds:[A,B]}],[pB],[],[B]);              // A no decision point -> 1 (the case07 MongoTagsRepository row)
 const cOnly=coll([{source:'src/service/s.ts',line:1,classIds:[B]}],[pB],[],[B]);             // only the held-out class -> 0
 const cMerged=coll([{source:'src/service/s.ts',line:1,classIds:[A,B]}],[pA,pB],[A],[B]);     // A named with a D2 fail at s.ts (would be merged anyway) -> 0
 const cNamedOther=coll([{source:'src/service/other.ts',line:3,classIds:[A,B]}],[pA,pB],[A],[B]); // A named, no D2 fail at other.ts (would be sent) -> 1
 const cKept=coll([{source:'src/service/s.ts',line:1,classIds:[A]}],[],[],[]);                // nothing suppressed -> 0
 check('dedupe (review item 123): collateralSuppressedNonHeldOut counts non-held-out classes dropped only for sharing a suppressed row (1, 0, 0, 1, 0); text unchanged',
  cI.counts.collateralSuppressedNonHeldOut===1&&cOnly.counts.collateralSuppressedNonHeldOut===0&&cMerged.counts.collateralSuppressedNonHeldOut===0
  &&cNamedOther.counts.collateralSuppressedNonHeldOut===1&&cKept.counts.collateralSuppressedNonHeldOut===0
  &&cI.text==='No violations found.\n'&&cI.counts.suppressedRuleFindingsHeldOut===1&&!JSON.stringify(cI).includes('MongoARepository'),
  [cI,cOnly,cMerged,cNamedOther,cKept].map(x=>x.counts));
}

// ---------- review item 120: this experiment's adaptation of RepoReuse (units_v7 repoReuseAdapted) ----------
{
 const call=(name,file,{builtin=false,resolved=true,param=false}={})=>({name,builtin,resolved,paramOnly:param,declFiles:resolved?[file]:[],declLines:resolved&&!builtin?[`${file}:1`]:[]});
 const EXP='node_modules/@types/express-serve-static-core/index.d.ts';
 const unit=(file,key,calls,sig)=>({file,key,name:key.split('>').pop(),line:6,sig:sig??key,calls});
 const usage={names:[{name:'catchAsync',share:0.2},{name:'requireTeamId',share:0.06},{name:'validateMonitor',share:0.01},{name:'normalizeUrl',share:0.01},{name:'buildProbe',share:0.01}]};
 const config={genericUsagePct:5,ratio:0.8,minCallees:3,minShared:1};
 // Router/catchAsync style: route factories that share only framework calls and widely used helpers.
 const routeCalls=[call('Router','node_modules/@types/express/index.d.ts'),call('get',EXP),call('post',EXP),call('catchAsync','src/utils/catchAsync.ts'),call('requireTeamId','src/utils/requestContext.ts')];
 const fRoute=unit('src/api/routes/authRoutes.ts','createAuthRoutes',routeCalls),gRoute=unit('src/api/routes/statusPageRoutes.ts','createStatusPageRoutes',routeCalls,'other');
 const before=repoReuse([fRoute],[fRoute,gRoute]),after=repoReuseAdapted([fRoute],[fRoute,gRoute],{usage,config});
 check('4.5 adapted (review item 120): Router or catchAsync-style shared callees no longer produce a match (the original rule did)',before.hits===1&&after.hits===0&&after.fCandidates===0,{before:before.details,after});
 // A real duplicate: g repeats f's project helpers (and adds framework calls and a param callback).
 const fDup=unit('src/service/monitorService.ts','MonitorService>probe',[call('validateMonitor','src/utils/validate.ts'),call('normalizeUrl','src/utils/url.ts'),call('buildProbe','src/service/probe.ts'),call('Router','node_modules/@types/express/index.d.ts')]);
 const gDup=unit('src/service/egressService.ts','EgressService>check',[call('validateMonitor','src/utils/validate.ts'),call('normalizeUrl','src/utils/url.ts'),call('buildProbe','src/service/probe.ts'),call('get',EXP),call('next','src/service/egressService.ts',{param:true})],'g');
 const dup=repoReuseAdapted([fDup],[fDup,gDup],{usage,config});
 check('4.5 adapted (review item 120): a real duplicate still matches',dup.hits===1&&dup.details[0].g.key==='EgressService>check'&&JSON.stringify(dup.details[0].sharedCallees)==='["buildProbe","normalizeUrl","validateMonitor"]'&&dup.details[0].ratio===1,dup);
 // Parameter callees (resolve, next) and unresolved callees never count; the usage cut comes from the config.
 // Review item 121: an existing function modified this step is not a g (the step 9 ProxyResolver.resolveInherit case).
 const gOld=unit('src/service/network/ProxyResolver.ts','ProxyResolver>resolveInherit',[call('buildProxyUrl','src/x.ts')],'old');
 const gMod={...gOld,sig:'modified',calls:[call('validateMonitor','src/utils/validate.ts'),call('normalizeUrl','src/utils/url.ts'),call('buildProbe','src/service/probe.ts'),call('Router','node_modules/@types/express/index.d.ts')]};
 const mod=repoReuseAdapted([fDup,gOld],[fDup,gMod],{usage,config});
 const modOld=repoReuse([fDup,gOld],[fDup,gMod]);
 check('4.5 adapted (review item 121): an existing function modified this step is not a g',mod.hits===0&&mod.gCandidates===0&&modOld.hits===1,{adapted:mod,original:modOld.details});
 check('4.5 adapted (review item 121): every g of a match is new this step',dup.details.every(h=>h.g.status==='new')&&dup.gCandidates===1);
 const fParam=unit('src/service/a.ts','A>run',[call('resolve','src/service/a.ts',{param:true}),call('reject','src/service/a.ts',{param:true}),call('next','src/service/a.ts',{param:true}),call('mystery','',{resolved:false})]);
 check('4.5 adapted: parameter callees (resolve, reject, next) and unresolved callees are not project callees',repoReuseAdapted([fParam],[fParam],{usage,config}).fCandidates===0);
 const loose=repoReuseAdapted([fRoute],[fRoute,gRoute],{usage,config:{...config,genericUsagePct:50}});
 check('4.5 adapted: the generic cut is genericUsagePct from the config (at 50% catchAsync and requireTeamId count again, still under 3 callees)',loose.rule.genericByUsage.length===0&&loose.fCandidates===0);
 const share=usageShares([fDup,gDup,fRoute]);
 check('4.5 adapted: usage shares count project-internal callees per function unit',share.functions===3&&share.names.find(x=>x.name==='validateMonitor').functions===2&&!share.names.some(x=>['Router','get','next'].includes(x.name)),share);
 const s=JSON.parse(fs.readFileSync(path.join(here,'repo_reuse.config.json'),'utf8'));
 check('4.5 adapted: repo_reuse.config.json starts at genericUsagePct 5, ratio 0.8, minCallees 3, minShared 1',s.genericUsagePct===5&&s.ratio===0.8&&s.minCallees===3&&s.minShared===1);
}
{
 const r0=mkReport({});const sel0=buildSelection(r0,seed);
 const z=feedbackV7({report:r0,selection:sel0,arm:'A2',round:'repair'});
 const r1=mkReport({conv:[{convention:'C01_catchAsync',cell:'controller',file:'src/api/c.ts',line:3,small:false}]});
 const one=feedbackV7({report:r1,selection:buildSelection(r1,seed),arm:'A2',round:'repair'});
 check('feedback: "No violations found." only when no item is sent',z.text==='No violations found.\n'&&z.items.length===0&&one.items.length===1&&!one.text.includes('No violations found.'),{z:z.text,one:one.text});
}

// ---------- analyze.mjs: class-level composition_root rows on a fixture ----------
{
 const TSCONFIG=JSON.stringify({compilerOptions:{baseUrl:'.',paths:{'@/*':['./src/*']},strict:false,esModuleInterop:true,module:'commonjs',moduleResolution:'node',noEmit:true,skipLibCheck:true},include:['src']},null,1);
 const snap=(dir,files)=>{fs.rmSync(dir,{recursive:true,force:true});for(const [rel,text] of Object.entries({'tsconfig.json':TSCONFIG,...files})){const p=path.join(dir,'server',rel);fs.mkdirSync(path.dirname(p),{recursive:true});fs.writeFileSync(p,text);}return dir;};
 const MODEL=`import mongoose from 'mongoose';\nexport const XModel = mongoose.model('X', new mongoose.Schema({ a: String }));\n`;
 const REPO=`import { XModel } from './x.model';\nexport interface IXRepository { get(id: string): Promise<unknown>; }\nexport class MongoXRepository implements IXRepository {\n async get(id: string) { return XModel.findById(id); }\n}\nexport class MongoX2Repository implements IXRepository {\n async get(id: string) { return XModel.findOne({ id }); }\n}\n`;
 const start={'src/domain/x/x.model.ts':MODEL,'src/config/services.ts':'export const services = {};\n','src/service/s.ts':'export const s = 1;\n'};
 const now={...start,'src/domain/x/x.repository.mongo.ts':REPO,'src/domain/x/index.ts':`export { MongoX2Repository } from './x.repository.mongo';\n`,
  'src/service/s.ts':`import { MongoXRepository } from '../domain/x/x.repository.mongo';\nimport { MongoX2Repository } from '../domain/x';\nexport class Holder {\n a = new MongoXRepository();\n b = new MongoX2Repository();\n}\n`};
 const d=path.join(path.resolve(work),'cr-class');
 const s0=snap(path.join(d,'s0'),start),s1=snap(path.join(d,'s1'),now);
 const out=path.join(d,'report.json');
 const run=spawnSync(process.execPath,['--max-old-space-size=2048',path.join(here,'analyze.mjs'),s1,s0,out],{encoding:'utf8',timeout:100000,env:{...process.env,CHAIN7_SKIP_CLONES:'1'}});
 if(run.status!==0)throw Error('analyze failed: '+run.stderr.slice(0,1500));
 const rep=JSON.parse(fs.readFileSync(out,'utf8'));
 const rows=rep.compositionRootClassLevel.rows;
 const rs=rows.find(x=>x.source==='src/service/s.ts'),ri=rows.find(x=>x.source==='src/domain/x/index.ts');
 check('analyze: a composition_root import edge is resolved to the imported class only (two classes in one file)',rs&&JSON.stringify(rs.classes)==='["MongoXRepository"]'&&rs.resolution==='import-names',rows);
 check('analyze: an export-declaration edge is resolved to the re-exported class',ri&&JSON.stringify(ri.classes)==='["MongoX2Repository"]',rows);
 check('analyze: the 4.7 keys come last (compositionRootClassLevel, repoReuseAdapted); one class-level row per composition_root finding',JSON.stringify(Object.keys(rep).slice(-2))==='["compositionRootClassLevel","repoReuseAdapted"]'&&rows.length===rep.findings.filter(f=>f.rule==='composition_root').length);
 // The locked recognizer's file-level overlap matches both classes at s.ts; the class-level rows do not.
 const fileLevel=rep.decisionPoints.compositionRootDedupe.filter(x=>x.source==='src/service/s.ts').map(x=>x.targetClass.split('::')[1]).sort();
 check('analyze: the locked file-level overlap (decisionPoints.compositionRootDedupe) matches both classes at s.ts; class-level rows keep them apart',JSON.stringify(fileLevel)==='["MongoX2Repository","MongoXRepository"]',fileLevel);
 // End to end with a hand-made selection: X named, X2 held-out. s.ts row merges into X; X2 is never named.
 const X='src/domain/x/x.repository.mongo.ts::MongoXRepository',X2='src/domain/x/x.repository.mongo.ts::MongoX2Repository';
 const hs={schema:'selection/1',report:{sha256:null},decisionPoint:{named:[X],heldOut:[X2,'src/service/s.ts::Holder']},blockTable:{named:[],heldOut:[]},repoReuse:{named:[],heldOut:[]}};
 const res=feedbackV7({report:rep,selection:hs,arm:'A2',round:'repair'});
 const dpItems=res.items.filter(i=>i.kind==='decisionPoint');
 check('analyze -> feedback: X named gets one decision-point item with the s.ts row merged; held-out X2 is not named in any item',
  dpItems.length===1&&dpItems[0].id===X&&dpItems[0].mergedRuleFindings.some(m=>m.source==='src/service/s.ts')&&!res.text.includes('MongoX2Repository'),{text:res.text,counts:res.counts});
 check('analyze -> feedback: the barrel re-export row of held-out X2 (another site) is suppressed',!res.text.includes('src/domain/x/index.ts')&&res.counts.suppressedRuleFindingsHeldOut>=1,{text:res.text,counts:res.counts});
}

console.log(`${count-failures}/${count} passed`);
process.exit(failures?1:0);
