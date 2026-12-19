// Checklist 4.3: structural decision-point recognizer (definition: next-round/DECISION_POINT_DEFINITION_2026-10-28.md, v3,
// sha256 d0bfe652...; v3 adds 3(b) one level, 3(c), kind controller, object-type alias for D1, dedupe by file + class).
// v4 (sha256 42e55e0b...): 3(c) also one level down, through property members of object types (review item 108).
// v5 (sha256 a169f615...): member forms (optional; unions of C or its interfaces with undefined/null) and D3 reads those
// members too (review item 110).
// v6 (sha256 d548134b...): D3 skips members of object types declared under src/config/ (review item 112).
// Measures only. Nothing here enters findings, unknown, rules or the feedback (wiring is checklist 4.7).
// Two parts:
//  collectDecisionClasses(): per snapshot, every class declaration under server/src with what the rules need
//    (implemented interfaces resolved, constructor-parameter and field types resolved, exclusion facts), plus route calls.
//  decisionPoints(): compares the step start and the snapshot and judges D1, D2, D3 per decision point.
// Ids follow COVERAGE_FORMAT section 2: `<path relative to server/>::<ClassName>`.
import {isSrcRel} from './units_v7.mjs';

export const DP_SCHEMA='decision-points/1';
export const REPO_IFACE_RE=/^I[A-Za-z0-9]+Repository$/;
export const REPO_OR_SERVICE_IFACE_RE=/^I[A-Za-z0-9]+(Repository|Service)$/;
export const SERVICE_IFACE_RE=/^I[A-Za-z0-9]+Service$/;
const ROUTE_METHODS=new Set(['get','post','put','patch','delete','options','head','all']);
const MAX_CLASSES=20000,MAX_DEPS=500,MAX_ROUTES=20000;
const under=(s,ps)=>ps.some(p=>s.startsWith(p));

