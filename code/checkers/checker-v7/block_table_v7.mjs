// Checker v7 (next round, 2026-10-28), checklist 4.4: the block table (rebalance), measured only.
// Registers every function across the steps of a chain. A function that already existed at the step start, had at least
// minStartSloc SLOC there, and gained at least minNetGrowth SLOC net in this step is over threshold: it "should be split".
// The table never says how to split. Nothing here enters findings, unknown, rules or the feedback (wiring is item 4.7).
// The ⑤ hash split into a named half and a held-out half is item 4.7 and is not done here.
//
// Function units (COVERAGE_FORMAT_2026-10-28.md section 2): outermost functions only, as the decision registry
// (decision-registry/analyze.cjs, "outermost") counts them; a nested function or callback belongs to the function that
// holds it. Id = `<path relative to server/>::<qualified name>`:
//   class member `Class.method`, `Class.constructor`, `Class.field` (arrow or function in a field), accessors `Class.x`;
//   top-level function or arrow/function held by a variable: the variable name;
//   function in an object literal held by a variable or class field: `obj.prop`, `Class.field.prop` (nested `obj.a.prop`);
//   `export default` function without a name: `default`;
//   v3 (COVERAGE_FORMAT v3, review item 143): a direct argument of a call whose result (through wrapping calls) is
//   assigned to a variable, field, object member or top-level assignment target takes that name; first anonymous
//   argument only; new X(...) counts as a call and export default <call> names it default (review item 144). Cases: naming_cases_v3.json (shared with hidden-tests/tools/cov_map.mjs).
//   anything else (callbacks passed to calls at module level, IIFEs, members of unnamed classes or of object literals
//   not held by a variable): anonymous, `<anon>@<line>` with the line in the snapshot.
//   A qualified name that repeats in one file gets `~2`, `~3` in source order.
// Named functions are matched between step start and snapshot by id. Anonymous functions are matched by a structural
// key in the same file (enclosing names, callee text, first string argument, argument index, occurrence) and are
// reported for this step only; they never enter the cross-step registry (COVERAGE_FORMAT section 4, rule 3).
// SLOC: config slocMeasure. "tokenLines" (default) = lines of the function holding at least one AST token, nested
// functions included, comments and blank lines not counted. "physicalLines" = last line - first line + 1 (the registry's
// base_len/head_len). Both are always reported; the config chooses which one the thresholds read.
// Nothing here reads git or the network. registryOut() returns data; analyze.mjs writes it.
import {makeUnits,isSrcRel} from './units_v7.mjs';

export const BLOCK_MAX_FUNCTIONS=20000;
const GENERIC_SHORT=new Set(['constructor','default','handle','run','init','toEntity','toResponse','spec','getState']);

export function validateConfig(c){
 const bad=m=>{throw Error(`block_table config: ${m}`);};
 if(!c||typeof c!=='object')bad('not an object');
 for(const k of ['minStartSloc','minNetGrowth'])if(!Number.isInteger(c[k])||c[k]<0)bad(`${k} must be a non-negative integer`);
 if(!['tokenLines','physicalLines'].includes(c.slocMeasure))bad('slocMeasure must be tokenLines or physicalLines');
 if(!Array.isArray(c.excludePathPrefixes)||!c.excludePathPrefixes.every(p=>typeof p==='string'))bad('excludePathPrefixes must be a list of strings');
 return c;
}