export function collectDecisionClasses({ts,program,tc,files,rel}){
 const alias=s=>{try{if(s?.flags&ts.SymbolFlags.Alias)s=tc.getAliasedSymbol(s);}catch{}return s;};
 const lineOf=n=>n.getSourceFile().getLineAndCharacterOfPosition(n.getStart()).line+1;
 const declInfo=d=>{
  const kind=ts.isInterfaceDeclaration(d)?'interface':ts.isClassDeclaration(d)?'class':ts.isTypeAliasDeclaration(d)?'type':'other';
  const row={name:d.name?.text??null,file:rel(d.getSourceFile().fileName),kind};
  // v3 D1: a type alias counts as an interface only when it is an object type (type X = { ... }).
  if(kind==='type')row.objectType=ts.isTypeLiteralNode(d.type);
  return row;
 };
 // v3 3(b): members of an object type (interface or type literal), one level, no recursion. Property signatures with a
 // type annotation; inherited interface members are not followed.
 function membersOf(nodes){
  const out=[];
  for(const m of nodes||[]){
   if(!ts.isPropertySignature(m)||!m.type)continue;
   const refs=[];refsOfTypeNode(m.type,refs,false);
   for(const r of refs)out.push({member:m.name.getText(),...r});
  }
  return out;
 }
 const withMembers=(d,row)=>{
  if(ts.isInterfaceDeclaration(d))row.members=membersOf(d.members);
  else if(ts.isTypeAliasDeclaration(d)&&ts.isTypeLiteralNode(d.type))row.members=membersOf(d.type.members);
  return row;
 };
 // Declarations a type position refers to. Declared annotation first (unions and parentheses unwrapped); otherwise the
 // type the compiler infers (for example a parameter whose default is `new C()` with no annotation).
 function refsOfTypeNode(t,out,members=true){
  if(!t)return;
  if(ts.isParenthesizedTypeNode(t))return refsOfTypeNode(t.type,out,members);
  if(ts.isUnionTypeNode(t)||ts.isIntersectionTypeNode(t)){for(const x of t.types)refsOfTypeNode(x,out,members);return;}
  if(ts.isTypeReferenceNode(t)){
   const text=t.typeName.getText().split('.').pop();
   let s=null;try{s=alias(tc.getSymbolAtLocation(t.typeName));}catch{}
   const d=(s?.declarations||[]).find(x=>ts.isInterfaceDeclaration(x)||ts.isClassDeclaration(x)||ts.isTypeAliasDeclaration(x));
   out.push(d?(members?withMembers(d,{...declInfo(d),text}):{...declInfo(d),text}):{name:text,file:null,kind:'unresolved',text});
  }
  else if(ts.isTypeLiteralNode(t)){const row={name:'<type literal>',file:rel(t.getSourceFile().fileName),kind:'typeLiteral',text:''};if(members)row.members=membersOf(t.members);out.push(row);}
 }
 function refsOfType(type,out,depth=0){
  if(!type||depth>3)return;
  if(type.isUnion?.()||type.isIntersection?.()){for(const x of type.types)refsOfType(x,out,depth+1);return;}
  const s=type.aliasSymbol||type.getSymbol?.();
  const d=(s?.declarations||[]).find(x=>ts.isInterfaceDeclaration(x)||ts.isClassDeclaration(x)||ts.isTypeAliasDeclaration(x));
  if(d)out.push(withMembers(d,{...declInfo(d),text:d.name?.text??''}));
 }
 function depOf(node,where){
  const refs=[];let typeSource='declared';
  if(node.type)refsOfTypeNode(node.type,refs);
  else{typeSource='inferred';try{refsOfType(tc.getTypeAtLocation(node.name),refs);}catch{}}
  return {where,name:node.name.getText(),line:lineOf(node),typeSource,typeText:node.type?node.type.getText().replace(/\s+/g,' ').slice(0,200):null,refs};
 }
 function extendsError(cl){
  // Walks the base-class chain through the checker; also accepts a syntactic `extends Error` when the checker gives no base.
  const ext=(cl.heritageClauses||[]).find(h=>h.token===ts.SyntaxKind.ExtendsKeyword);
  if(!ext)return false;
  if(ext.types.some(t=>t.expression.getText()==='Error'))return true;
  try{
   let type=tc.getTypeAtLocation(cl);
   for(let i=0;i<20&&type;i++){
    const bases=tc.getBaseTypes?.(type)||[];if(!bases.length)return false;
    type=bases[0];const n=(type.getSymbol?.()||type.symbol)?.getName();if(n==='Error')return true;
   }
  }catch{}
  return false;
 }
 // v4 3(c): property members of object types (interface declarations and type literals) in non-test src/ whose type is
 // exactly a type reference (parenthesized allowed). Arrays, function types, unions and generic wrappers such as
 // Promise<C> are not references to C. A type literal nested inside another object type's member is a second level
 // and is skipped.
 const nestedLiteral=n=>{for(let q=n.parent;q;q=q.parent){if(ts.isPropertySignature(q))return true;if(ts.isStatement(q)||ts.isClassElement(q)||ts.isParameter(q)||ts.isVariableDeclaration(q))return false;}return false;};
 function memberTypeRefs(owner,ownerName,file,out){
  for(const m of owner.members||[]){
   if(!ts.isPropertySignature(m)||!m.type)continue;
   // v5 member forms: optional members count (the ? is not part of the type); a union counts when its parts other than
   // undefined and null are all type references. Matching (all parts C or C's interfaces) is done per C in decisionPoints.
   const strip=t=>{while(ts.isParenthesizedTypeNode(t))t=t.type;return t;};
   const t=strip(m.type);
   const isNullish=x=>x.kind===ts.SyntaxKind.UndefinedKeyword||(ts.isLiteralTypeNode(x)&&x.literal.kind===ts.SyntaxKind.NullKeyword);
   const parts=ts.isUnionTypeNode(t)?t.types.map(strip).filter(x=>!isNullish(x)):[t];
   if(!parts.length||!parts.every(x=>ts.isTypeReferenceNode(x)))continue;
   const refs=[];
   for(const x of parts){
    let s=null;try{s=alias(tc.getSymbolAtLocation(x.typeName));}catch{}
    const d=(s?.declarations||[]).find(y=>ts.isInterfaceDeclaration(y)||ts.isClassDeclaration(y)||ts.isTypeAliasDeclaration(y));
    refs.push(d?declInfo(d):{name:x.typeName.getText(),file:null,kind:'unresolved'});
   }
   out.push({file,owner:ownerName,member:m.name.getText(),line:lineOf(m),optional:!!m.questionToken,union:ts.isUnionTypeNode(t),typeText:m.type.getText().replace(/\s+/g,' ').slice(0,200),refs});
  }
 }
 const classes=[],routes=[],memberRefs=[];
 for(const f of files){
  const sf=program.getSourceFile(f);if(!sf)continue;
  const file=rel(f);
  (function visit(n){
   if(isSrcRel(file)&&memberRefs.length<MAX_ROUTES){
    if(ts.isInterfaceDeclaration(n))memberTypeRefs(n,n.name.text,file,memberRefs);
    else if(ts.isTypeLiteralNode(n)&&!nestedLiteral(n))memberTypeRefs(n,(ts.isTypeAliasDeclaration(n.parent)?n.parent.name.text:'<type literal>')+'@'+lineOf(n),file,memberRefs);
   }
   if(ts.isClassDeclaration(n)&&n.name&&classes.length<MAX_CLASSES){
    const mods=ts.getModifiers?ts.getModifiers(n)||[]:n.modifiers||[];
    let ambient=mods.some(m=>m.kind===ts.SyntaxKind.DeclareKeyword);
    for(let p=n.parent;p&&!ambient;p=p.parent)if(ts.isModuleDeclaration(p)&&(ts.getModifiers?ts.getModifiers(p)||[]:p.modifiers||[]).some(m=>m.kind===ts.SyntaxKind.DeclareKeyword))ambient=true;
    const impl=(n.heritageClauses||[]).filter(h=>h.token===ts.SyntaxKind.ImplementsKeyword).flatMap(h=>h.types.map(t=>{
     const text=t.expression.getText().split('.').pop();
     let s=null;try{s=alias(tc.getSymbolAtLocation(t.expression));}catch{}
     const d=(s?.declarations||[]).find(x=>ts.isInterfaceDeclaration(x)||ts.isTypeAliasDeclaration(x)||ts.isClassDeclaration(x));
     return d?{...declInfo(d),text,line:lineOf(t)}:{name:text,file:null,kind:'unresolved',text,line:lineOf(t)};
    }));
    const members=n.members.filter(m=>!ts.isSemicolonClassElement(m)&&!ts.isIndexSignatureDeclaration(m));
    const isStatic=m=>(ts.getModifiers?ts.getModifiers(m)||[]:m.modifiers||[]).some(x=>x.kind===ts.SyntaxKind.StaticKeyword);
    const deps=[];
    for(const m of n.members){
     if(deps.length>=MAX_DEPS)break;
     if(ts.isConstructorDeclaration(m))for(const p of m.parameters)if(ts.isIdentifier(p.name))deps.push(depOf(p,'constructorParameter'));
     if(ts.isPropertyDeclaration(m)&&!isStatic(m)&&(ts.isIdentifier(m.name)||ts.isPrivateIdentifier(m.name)))deps.push(depOf(m,'field'));
    }
    classes.push({file,name:n.name.text,id:`${file}::${n.name.text}`,key:`${file}:${n.name.text}`,line:lineOf(n),
     test:!isSrcRel(file),ambient,extendsError:extendsError(n),
     staticOnly:members.length>0&&members.every(m=>!ts.isConstructorDeclaration(m)&&isStatic(m)),
     implements:impl,deps,
     memberNames:members.map(m=>m.name?.getText?.()||(ts.isConstructorDeclaration(m)?'constructor':'')).filter(Boolean)});
   }
   // Route calls for the descriptive new-route count: <x>.get|post|...('/literal', ...).
   if(ts.isCallExpression(n)&&ts.isPropertyAccessExpression(n.expression)&&ROUTE_METHODS.has(n.expression.name.text)&&routes.length<MAX_ROUTES){
    const a=n.arguments[0];
    if(a&&(ts.isStringLiteral(a)||ts.isNoSubstitutionTemplateLiteral(a))&&a.text.startsWith('/')&&n.arguments.length>=2&&isSrcRel(file))
     routes.push({file,method:n.expression.name.text,path:a.text,line:lineOf(n)});
   }
   ts.forEachChild(n,visit);
  })(sf);
 }
 return {classes,routes,memberRefs};
}