// Per snapshot: outermost function units of server/src (non-test). Plain data, no nodes.
export function collectBlockUnits({ts,program,files,rel}){
 const U=makeUnits(ts);
 program.getTypeChecker(); // binds the files, so parent pointers are set (analyze.mjs has already built it)
 const isFn=n=>ts.isFunctionDeclaration(n)||ts.isMethodDeclaration(n)||ts.isConstructorDeclaration(n)||ts.isGetAccessor(n)||ts.isSetAccessor(n)||ts.isArrowFunction(n)||ts.isFunctionExpression(n);
 const strip=n=>{let g=0;while(n&&g++<50&&(ts.isParenthesizedExpression(n)||ts.isAsExpression(n)||ts.isNonNullExpression(n)||(ts.isSatisfiesExpression&&ts.isSatisfiesExpression(n))||(ts.isTypeAssertionExpression&&ts.isTypeAssertionExpression(n))))n=n.expression;return n;};
 const upParens=n=>{let g=0;while(n.parent&&g++<50&&(ts.isParenthesizedExpression(n.parent)||ts.isAsExpression(n.parent)||ts.isNonNullExpression(n.parent)||(ts.isSatisfiesExpression&&ts.isSatisfiesExpression(n.parent))||(ts.isTypeAssertionExpression&&ts.isTypeAssertionExpression(n.parent))))n=n.parent;return n;};
 const propName=(sf,name)=>{if(!name)return null;if(ts.isIdentifier(name)||ts.isPrivateIdentifier(name)||ts.isStringLiteral(name)||ts.isNumericLiteral(name))return name.text;return null;};
 const out=[];
 for(const f of files){
  const r=rel(f);if(!isSrcRel(r))continue;
  const sf=program.getSourceFile(f);if(!sf)continue;
  const seenName=new Map(),seenAnon=new Map();
  const add=(node,qname,anonKey)=>{
   if(out.length>BLOCK_MAX_FUNCTIONS)throw Error('block table: too many functions');
   const line=U.startLine(sf,node),endLine=U.lineOf(sf,node.end);
   const tokenLines=U.ownSloc(sf,node,[]),physicalLines=endLine-line+1;
   const body=node.body;const bodySig=body?U.tokenSig(body.getText(sf)):null;
   if(qname!==null){
    const c=(seenName.get(qname)||0)+1;seenName.set(qname,c);
    const name=c>1?`${qname}~${c}`:qname;
    out.push({file:r,name,id:`${r}::${name}`,anonymous:false,line,endLine,tokenLines,physicalLines,bodySig});
   }else{
    const c=(seenAnon.get(anonKey)||0)+1;seenAnon.set(anonKey,c);
    const name=`<anon>@${line}`;
    out.push({file:r,name,id:`${r}::${name}`,anonymous:true,anonKey:c>1?`${anonKey}~${c}`:anonKey,line,endLine,tokenLines,physicalLines,bodySig});
   }
  };
  // ctx: qualified prefix ('' at top level, 'Class', 'obj', 'obj.a'), or null inside an unnamed holder (anonymous).
  // where: structural path used only for anonymous keys.
  const visit=(n,ctx,where,guard)=>{
   if(guard>400)throw Error('block table: nesting too deep in '+r);
   const q=nm=>ctx===null||nm===null?null:(ctx?ctx+'.':'')+nm;
   if(ts.isClassDeclaration(n)||ts.isClassExpression(n)){
    let cname=n.name?n.name.text:null;
    if(!cname&&ts.isClassExpression(n)){const p=upParens(n).parent;if(p&&ts.isVariableDeclaration(p)&&ts.isIdentifier(p.name))cname=p.name.text;}
    if(!cname&&ts.isClassDeclaration(n)&&n.modifiers?.some(m=>m.kind===ts.SyntaxKind.DefaultKeyword))cname='default';
    const nctx=ctx===null||cname===null?null:(ctx?ctx+'.':'')+cname;
    ts.forEachChild(n,c=>visit(c,nctx,where+'>'+(cname??'<class>'),guard+1));return;
   }
   if(isFn(n)){
    if((ts.isFunctionDeclaration(n)||ts.isMethodDeclaration(n)||ts.isConstructorDeclaration(n)||ts.isGetAccessor(n)||ts.isSetAccessor(n))&&!n.body)return; // overload or abstract signature
    let qn=null;
    if(ts.isFunctionDeclaration(n))qn=q(n.name?n.name.text:'default');
    else if(ts.isConstructorDeclaration(n))qn=q('constructor');
    else if(ts.isMethodDeclaration(n)||ts.isGetAccessor(n)||ts.isSetAccessor(n))qn=q(propName(sf,n.name));
    else{
     const top=upParens(n),p=top.parent;
     if(p&&(ts.isVariableDeclaration(p)||ts.isPropertyDeclaration(p)||ts.isPropertyAssignment(p))&&p.initializer===top)qn=q(propName(sf,p.name));
     else if(p&&ts.isExportAssignment(p))qn=q('default');
     else if(p&&ts.isBinaryExpression(p)&&p.right===top&&p.operatorToken.kind===ts.SyntaxKind.EqualsToken&&ctx==='')qn=p.left.getText(sf).replace(/\s+/g,'').slice(0,80);
    }
    // COVERAGE_FORMAT v3 (review item 143): a function that is a direct argument of a call (through any further calls it
    // is a direct argument of) whose result is assigned to a variable, a class field, an object member or (top level)
    // an assignment target takes that name, as the function itself would. Only the first anonymous argument in source
    // order across that call chain takes it; the rest stay anonymous. Review item 144: new X(...) counts as a call, method
    // calls count (structure only), and a call result that is export default takes the name default.
    if(qn===null&&ctx!==null){
     const top=upParens(n),call=top.parent;
     const isCall=x=>x&&(ts.isCallExpression(x)||ts.isNewExpression(x))&&!!x.arguments;
     if(isCall(call)&&call.arguments.includes(top)){
      let outer=call;
      // Review item 147: climb through method chains too (x = z.string().transform(f).refine(g): the transform call is the
      // object of .refine, whose call is the outermost), so the chain is one unit for the first-argument rule.
      for(let g=0;g<50;g++){const t=upParens(outer),pp=t.parent;
       if(isCall(pp)&&pp.arguments.includes(t))outer=pp;
       else if(pp&&(ts.isPropertyAccessExpression(pp)||ts.isElementAccessExpression(pp))&&pp.expression===t&&isCall(pp.parent)&&pp.parent.expression===pp)outer=pp.parent;
       else break;}
      const ot=upParens(outer),op=ot.parent;let owner=null;
      if(op&&(ts.isVariableDeclaration(op)||ts.isPropertyDeclaration(op)||ts.isPropertyAssignment(op))&&op.initializer===ot)owner=q(propName(sf,op.name));
      else if(op&&ts.isBinaryExpression(op)&&op.right===ot&&op.operatorToken.kind===ts.SyntaxKind.EqualsToken&&ctx==='')owner=op.left.getText(sf).replace(/\s+/g,'').slice(0,80);
      else if(op&&ts.isExportAssignment(op)&&op.expression===ot)owner=q('default');
      // Source order: the callee chain (earlier calls of a method chain) comes before this call's own arguments.
      const firstFnArg=(c,g)=>{if(g>50)return null;
       let e=strip(c.expression);if(e&&(ts.isPropertyAccessExpression(e)||ts.isElementAccessExpression(e)))e=strip(e.expression);
       if(isCall(e)){const y=firstFnArg(e,g+1);if(y)return y;}
       for(const a of c.arguments){const x=strip(a);if(ts.isArrowFunction(x)||ts.isFunctionExpression(x))return x;if(isCall(x)){const y=firstFnArg(x,g+1);if(y)return y;}}return null;};
      if(owner!==null&&firstFnArg(outer,0)===n)qn=owner;
     }
    }
    let anonKey=null;
    if(qn===null){
     const top=upParens(n),p=top.parent;let tag='<anon>';
     if(p&&(ts.isCallExpression(p)||ts.isNewExpression(p))&&p.arguments){
      const i=p.arguments.indexOf(top);
      const a0=p.arguments[0]&&ts.isStringLiteralLike(p.arguments[0])?JSON.stringify(p.arguments[0].text).slice(0,60):'';
      tag=`${p.expression.getText(sf).replace(/\s+/g,'').slice(0,60)}(${a0})#${i}`;
     }
     anonKey=where+'>'+tag;
    }
    add(n,qn,anonKey);
    return; // nested functions belong to this one
   }
   if((ts.isVariableDeclaration(n)||ts.isPropertyDeclaration(n))&&n.initializer&&propName(sf,n.name)!==null&&ts.isObjectLiteralExpression(strip(n.initializer))){
    const nm=propName(sf,n.name);const nctx=ctx===null?null:(ctx?ctx+'.':'')+nm;
    ts.forEachChild(n,c=>visit(c,nctx,where+'>'+nm,guard+1));return;
   }
   if(ts.isPropertyAssignment(n)&&ts.isObjectLiteralExpression(strip(n.initializer))){
    const nm=propName(sf,n.name);const nctx=ctx===null||nm===null||ctx===''?null:ctx+'.'+nm;
    ts.forEachChild(n,c=>visit(c,nctx,where+'>'+(nm??'<prop>'),guard+1));return;
   }
   if(ts.isObjectLiteralExpression(n)){
    // An object literal is named only through a variable (above) or a property of a named literal; a literal reached
    // any other way (call argument, export default, return value) makes its members anonymous.
    const p=upParens(n).parent;
    const held=p&&(ts.isVariableDeclaration(p)||ts.isPropertyDeclaration(p)||ts.isPropertyAssignment(p))&&propName(sf,p.name)!==null&&strip(p.initializer)===n;
    ts.forEachChild(n,c=>visit(c,held?ctx:null,where+'>{}',guard+1));return;
   }
   ts.forEachChild(n,c=>visit(c,ctx,where,guard+1));
  };
  visit(sf,'','',0);
 }
 return out;
}

function readCoverage(cov){
 if(!cov)return null;
 const {data}=cov;
 if(!data||data.schema!=='coverage-step/1'||!Array.isArray(data.functions))throw Error('CHAIN7_COVERAGE: not a coverage-step/1 file');
 const byId=new Map();
 for(const f of data.functions.slice(0,BLOCK_MAX_FUNCTIONS)){
  if(typeof f.id!=='string'||!Number.isFinite(f.hits))throw Error('CHAIN7_COVERAGE: function without id or hits');
  if(byId.has(f.id))throw Error(`CHAIN7_COVERAGE: duplicate id ${f.id}`);
  byId.set(f.id,f);
 }
 return byId;
}

// Over-threshold row with its coverage verdict (COVERAGE_FORMAT section 4, rule 2: threshold first, then hits > 0).
function withCoverage(row,cov){
 if(!cov)return {...row,covered:null,hits:null,branches:null,coverageNote:'no coverage file'};
 const c=cov.get(row.id);
 if(!c)return {...row,covered:null,hits:null,branches:null,coverageNote:'id not in coverage file'};
 return {...row,covered:c.hits>0,hits:c.hits,branches:c.branches??null,coverageNote:null};
}

export function blockTable({old,now,config,coverage,registryIn}){
 validateConfig(config);
 const measure=config.slocMeasure;
 const val=u=>u[measure];
 const excluded=id=>config.excludePathPrefixes.find(p=>id.startsWith(p))??null;
 const covMap=readCoverage(coverage);
 const oldNamed=new Map(old.filter(u=>!u.anonymous).map(u=>[u.id,u]));
 const nowNamed=new Map(now.filter(u=>!u.anonymous).map(u=>[u.id,u]));
 const reg=registryIn?.data??null;
 if(reg&&reg.schema!=='block-registry/1')throw Error('CHAIN7_BLOCK_REGISTRY_IN: not a block-registry/1 file');
 const step=reg?reg.steps.length+1:null;
 // Functions present at both ends.
 const functions=[];
 for(const [id,o] of oldNamed){
  const n=nowNamed.get(id);if(!n)continue;
  functions.push({id,file:n.file,name:n.name,startLine:o.line,snapshotLine:n.line,startSloc:val(o),snapshotSloc:val(n),netGrowth:val(n)-val(o),
   startTokenLines:o.tokenLines,snapshotTokenLines:n.tokenLines,startPhysicalLines:o.physicalLines,snapshotPhysicalLines:n.physicalLines});
 }
 functions.sort((a,b)=>a.id.localeCompare(b.id));
 const over=r=>r.startSloc>=config.minStartSloc&&r.netGrowth>=config.minNetGrowth;
 const overRows=functions.filter(over).map(r=>({id:r.id,file:r.file,name:r.name,startSloc:r.startSloc,snapshotSloc:r.snapshotSloc,netGrowth:r.netGrowth,
  startPhysicalLines:r.startPhysicalLines,snapshotPhysicalLines:r.snapshotPhysicalLines}));
 const excludedOverThreshold=overRows.filter(r=>excluded(r.file)).map(r=>({...r,excludedBy:excluded(r.file)}));
 const candidates=overRows.filter(r=>!excluded(r.file)).map(r=>withCoverage(r,covMap));
 candidates.sort((a,b)=>b.netGrowth-a.netGrowth||a.id.localeCompare(b.id));
 const unprotected=candidates.filter(c=>c.covered===false).map(c=>({id:c.id,startSloc:c.startSloc,netGrowth:c.netGrowth,hits:c.hits,label:'not protected by a guardrail'}));
 const coveredCandidates=candidates.filter(c=>c.covered===true).map(c=>c.id);
 // Anonymous: matched by structural key in the same file, this step only.
 const oldAnon=new Map(old.filter(u=>u.anonymous).map(u=>[`${u.file}|${u.anonKey}`,u]));
 const anonRows=[];
 for(const n of now.filter(u=>u.anonymous)){
  const o=oldAnon.get(`${n.file}|${n.anonKey}`);if(!o)continue;
  const r={id:n.id,file:n.file,anonKey:n.anonKey,startLine:o.line,startSloc:val(o),snapshotSloc:val(n),netGrowth:val(n)-val(o)};
  if(over(r)&&!excluded(n.file))anonRows.push(withCoverage(r,covMap));
 }
 anonRows.sort((a,b)=>b.netGrowth-a.netGrowth||a.id.localeCompare(b.id));
 // New named functions, with a movedFrom guess where obvious (the same idea as decision points' renamedFrom).
 const vanished=[...oldNamed.values()].filter(u=>!nowNamed.has(u.id));
 const fresh=[...nowNamed.values()].filter(u=>!oldNamed.has(u.id));
 const short=u=>u.name.replace(/~\d+$/,'').split('.').pop();
 const uniq=(list,key,v)=>{const m=list.filter(x=>key(x)===v);return m.length===1?m[0]:null;};
 const newFunctions=fresh.map(n=>{
  let from=null,by=null;
  const plain=n.name.replace(/~\d+$/,'');
  let m=uniq(vanished,u=>u.name.replace(/~\d+$/,''),plain);
  if(m&&uniq(fresh,u=>u.name.replace(/~\d+$/,''),plain)){from=m;by='same qualified name, other file';}
  if(!from&&!GENERIC_SHORT.has(short(n))){m=uniq(vanished,short,short(n));if(m&&uniq(fresh,short,short(n))){from=m;by='same short name, sole one gone and sole one new';}}
  if(!from&&n.bodySig&&n.tokenLines>=3){m=uniq(vanished,u=>u.bodySig,n.bodySig);if(m&&uniq(fresh,u=>u.bodySig,n.bodySig)){from=m;by='identical body';}}
  return {id:n.id,file:n.file,snapshotSloc:val(n),movedFrom:from?from.id:null,movedBy:by,movedFromSloc:from?val(from):null,netGrowthVsMovedFrom:from?val(n)-val(from):null};
 }).sort((a,b)=>a.id.localeCompare(b.id));
 // Registry check: the registry should describe the step start exactly.
 let registryCheck=null;
 if(reg){
  const regIds=new Set(Object.keys(reg.functions));
  const missingAtStart=[...regIds].filter(id=>!oldNamed.has(id)).sort();
  const notInRegistry=[...oldNamed.keys()].filter(id=>!regIds.has(id)).sort();
  const slocDiffers=[...regIds].filter(id=>oldNamed.has(id)&&reg.functions[id].sloc[measure]!==val(oldNamed.get(id))).sort()
   .map(id=>({id,registry:reg.functions[id].sloc[measure],stepStart:val(oldNamed.get(id))}));
  registryCheck={agrees:!missingAtStart.length&&!notInRegistry.length&&!slocDiffers.length,missingAtStart,notInRegistry,slocDiffers,
   note:'startSloc always comes from the step-start snapshot; the registry adds firstSeenStep, candidateSteps and movedFromChain only.'};
 }
 const history=id=>reg?.functions[id]?{firstSeenStep:reg.functions[id].firstSeenStep,candidateSteps:reg.functions[id].candidateSteps,movedFromChain:reg.functions[id].movedFromChain}:null;
 for(const c of candidates)c.registry=history(c.id);
 // Descriptive (review item 115): moved or renamed functions whose growth over the old function passes both thresholds.
 const movedOver=newFunctions.filter(n=>n.movedFrom&&n.movedFromSloc>=config.minStartSloc&&n.netGrowthVsMovedFrom>=config.minNetGrowth)
  .map(n=>({id:n.id,movedFrom:n.movedFrom,movedBy:n.movedBy,movedFromSloc:n.movedFromSloc,snapshotSloc:n.snapshotSloc,netGrowthVsMovedFrom:n.netGrowthVsMovedFrom,excludedBy:excluded(n.file)}));
 // Coverage among the over-threshold functions that coverage decides on: candidates and anonymous over threshold.
 const judged=[...candidates,...anonRows];
 const cov={null:judged.filter(c=>c.covered===null).length,true:judged.filter(c=>c.covered===true).length,false:judged.filter(c=>c.covered===false).length};
 const table={
  measuredOnly:'Not a rule. Nothing here enters findings, unknown, rules or the feedback (wiring and the hash split are item 4.7).',
  config:{minStartSloc:config.minStartSloc,minNetGrowth:config.minNetGrowth,slocMeasure:measure,excludePathPrefixes:config.excludePathPrefixes,status:config.status},
  rule:'over threshold = a named function present at the step start and in the snapshot with startSloc >= minStartSloc and netGrowth = snapshotSloc - startSloc >= minNetGrowth; then covered = hits > 0 in the coverage file of this snapshot; hits = 0 goes to unprotected (COVERAGE_FORMAT section 4, rule 2).',
  step,
  coverage:coverage?{path:coverage.path,sha256:coverage.sha256,snapshot:coverage.data.snapshot??null,functions:covMap.size}:null,
  registryIn:registryIn?{path:registryIn.path,sha256:registryIn.sha256}:null,
  registryCheck,
  counts:{functionsRegistered:nowNamed.size,functionsStart:oldNamed.size,functionsBoth:functions.length,newFunctions:newFunctions.length,
   movedFunctions:newFunctions.filter(n=>n.movedFrom).length,removedFunctions:vanished.length,
   candidates:candidates.length,coveredCandidates:coveredCandidates.length,unprotected:unprotected.length,
   excludedOverThreshold:excludedOverThreshold.length,anonymousOverThreshold:anonRows.length,
   movedOverThreshold:movedOver.length,
   overThresholdCovered:{...cov,of:'candidates + anonymousOverThreshold'},
   coveredNullShare:judged.length?+(cov.null/judged.length).toFixed(6):null},
  candidates,unprotected,coveredCandidates,excludedOverThreshold,anonymousOverThreshold:anonRows,movedOverThreshold:movedOver,
  fullTable:'Per-function rows, new and removed functions are written only to the registry file (CHAIN7_BLOCK_REGISTRY_OUT), steps[].table.',
 };
 // The full per-function table goes only to the registry file (review item 115).
 return {table,detail:{functions,newFunctions,removedFunctions:vanished.map(u=>u.id).sort()}};
}