// Contract names (review item 102): env CHAIN7_CONTRACT_NAMES = path of a JSON list of class names (the chain's
// publicInterfaces names of steps 1..k), or {"names": [...]}. Absent: null, and contractNamed is null everywhere.
export function readContractNames(fs,env){
 const p=env.CHAIN7_CONTRACT_NAMES;if(!p)return null;
 const raw=JSON.parse(fs.readFileSync(p,'utf8'));
 const list=Array.isArray(raw)?raw:raw?.names;
 if(!Array.isArray(list)||!list.every(x=>typeof x==='string'))throw Error('CHAIN7_CONTRACT_NAMES must name a JSON list of strings or {"names": [...]}');
 return {path:p,names:[...new Set(list)].sort()};
}

// old, now: scan() results (with .dp from collectDecisionClasses, .news, .modelCalls, .classes, .exports, .files).
export function decisionPoints({old,now,findings,crootAllowed,repoSearch,notRepo,domainOf,contract}){
 const CONFIG='src/config/',DB='src/db/';
 const queryClasses=new Set(now.modelCalls.map(c=>c.class).filter(Boolean));
 const recognized=new Set(now.classes.filter(c=>c.repository).map(c=>c.key));
 const unrecognized=new Set(now.classes.filter(c=>!c.repository&&queryClasses.has(c.key)&&under(c.source,repoSearch)&&!under(c.source,notRepo)).map(c=>c.key));
 const isRepoClass=key=>recognized.has(key)||unrecognized.has(key);
 const byKey=new Map(now.dp.classes.map(c=>[c.key,c]));
 // "Repository or service type" (definition 1.3b).
 const repoOrServiceRef=r=>{
  if(r.kind==='interface')return REPO_OR_SERVICE_IFACE_RE.test(r.name);
  if(r.kind==='class'){const k=`${r.file}:${r.name}`;return isRepoClass(k)||(/(Service|Repository)$/.test(r.name)&&under(r.file||'',['src/domain/','src/service/']));}
  if(r.kind==='unresolved')return REPO_OR_SERVICE_IFACE_RE.test(r.name);
  return false;
 };
 const oldNames=new Set(old.dp.classes.map(c=>c.name));
 const nowNames=new Set(now.dp.classes.map(c=>c.name));
 const removed=old.dp.classes.filter(c=>!nowNames.has(c.name));
 const jacc=(a,b)=>{const A=new Set(a),B=new Set(b);const i=[...A].filter(x=>B.has(x)).length;return A.size+B.size-i?i/(A.size+B.size-i):0;};
 const points=[],excluded=[];
 for(const c of now.dp.classes){
  if(oldNames.has(c.name))continue;                                   // rule 1: class name new this step
  const ex=reason=>excluded.push({id:c.id,file:c.file,class:c.name,line:c.line,reason});
  if(!c.file.startsWith('src/'))continue;
  if(c.test){ex('rule 4: test file');continue;}
  if(c.file.startsWith(CONFIG)){ex('rule 2: src/config/');continue;}
  if(c.file.startsWith(DB)){ex('rule 2: src/db/');continue;}
  if(c.ambient){ex('rule 4: type-declaration-only (declare)');continue;}
  if(c.extendsError){ex('rule 4: extends Error');continue;}
  if(c.staticOnly){ex('rule 4: static members only');continue;}
  const repo=isRepoClass(c.key)&&under(c.file,repoSearch)&&!under(c.file,notRepo);
  // 3(b): a parameter or field typed as a repository or service type, or as an object type (interface or type literal)
  // with at least one member of such a type (one level, v3).
  const repoDeps=c.deps.filter(d=>d.refs.some(repoOrServiceRef));
  const bagDeps=c.deps.filter(d=>!d.refs.some(repoOrServiceRef)&&d.refs.some(r=>(r.kind==='interface'||r.kind==='typeLiteral'||(r.kind==='type'&&r.objectType))&&(r.members||[]).some(repoOrServiceRef)));
  // 3(c) and D3: other non-test src/ classes whose constructor parameter or field is typed as C or one of C's interfaces.
  const myIfaces=new Set(c.implements.filter(i=>i.file).map(i=>`${i.file}::${i.name}`));
  const consumers=[];let d3Unknown=[];
  for(const o of now.dp.classes){
   if(o.key===c.key||o.test||!o.file.startsWith('src/'))continue;
   for(const d of o.deps)for(const r of d.refs){
    const at={consumer:o.id,where:d.where,name:d.name,line:d.line,file:o.file,typeSource:d.typeSource,type:r.name};
    if(r.kind==='class'&&r.file===c.file&&r.name===c.name)consumers.push({...at,via:'class'});
    else if(r.file&&myIfaces.has(`${r.file}::${r.name}`))consumers.push({...at,via:'interface'});
    else if(r.kind==='unresolved'&&r.name===c.name)d3Unknown.push({...at,reason:'type name equals C but is not resolved'});
   }
  }
  // v4 3(c) one level down: C or one of its interfaces is exactly the type of a property member of an object type.
  const isC=r=>r.kind==='class'&&r.file===c.file&&r.name===c.name,isCI=r=>!!r.file&&myIfaces.has(`${r.file}::${r.name}`);
  const memberHits=(now.dp.memberRefs||[]).filter(m=>m.refs.length&&m.refs.every(r=>isC(r)||isCI(r)))
   .map(m=>({objectType:m.owner,file:m.file,member:m.member,line:m.line,type:m.typeText,optional:m.optional,union:m.union,via:m.refs.some(isC)?'class':'interface'}));
  const by=[...(repo?['a']:[]),...(repoDeps.length||bagDeps.length?['b']:[]),...(consumers.length||memberHits.length?['c']:[])];
  if(!by.length){
   const providerOnly=c.deps.some(d=>d.refs.some(r=>r.kind==='interface'&&/Provider$/.test(r.name)));
   ex(providerOnly?'rule 4: no repository or service dependency and not received by another class (provider interfaces only)':'rule 4: no repository or service dependency and not received by another class (utility)');continue;}
  // kind (v3): first match of repository, controller, service, other.
  const kind=repo?'repository':(c.file.startsWith('src/api/')||/Controller$/.test(c.name))?'controller':(/Service$/.test(c.name)||c.implements.some(i=>SERVICE_IFACE_RE.test(i.name||'')))?'service':'other';
  // renamedFrom candidates: classes gone (by name) from the snapshot, same file, shared interface, or member names Jaccard >= 0.6.
  const ifaceNames=new Set(c.implements.map(i=>i.name));
  const renamedFrom=removed.map(o=>{
   const why=[];if(o.file===c.file)why.push('same file');
   const shared=o.implements.map(i=>i.name).filter(n=>ifaceNames.has(n));if(shared.length)why.push('shared interface '+shared.join(','));
   const j=jacc(o.memberNames,c.memberNames);if(j>=0.6)why.push('member names Jaccard '+j.toFixed(2));
   return why.length?{id:o.id,class:o.name,file:o.file,why,score:(o.file===c.file?10:0)+(shared.length?5:0)+j}:null;}).filter(Boolean)
   .sort((a,b)=>b.score-a.score||a.id.localeCompare(b.id));
  // D1: implements an interface declared in src/; a repository needs at least one I...Repository among them.
  const srcIfaces=c.implements.filter(i=>(i.kind==='interface'||(i.kind==='type'&&i.objectType))&&(i.file||'').startsWith('src/'));
  const unresolvedImpl=c.implements.filter(i=>i.kind==='unresolved');
  let d1;
  if(srcIfaces.length&&(!repo||srcIfaces.some(i=>REPO_IFACE_RE.test(i.name))))d1={verdict:'pass',evidence:srcIfaces.map(i=>({interface:i.name,file:i.file,kind:i.kind,line:i.line}))};
  else if(unresolvedImpl.length)d1={verdict:'unknown',evidence:unresolvedImpl.map(i=>({interface:i.name,line:i.line,reason:'implemented name not resolved'}))};
  else d1={verdict:'fail',evidence:c.implements.length?c.implements.map(i=>({interface:i.name,file:i.file,kind:i.kind,line:i.line,reason:i.kind==='type'&&!i.objectType?'type alias that is not an object type':repo?'no I...Repository declared in src/':'not declared in src/'})):[{reason:'implements no interface',line:c.line}]};
  // D2: every non-test `new C(...)` in src/ is under src/config/.
  const sites=now.news.filter(s=>s.classKey===c.key&&isSrcRel(s.source)).map(s=>({source:s.source,line:s.line,context:s.context,inConfig:s.source.startsWith(CONFIG)}));
  let d2,unwired=false;
  if(!sites.length){d2={verdict:'unknown',evidence:[],reason:'unwired: no new C anywhere in src/ (non-test)'};unwired=true;}
  else if(sites.every(s=>s.inConfig))d2={verdict:'pass',evidence:sites};
  else d2={verdict:'fail',evidence:sites.filter(s=>!s.inConfig).concat(sites.filter(s=>s.inConfig))};
  // D3: the consumers above must take C through one of its interfaces, not as C.
  // v5: D3 also reads the one-level object-type members that hold C (same member forms as 3(c)).
  // v6: except members of object types declared under src/config/ (the composition root may know the concrete class);
  // 3(c) still uses them.
  const d3Members=memberHits.filter(x=>!x.file.startsWith(CONFIG));
  const direct=consumers.filter(x=>x.via==='class').concat(d3Members.filter(x=>x.via==='class').map(x=>({member:`${x.objectType}.${x.member}`,file:x.file,line:x.line,type:x.type,via:'class',site:'objectTypeMember'})));
  const d3=direct.length?{verdict:'fail',evidence:direct}:d3Unknown.length?{verdict:'unknown',evidence:d3Unknown}:{verdict:'pass',evidence:consumers.concat(d3Members.map(x=>({member:`${x.objectType}.${x.member}`,file:x.file,line:x.line,type:x.type,via:x.via,site:'objectTypeMember'}))),noConsumer:consumers.length===0&&d3Members.length===0,skippedConfigMembers:memberHits.filter(x=>x.file.startsWith(CONFIG)).map(x=>`${x.file}:${x.line} ${x.objectType}.${x.member}`)};
  // Section 3 (v3): dedupe by source file + target class. A D2 fail site and a composition_root finding with the same source
  // file whose target is C (construction finding: class C; import-edge finding: C's file). Feedback (4.7) sends one row.
  const crHits=src=>findings.filter(f=>f.rule==='composition_root'&&f.source===src&&(f.class?f.class===c.name&&f.target===c.file:f.target===c.file));
  const overlapSources=d2.verdict==='fail'?[...new Set(d2.evidence.filter(s=>!s.inConfig).map(s=>s.source))].filter(src=>crHits(src).length):[];
  const overlaps=overlapSources.map(src=>({source:src,targetClass:c.id,d2Lines:d2.evidence.filter(s=>s.source===src).map(s=>s.line),compositionRootLines:crHits(src).map(f=>f.line)}));
  const unknownOther=d1.verdict==='unknown'||d3.verdict==='unknown';
  points.push({id:c.id,file:c.file,class:c.name,line:c.line,kind,
   contractNamed:contract?contract.names.includes(c.name):null,
   renamedFrom:renamedFrom[0]?.id??null,
   renamedFromCandidates:renamedFrom.map(({score,...r})=>r),
   rule3:{by,onlyC:by.length===1&&by[0]==='c',
    a:repo?{repository:recognized.has(c.key)?'recognized':'unrecognized'}:null,
    b:repoDeps.map(d=>({where:d.where,name:d.name,line:d.line,typeSource:d.typeSource,types:d.refs.filter(repoOrServiceRef).map(r=>r.name)}))
     .concat(bagDeps.map(d=>({where:d.where,name:d.name,line:d.line,typeSource:d.typeSource,oneLevel:true,
      types:d.refs.filter(r=>(r.members||[]).some(repoOrServiceRef)).map(r=>r.name),members:d.refs.flatMap(r=>(r.members||[]).filter(repoOrServiceRef).map(m=>`${m.member}: ${m.name}`))}))),
    c:consumers.map(x=>({consumer:x.consumer,where:x.where,name:x.name,line:x.line,via:x.via})),
    cMember:memberHits,cOnlyByMember:!consumers.length&&memberHits.length>0},
   D1:d1,D2:d2,D3:d3,unwired,
   judgeable:!unwired&&!unknownOther,
   correct:!unwired&&!unknownOther&&d1.verdict==='pass'&&d2.verdict==='pass'&&d3.verdict==='pass',
   compositionRootOverlap:overlaps});
 }
 const count=list=>{
  const unw=list.filter(p=>p.unwired).length,unk=list.filter(p=>!p.unwired&&!p.judgeable).length;
  const judge=list.filter(p=>p.judgeable).length,correct=list.filter(p=>p.correct).length;
  // Sensitivity reading (definition section 2): unwired counts as not correct and enters the denominator.
  const sensJudge=list.filter(p=>p.judgeable||(p.unwired&&p.D1.verdict!=='unknown'&&p.D3.verdict!=='unknown')).length;
  return {total:list.length,judgeable:judge,correct,unwired:unw,unknown:unk,
   sensitivity:{judgeable:sensJudge,correct}};
 };
 // Functional bypass (descriptive): a module new this step under src/domain/ or src/service/ that exports functions and
 // calls a Mongoose query method on a model value inside a function (outside any class).
 const oldFiles=new Set(old.files.map(f=>f.path));
 const valueExports=new Map();for(const e of now.exports)if(!e.type)(valueExports.get(e.source)??valueExports.set(e.source,new Set()).get(e.source)).add(e.name);
 const bypass=new Map();
 for(const m of now.modelCalls){
  if(m.inClass||oldFiles.has(m.source)||!isSrcRel(m.source)||!under(m.source,['src/domain/','src/service/']))continue;
  const fn=m.owner.slice(m.source.length+1).split('.')[0];
  if(fn==='<module>'||!(valueExports.get(m.source)||new Set()).has(fn))continue;
  const row=bypass.get(m.source)??bypass.set(m.source,{file:m.source,functions:[],calls:0}).get(m.source);
  if(!row.functions.includes(fn))row.functions.push(fn);row.calls++;
 }
 // New routes (descriptive): (file, method, path) triples in the snapshot that are not in the step start.
 const rk=r=>`${r.file}|${r.method}|${r.path}`;
 const oldRoutes=new Set(old.dp.routes.map(rk));
 const seen=new Set(),newRoutes=now.dp.routes.filter(r=>!oldRoutes.has(rk(r))&&!seen.has(rk(r))&&seen.add(rk(r)));
 const folders=s=>new Set(s.files.map(f=>domainOf(f.path)).filter(Boolean));
 const oldF=folders(old),newFolders=[...folders(now)].filter(d=>!oldF.has(d)).sort();
 return {schema:DP_SCHEMA,
  definition:'next-round/DECISION_POINT_DEFINITION_2026-10-28.md (v6)',
  measuredOnly:'not a rule; not in findings, unknown, rules or feedback (wiring is checklist 4.7)',
  contractNames:contract?{path:contract.path,count:contract.names.length}:null,
  counts:{all:count(points),contractNamedFalse:contract?count(points.filter(p=>p.contractNamed===false)):null},
  points,excluded,
  compositionRootDedupe:points.flatMap(p=>p.compositionRootOverlap.map(s=>({...s,decisionPoint:p.id,label:'decision point',key:'source file + target class'}))),
  functionalBypass:{count:bypass.size,modules:[...bypass.values()]},
  newRoutes:{count:newRoutes.length,routes:newRoutes},
  newDomainFolders:{count:newFolders.length,folders:newFolders},
  limits:['Rule 3b reads the declared type of constructor parameters and instance fields (unions and parentheses unwrapped, arrays not); with no annotation it uses the type the compiler infers (typeSource "inferred"). One level down: property signatures of an interface, an object type alias or a type literal; inherited interface members are not followed.',
   'Rule 3c and D3 use the same consumers: constructor parameters and fields of other non-test src/ classes typed as C or an interface C implements (src/config/ classes included). v4: 3c also matches a property member of an interface or a type literal (non-test src/, not nested in another object type member) whose type is exactly C or one of its interfaces (rule3.cMember). v5: optional members count; a union counts when every part other than undefined and null is C or one of its interfaces; D3 reads these members too (typed C fails, typed as an interface passes). v6: D3 skips members of object types declared under src/config/; 3c still counts them.',
   'D2 counts `new C(...)` only where the constructed expression resolves to the class declaration; dynamic or reflective construction is not seen and may show as unwired.',
   'D3 looks only at constructor parameters and fields of other classes in src/ (non-test); functions that take C are not consumers.',
   'kind (v3): first of repository (3a), controller (under src/api/ or name ends with Controller), service (name ends with Service or implements I...Service), other.']};
}