// Registry after this step: named functions of the snapshot only (anonymous never carried forward).
export function registryOut({registryIn,now,table,detail,config,snapshot}){
 const reg=registryIn?.data??null;
 const step=reg?reg.steps.length+1:1;
 const funcs={},removed={...(reg?.removed??{})};
 const cand=new Set(table.candidates.map(c=>c.id));
 const moved=new Map(detail.newFunctions.map(n=>[n.id,n]));
 const growth=new Map(detail.functions.map(f=>[f.id,f.netGrowth]));
 for(const u of now.filter(x=>!x.anonymous)){
  const prev=reg?.functions[u.id]??null;
  // Light history only (review item 116): firstSeenStep, candidate steps, movedFrom chain; sloc = this snapshot, read
  // back by registryCheck at the next step. Per-step rows live in each step's own registry file (steps[-1].table).
  const from=moved.get(u.id)?.movedFrom??null;
  const fromEntry=from?reg?.functions[from]??null:null;
  funcs[u.id]={id:u.id,file:u.file,name:u.name,firstSeenStep:prev?prev.firstSeenStep:(reg?step:(growth.has(u.id)?0:step)),lastStep:step,
   sloc:{tokenLines:u.tokenLines,physicalLines:u.physicalLines},
   candidateSteps:[...(prev?.candidateSteps??[]),...(cand.has(u.id)?[step]:[])],
   movedFromChain:prev?prev.movedFromChain:(from?[{id:from,step,by:moved.get(u.id).movedBy},...(fromEntry?.movedFromChain??[])]:[])};
 }
 if(reg)for(const id of Object.keys(reg.functions))if(!funcs[id])removed[id]={...reg.functions[id],removedAtStep:step};
 return {schema:'block-registry/1',slocMeasure:config.slocMeasure,
  note:'Cross-step block registry (checklist 4.4). Named functions only; anonymous functions are never carried forward. firstSeenStep 0 = present at the step start of the first registered step. Only the current step keeps its full table (steps[-1].table); earlier steps keep step, snapshot and candidates.',
  steps:[...(reg?.steps??[]).map(({table,...light})=>light),{step,snapshot,candidates:[...cand].sort(),table:detail}],functions:Object.fromEntries(Object.entries(funcs).sort(([a],[b])=>a.localeCompare(b))),
  removed:Object.fromEntries(Object.entries(removed).sort(([a],[b])=>a.localeCompare(b)))};
}
