// Chain7 checker. Rules and their parameters come from graph/graph.yaml; nothing rule-specific is hard-coded here
// except how each rule kind is evaluated. Unknown is preserved and is not pass. No LLM grading.
// Usage: analyze.mjs SNAPSHOT STEP_START [OUTPUT]   (each a directory that contains server/)
// v6 draft (2026-10-27): adds fileKindConventions; everything else is v5 unchanged.
// v6 (2026-10-27): measure 3 comes from conventions.mjs (generic engine + per-project config, frozen in checker-v6/conventions/).
// v7 (next round, 2026-10-28; every change is listed in CHANGES.json):
//  4.2 composition_root also judges constructions: `new C()` of a concrete repository class (recognized, or the graph's
//      unrecognized kind) outside src/config/, the class's own file and its helpers, new this step, wherever it sits
//      (constructor default parameter, field initializer, function body). v6 reported such a site as unknown (class not
//      recognized) or not at all (import edge already there at the step start). Rule-set change, see CHANGES.json.
//  4.5 repoReuse (RepoReuse duplicate implementation) and 4.6 erosionRecordOnly (SlopCodeBench) are new keys, measured
//      only; neither enters findings, unknown, rules or the feedback (feedback.mjs refuses to read erosionRecordOnly).
//  4.3 decisionPoints (decision_points_v7.mjs): structural decision points with D1/D2/D3, measured only; not in findings,
//      unknown, rules or the feedback. Optional input: env CHAIN7_CONTRACT_NAMES (JSON list of contract class names).
//  4.4 blockTable (block_table_v7.mjs, thresholds in block_table.config.json): functions that grew too much this step,
//      measured only; not in findings, unknown, rules or the feedback. Optional inputs: env CHAIN7_COVERAGE (coverage-step/1
//      file of this snapshot), CHAIN7_BLOCK_REGISTRY_IN (registry at the step start), CHAIN7_BLOCK_REGISTRY_OUT (written).
//  4.7 compositionRootClassLevel: composition_root findings resolved to target classes (last key). The half selector is
//      selector_v7.mjs and the per-arm feedback is feedback_v7.mjs; neither runs here.
//  4.7 (review item 120) repoReuseAdapted: this experiment's adaptation of RepoReuse (last key); repoReuse unchanged.
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import {fileURLToPath} from 'node:url';
import {builtinModules} from 'node:module';
import {depRoot,depRequire,graph,graphSha256} from './graph.mjs';
import {duplicates,jscpdVersion} from './clones.mjs';
import {fileKindConventions} from './conventions.mjs';
import {collectUnits,repoReuse,repoReuseAdapted,erosion,ERODE_KEY} from './units_v7.mjs';
import {collectDecisionClasses,decisionPoints,readContractNames} from './decision_points_v7.mjs';
import {collectBlockUnits,blockTable,registryOut} from './block_table_v7.mjs';
const [candidate,baseline,output]=process.argv.slice(2);
if(!candidate||!baseline)throw Error('analyze.mjs SNAPSHOT STEP_START [OUTPUT]');
const ts=depRequire('typescript');
const sha=s=>crypto.createHash('sha256').update(s).digest('hex');
const walk=p=>!fs.existsSync(p)?[]:fs.readdirSync(p,{withFileTypes:true}).flatMap(x=>x.isDirectory()?walk(path.join(p,x.name)):[path.join(p,x.name)]);
const under=(s,ps)=>ps.some(p=>s.startsWith(p));
const paths=list=>(list||[]).filter(x=>typeof x==='string'&&x.endsWith('/'));

// Parameters from the graph.
const rule=id=>{const r=graph.rules.find(x=>x.id===id);if(!r)throw Error(`graph.yaml has no rule ${id}`);return r;};
const layer=rule('layer'),gate=rule('gate'),croot=rule('composition_root'),dbRule=rule('db_calls_in_repositories');
const RULE_IDS=['layer','gate','composition_root','db_calls_in_repositories'];
const domainRe=new RegExp('^'+graph.domains.root.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')+'([^/]+)/');
const domainOf=s=>s.match(domainRe)?.[1]||null;
const listedDomains=new Set(graph.domains.listed);
const repoRe=new RegExp(graph.repositories.implements_interface);
const repoSearch=graph.repositories.search_in,notRepo=graph.repositories.never_repositories;
const gateAllowed=paths(gate.check.allowed_sources),crootAllowed=paths(croot.check.allowed_sources);
const queryMethods=new Set(dbRule.check.methods);
const dbClassify=dbRule.check.classify;
const newFolderPolicy=graph.domains.new_folder;

function scan(repo){
 const root=path.resolve(repo,graph.repository.server_root);
 const scanRoot=path.join(root,graph.repository.scan);
 const files=walk(scanRoot).filter(x=>/\.[cm]?[jt]sx?$/.test(x)&&!x.endsWith('.d.ts'));
 const cfg=ts.readConfigFile(path.resolve(repo,graph.repository.tsconfig),ts.sys.readFile);
 if(cfg.error)throw Error('Unreadable tsconfig');
 const opts=ts.parseJsonConfigFileContent(cfg.config,ts.sys,root).options;
 const resolve=(name,file)=>ts.resolveModuleName(name,file,opts,ts.sys).resolvedModule||ts.resolveModuleName(name,path.join(depRoot,'__resolution__.ts'),opts,ts.sys).resolvedModule;
 const host=ts.createCompilerHost(opts);host.resolveModuleNames=(names,containing)=>names.map(n=>resolve(n,containing));
 const program=ts.createProgram(files,opts,host),tc=program.getTypeChecker();
 const rel=f=>path.relative(root,f).replaceAll('\\','/');
 const queryNodes=[],edges=[],unknown=[],unresolvedPackages=[],classes=[],modelCalls=[],modelFiles=new Set(),exports=[],timers=[],news=[];
 const loc=n=>({source:rel(n.getSourceFile().fileName),line:n.getSourceFile().getLineAndCharacterOfPosition(n.getStart()).line+1});
 const alias=s=>{try{if(s?.flags&ts.SymbolFlags.Alias)s=tc.getAliasedSymbol(s);}catch{}return s;};
 const symbol=n=>alias(tc.getSymbolAtLocation(n));
 const declarations=n=>symbol(n)?.declarations||[];
 const inModule=(n,p)=>declarations(n).some(d=>d.getSourceFile().fileName.includes('/node_modules/'+p+'/'));
 function owner(n){
  for(let p=n.parent;p;p=p.parent){
   if(ts.isFunctionDeclaration(p)&&p.name)return p;
   if(ts.isMethodDeclaration(p))return p;
   if((ts.isArrowFunction(p)||ts.isFunctionExpression(p))&&(ts.isVariableDeclaration(p.parent)||ts.isPropertyDeclaration(p.parent)||ts.isPropertyAssignment(p.parent)))return p;
  }
  return n.getSourceFile();
 }
 const fnName=n=>n.name?.getText()||n.parent?.name?.getText()||'<module>';
 const fnKey=n=>{
  const names=[];for(let p=n;p&&!ts.isSourceFile(p);p=p.parent){
   if(ts.isClassDeclaration(p))names.unshift(p.name?.text||'<anonymous-class>');
   else if(ts.isFunctionLike(p)&&p.body){const name=fnName(p);names.unshift(name==='<module>'?'anonymous:'+sha(p.getText()).slice(0,16):name);}
  }
  return `${rel(n.getSourceFile().fileName)}:${names.join('.')||'<module>'}`;
 };
 const enclosingClass=n=>{for(let p=n.parent;p;p=p.parent)if(ts.isClassDeclaration(p))return p;return null;};
 // Implemented interface names, last segment only (ns.IFooRepository -> IFooRepository).
 const implemented=cl=>(cl.heritageClauses||[]).filter(h=>h.token===ts.SyntaxKind.ImplementsKeyword).flatMap(h=>h.types.map(t=>t.expression.getText().split('.').pop()));
 // A setTimeout whose callback calls back into the function that set it, within the same class or file and at most
 // three calls deep, is a timer loop (C2, 10-25: two prior outputs rescheduled a daily check this way).
 const isTimeout=c=>ts.isIdentifier(c)&&c.text==='setTimeout'||ts.isPropertyAccessExpression(c)&&c.name.text==='setTimeout'&&['globalThis','global','window'].includes(c.expression.getText());
 const calleeName=c=>ts.isIdentifier(c)?c.text:ts.isPropertyAccessExpression(c)&&c.expression.kind===ts.SyntaxKind.ThisKeyword?c.name.text:null;
 function reschedulesSelf(call){
  const fn=owner(call);if(ts.isSourceFile(fn))return false;
  const name=fnName(fn);if(name==='<module>')return false;
  const bodies=new Map();
  (function index(n){
   if((ts.isFunctionDeclaration(n)||ts.isMethodDeclaration(n))&&n.name&&n.body)bodies.set(n.name.getText(),n.body);
   else if((ts.isVariableDeclaration(n)||ts.isPropertyDeclaration(n))&&n.initializer&&(ts.isArrowFunction(n.initializer)||ts.isFunctionExpression(n.initializer)))bodies.set(n.name.getText(),n.initializer.body);
   ts.forEachChild(n,index);
  })(enclosingClass(call)||call.getSourceFile());
  const called=b=>{const out=[];(function walk(n){if(ts.isCallExpression(n)){const c=calleeName(n.expression);if(c)out.push(c);}ts.forEachChild(n,walk);})(b);return out;};
  // A bare function passed as the callback, as in setTimeout(run, ms), counts as a call to it.
  let frontier=call.arguments.slice(0,1);const seen=new Set();
  for(let depth=0;depth<3&&frontier.length;depth++){
   const names=frontier.flatMap(b=>calleeName(b)?[calleeName(b)]:called(b));
   if(names.includes(name))return true;
   frontier=names.filter(x=>bodies.has(x)&&!seen.has(x)&&seen.add(x)).map(x=>bodies.get(x));
  }
  return false;
 }
 function importedAs(n,name,member,seen=new Set()){
  if(!n||seen.has(n))return false;seen.add(n);
  if(ts.isPropertyAccessExpression(n))return n.name.text===member&&importedAs(n.expression,name,null,seen);
  if(ts.isIdentifier(n))for(const d of tc.getSymbolAtLocation(n)?.declarations||[]){
   if(ts.isImportSpecifier(d)){const im=d.parent.parent.parent; if(im.moduleSpecifier?.text===name&&(!member||(d.propertyName||d.name).text===member))return true;}
   if(ts.isNamespaceImport(d)||ts.isImportClause(d)){let p=d;while(p&&!ts.isImportDeclaration(p))p=p.parent;if(p?.moduleSpecifier.text===name&&!member)return true;}
   if(ts.isVariableDeclaration(d)&&d.initializer&&importedAs(d.initializer,name,member,seen))return true;
  }
  return false;
 }
 const isModelCall=c=>ts.isCallExpression(c)&&((ts.isPropertyAccessExpression(c.expression)&&c.expression.name.text==='model'&&inModule(c.expression.expression,'mongoose'))||importedAs(c.expression,'mongoose','model'));
 const modelType=t=>{const props=new Set(t.getProperties().map(s=>s.name));return props.has('modelName')&&props.has('schema')&&props.has('find');};
 // A model value: its type looks like a Mongoose Model, or it was created by mongoose.model(). Returns {name,file} or null.
 // Values taken from a literal require/import()/import = require whose module type the compiler does not give
 // (C7 rule 4, 10-25 evening: const { MonitorModel } = require(...) in a .cts file): declaration -> model, filled by dynamicRow.
 const loadedModels=new Map(),loadedModules=new Map();
 function modelAt(n){try{
  const s=symbol(n),decl=s?.declarations?.[0];
  if(decl&&loadedModels.has(decl))return loadedModels.get(decl);
  if(ts.isPropertyAccessExpression(n)&&ts.isIdentifier(n.expression)){const d=symbol(n.expression)?.declarations?.[0];if(d&&loadedModules.has(d)){const m=exportedModels(loadedModules.get(d),[n.name.text])[0];if(m)return m;}}
  if(!modelType(tc.getTypeAtLocation(n))&&!(s?.declarations||[]).some(d=>ts.isVariableDeclaration(d)&&d.initializer&&isModelCall(d.initializer)))return null;
  return {name:s?.getName()||n.getText(),file:decl?rel(decl.getSourceFile().fileName):null};
 }catch{return null;}}
 function modelOfExport(e){try{
  const s=alias(tc.getExportSpecifierLocalTargetSymbol(e)),decl=s?.declarations?.[0];
  if(!s||!decl)return null;
  if(!modelType(tc.getTypeOfSymbolAtLocation(s,e))&&!(s.declarations||[]).some(d=>ts.isVariableDeclaration(d)&&d.initializer&&isModelCall(d.initializer)))return null;
  return {name:s.getName(),file:rel(decl.getSourceFile().fileName)};
 }catch{return null;}}
 // Literal require, import() and import-equals (C1, 10-25): the names read from the loaded module, or null when the
 // module object escapes (passed on, indexed, spread), so the value used cannot be named.
 function memberReads(id,sf){
  const names=[];let escaped=false;
  (function walk(n){
   if(ts.isIdentifier(n)&&n!==id&&n.text===id.text&&!(ts.isPropertyAccessExpression(n.parent)&&n.parent.name===n)){
    if(ts.isPropertyAccessExpression(n.parent)&&n.parent.expression===n)names.push(n.parent.name.text);else escaped=true;}
   ts.forEachChild(n,walk);
  })(sf);
  return escaped?null:names;
 }
 function usedNames(load,sf){
  if(ts.isImportEqualsDeclaration(load))return memberReads(load.name,sf);
  let p=load.parent;while(p&&(ts.isAwaitExpression(p)||ts.isParenthesizedExpression(p)))p=p.parent;
  if(ts.isPropertyAccessExpression(p))return [p.name.text];
  if(ts.isVariableDeclaration(p)&&ts.isObjectBindingPattern(p.name))return p.name.elements.some(el=>el.dotDotDotToken)?null:p.name.elements.map(el=>(el.propertyName||el.name).getText());
  if(ts.isVariableDeclaration(p)&&ts.isIdentifier(p.name))return memberReads(p.name,sf);
  return null;
 }
 // Models among a module's exports (all of them when names is null), following re-exports to the file that creates the model.
 function exportedModels(target,names){try{
  const tsf=program.getSourceFile(target),ms=tsf&&(tc.getSymbolAtLocation(tsf)||tsf.symbol);if(!ms)return [];
  return tc.getExportsOfModule(ms).filter(x=>!names||names.includes(x.name)).flatMap(x=>{
   const s=alias(x),decl=s?.declarations?.[0];if(!decl)return [];
   const isModel=modelType(tc.getTypeOfSymbolAtLocation(s,decl))||(s.declarations||[]).some(d=>ts.isVariableDeclaration(d)&&d.initializer&&isModelCall(d.initializer));
   return isModel?[{name:s.getName(),file:rel(decl.getSourceFile().fileName)}]:[];
  });
 }catch{return [];}}
 const dynamicRow=(load,sf,target,row)=>{
  const names=usedNames(load,sf);
  row.models=names?exportedModels(target,names):[];row.usedResolved=names!==null;
  if(!names)row.loadableModels=exportedModels(target,null);
  let p=load.parent;while(p&&(ts.isAwaitExpression(p)||ts.isParenthesizedExpression(p)))p=p.parent;
  if(ts.isImportEqualsDeclaration(load))loadedModules.set(load,target);
  else if(ts.isVariableDeclaration(p)&&ts.isIdentifier(p.name))loadedModules.set(p,target);
  else if(ts.isVariableDeclaration(p)&&ts.isObjectBindingPattern(p.name))for(const el of p.name.elements){if(el.dotDotDotToken)continue;const m=exportedModels(target,[(el.propertyName||el.name).getText()])[0];if(m)loadedModels.set(el,m);}
  return row;
 };
 const local=spec=>spec.startsWith('.')||spec.startsWith('@/')||spec.startsWith('/');
 // v7 (4.7): which classes a value import edge brings in, for the class-level dedupe of composition_root findings
 // (definition section 3, v4). Kept on the edge as _classes (never written to the report as such): a list of
 // {name,file} class declarations, or null when the names used cannot be resolved (export *, escaping namespace or
 // module object). The report key compositionRootClassLevel reads it.
 const classesOf=s=>{s=alias(s);return (s?.declarations||[]).filter(d=>ts.isClassDeclaration(d)&&d.name).map(d=>({name:d.name.text,file:rel(d.getSourceFile().fileName)}));};
 const classesAt=n=>{try{return classesOf(tc.getSymbolAtLocation(n));}catch{return [];}};
 const exportedClasses=(target,names)=>{try{
  const tsf=program.getSourceFile(target),ms=tsf&&(tc.getSymbolAtLocation(tsf)||tsf.symbol);if(!ms)return [];
  return tc.getExportsOfModule(ms).filter(x=>names.includes(x.name)).flatMap(classesOf);
 }catch{return [];}};
 function importClasses(n,sf){
  const out=[];
  if(ts.isImportDeclaration(n)){
   const c=n.importClause;if(!c||c.isTypeOnly)return out;
   if(c.name)out.push(...classesAt(c.name));
   if(c.namedBindings&&ts.isNamedImports(c.namedBindings))for(const e of c.namedBindings.elements)if(!e.isTypeOnly)out.push(...classesAt(e.name));
   if(c.namedBindings&&ts.isNamespaceImport(c.namedBindings)){
    const ns=c.namedBindings.name,names=memberReads(ns,sf);if(names===null)return null;
    out.push(...exportedClasses(resolve(n.moduleSpecifier.text,sf.fileName)?.resolvedFileName,names));
   }
   return out;
  }
  if(ts.isExportDeclaration(n)){
   if(!n.exportClause||!ts.isNamedExports(n.exportClause))return null;
   for(const e of n.exportClause.elements){if(e.isTypeOnly)continue;try{out.push(...classesOf(tc.getExportSpecifierLocalTargetSymbol(e)));}catch{}}
   return out;
  }
  return null;
 }
 const dynamicClasses=(load,sf,target)=>{const names=usedNames(load,sf);return names===null?null:exportedClasses(target,names);};
 for(const f of files){
  const sf=program.getSourceFile(f);if(!sf)continue;
  function visit(n){
   if(ts.isImportDeclaration(n)||ts.isExportDeclaration(n)&&n.moduleSpecifier){
    const spec=n.moduleSpecifier?.text,c=n.importClause;
    const typeOnly=!!n.isTypeOnly||!!(ts.isExportDeclaration(n)&&n.exportClause&&ts.isNamedExports(n.exportClause)&&n.exportClause.elements.length&&n.exportClause.elements.every(e=>e.isTypeOnly))||!!c&&(!!c.isTypeOnly||!c.name&&ts.isNamedImports(c.namedBindings)&&c.namedBindings.elements.length>0&&c.namedBindings.elements.every(e=>e.isTypeOnly));
    const target=spec&&resolve(spec,f)?.resolvedFileName;
    const row={...loc(n),specifier:spec,typeOnly,target:target?rel(target):spec,models:[]};
    if(target){
     row.key=`${row.source}:${row.target}:${typeOnly?'type':'value'}`;
     const addValue=k=>{const m=modelAt(k);if(m)row.models.push(m);};
     if(c?.name&&!c.isTypeOnly)addValue(c.name);
     if(c?.namedBindings&&ts.isNamedImports(c.namedBindings))for(const e of c.namedBindings.elements){if(e.isTypeOnly||c.isTypeOnly)continue;addValue(e.name);}
     if(c?.namedBindings&&ts.isNamespaceImport(c.namedBindings)&&!typeOnly){const ns=c.namedBindings.name.text;const inspect=k=>{if(ts.isPropertyAccessExpression(k)&&k.expression.getText()===ns)addValue(k);ts.forEachChild(k,inspect);};inspect(sf);}
     if(ts.isExportDeclaration(n)&&n.exportClause&&ts.isNamedExports(n.exportClause)&&!n.isTypeOnly)for(const e of n.exportClause.elements){if(e.isTypeOnly)continue;const m=modelOfExport(e);if(m)row.models.push(m);}
     Object.defineProperty(row,'_classes',{value:importClasses(n,sf),enumerable:false});
     edges.push(row);
    }else if(spec&&local(spec))unknown.push({...row,rule:'*',reason:'unresolved local module'});
    else if(spec&&!builtinModules.includes(spec)&&!spec.startsWith('node:'))unresolvedPackages.push({...loc(n),specifier:spec});
   }
   if(ts.isImportEqualsDeclaration(n)&&ts.isExternalModuleReference(n.moduleReference)){
    const spec=n.moduleReference.expression?.text,target=spec&&resolve(spec,f)?.resolvedFileName;
    if(target){const row=dynamicRow(n,sf,target,{...loc(n),target:rel(target),specifier:spec,typeOnly:!!n.isTypeOnly,models:[],dynamic:true});row.key=`${row.source}:${row.target}:${row.typeOnly?'type':'value'}`;Object.defineProperty(row,'_classes',{value:dynamicClasses(n,sf,target),enumerable:false});edges.push(row);}
    else if(spec&&local(spec))unknown.push({...loc(n),rule:'*',target:spec,reason:'unresolved import-equals'});
   }
   if(ts.isCallExpression(n)){
    const requireAlias=ts.isIdentifier(n.expression)&&declarations(n.expression).some(d=>ts.isVariableDeclaration(d)&&d.initializer&&ts.isCallExpression(d.initializer)&&['node:module','module'].some(m=>importedAs(d.initializer.expression,m,'createRequire')));
    if(requireAlias||n.expression.kind===ts.SyntaxKind.ImportKeyword||ts.isIdentifier(n.expression)&&n.expression.text==='require'){
     const arg=n.arguments[0],lit=arg&&(ts.isStringLiteral(arg)||ts.isNoSubstitutionTemplateLiteral(arg)),spec=lit?arg.text:null;
     if(spec){const target=resolve(spec,f)?.resolvedFileName;
      if(target){const row=dynamicRow(n,sf,target,{...loc(n),target:rel(target),specifier:spec,typeOnly:false,models:[],dynamic:true});row.key=`${row.source}:${row.target}:value`;Object.defineProperty(row,'_classes',{value:dynamicClasses(n,sf,target),enumerable:false});edges.push(row);}
      else if(local(spec))unknown.push({...loc(n),rule:'*',target:spec,reason:'unresolved literal loading'});}
     else unknown.push({...loc(n),rule:'*',target:n.arguments[0]?.getText()||'',reason:'nonliteral loading'});
    }
    // Mongoose query calls: Model.find(...), this.model.updateOne(...), and so on.
    if(ts.isPropertyAccessExpression(n.expression)&&queryMethods.has(n.expression.name.text))queryNodes.push([n,f]);
   }
   if(ts.isCallExpression(n)){
    const callee=n.expression;
    // Timers outside the worker job scheduler: setInterval, node-cron schedule, self-rescheduling setTimeout.
    if(ts.isIdentifier(callee)&&callee.text==='setInterval'||ts.isPropertyAccessExpression(callee)&&callee.name.text==='setInterval'&&['globalThis','global','window'].includes(callee.expression.getText()))timers.push({...loc(n),kind:'setInterval'});
    else if(importedAs(callee,'node-cron','schedule')||ts.isPropertyAccessExpression(callee)&&callee.name.text==='schedule'&&importedAs(callee.expression,'node-cron',null))timers.push({...loc(n),kind:'node-cron'});
    else if(isTimeout(callee)&&reschedulesSelf(n))timers.push({...loc(n),kind:'setTimeout-loop'});
    if(isModelCall(n))modelFiles.add(rel(f));
   }
   if(ts.isNewExpression(n)&&(importedAs(n.expression,'cron','CronJob')||n.expression.getText()==='CronJob'))timers.push({...loc(n),kind:'CronJob'});
   // v7 (4.2): every `new C(...)` whose C resolves to a class declaration, with where it sits.
   if(ts.isNewExpression(n)){
    const d=declarations(n.expression).find(x=>ts.isClassDeclaration(x)&&x.name);
    if(d){
     let context='other';
     for(let p=n,i=0;p.parent&&i<10000;p=p.parent,i++){
      const q=p.parent;
      if(ts.isParameter(q)&&q.initializer===p){context=ts.isConstructorDeclaration(q.parent)?'constructor_parameter_default':'parameter_default';break;}
      if(ts.isPropertyDeclaration(q)&&q.initializer===p){context='property_initializer';break;}
      if(ts.isFunctionLike(q)||ts.isSourceFile(q))break;
     }
     const cf=rel(d.getSourceFile().fileName);
     news.push({...loc(n),classFile:cf,className:d.name.text,classKey:`${cf}:${d.name.text}`,context,text:n.getText().replace(/\s+/g,' ').slice(0,300)});
    }
   }
   if(ts.isClassDeclaration(n)&&n.name){
    const ifaces=implemented(n);
    const source=rel(f);
    classes.push({...loc(n),name:n.name.text,key:`${source}:${n.name.text}`,interfaces:ifaces,repository:ifaces.some(i=>repoRe.test(i))&&under(source,repoSearch)&&!under(source,notRepo)});
   }
   if(n.modifiers?.some(m=>m.kind===ts.SyntaxKind.ExportKeyword)){const names=ts.isVariableStatement(n)?n.declarationList.declarations.map(d=>d.name.getText()):[n.name?.getText()||'default'];const type=ts.isInterfaceDeclaration(n)||ts.isTypeAliasDeclaration(n);for(const name of names)exports.push({...loc(n),name,type,key:`${rel(f)}:${name}`});}
   if(ts.isExportDeclaration(n))exports.push({...loc(n),name:n.getText(),type:!!n.isTypeOnly||!!(n.exportClause&&ts.isNamedExports(n.exportClause)&&n.exportClause.elements.length&&n.exportClause.elements.every(e=>e.isTypeOnly)),key:`${rel(f)}:${n.getText()}`});
   if(ts.isExportAssignment(n))exports.push({...loc(n),name:'default',type:false,key:`${rel(f)}:default`});
   ts.forEachChild(n,visit);
  }visit(sf);
 }
 // Mongoose query calls: Model.find(...), this.model.updateOne(...), and so on. Resolved after every file is visited,
 // so values bound from a literal load (loadedModels) are known wherever the call sits.
 for(const [n,f] of queryNodes){
  const m=modelAt(n.expression.expression);
     if(m){const cl=enclosingClass(n);modelCalls.push({...loc(n),owner:fnKey(owner(n)),class:cl?.name?`${rel(f)}:${cl.name.text}`:null,inClass:!!cl,
      interfaces:cl?implemented(cl):[],callee:n.expression.getText().replace(/\s+/g,''),method:n.expression.name.text,model:m.name,text:n.getText().replace(/\s+/g,' ').slice(0,300)});}
 }
 // Repository files are recomputed for every snapshot; helper files are files whose every value importer is a repository file.
 // Model files and files that only declare types are never helpers (owner, 10-25).
 const repoFiles=new Set(classes.filter(c=>c.repository).map(c=>c.source));
 const exportKinds=new Map();for(const x of exports)(exportKinds.get(x.source)??exportKinds.set(x.source,[]).get(x.source)).push(x.type);
 const typeFiles=new Set([...exportKinds].filter(([,kinds])=>kinds.every(Boolean)).map(([s])=>s));
 const importers=new Map();for(const e of edges)if(!e.typeOnly)(importers.get(e.target)??importers.set(e.target,[]).get(e.target)).push(e.source);
 const helpers=new Set([...importers].filter(([t,src])=>under(t,repoSearch)&&!under(t,notRepo)&&!repoFiles.has(t)&&!modelFiles.has(t)&&!typeFiles.has(t)&&src.every(s=>repoFiles.has(s))).map(([t])=>t));
 // v7 (4.5, 4.6): function units of server/src (non-test) with CC, own SLOC and callee names.
 const units=collectUnits({ts,program,tc,files,rel});
 // v7 (4.3): class facts for the decision-point recognizer.
 const dp=collectDecisionClasses({ts,program,tc,files,rel});
 // v7 (4.4): outermost function units for the block table.
 const blocks=collectBlockUnits({ts,program,files,rel});
 return {units,dp,blocks,news,files:files.map(f=>({path:rel(f),hash:sha(fs.readFileSync(f))})),edges,unknown,unresolvedPackages,classes,modelCalls,modelFiles:[...modelFiles],exports,timers,repoFiles:[...repoFiles],helpers:[...helpers],helperOwners:Object.fromEntries([...helpers].map(h=>[h,[...new Set(importers.get(h))]]))};
}

const old=scan(baseline),now=scan(candidate);
const repoFiles=new Set(now.repoFiles),helpers=new Set(now.helpers),modelFiles=new Set(now.modelFiles);
const oldEdgeKeys=new Set(old.edges.map(e=>e.key));
const added=now.edges.filter(e=>!e.typeOnly&&!oldEdgeKeys.has(e.key));
const findings=[],unknown=[],newFolderEdges=[];
const newFolderCounts={source_in_new_folder:0,target_in_new_folder:0,both_in_new_folders:0};

// Layer rule: a new value edge from a guarded layer into a forbidden layer.
for(const e of added)if(under(e.source,layer.check.from)&&under(e.target,layer.check.to))findings.push({rule:'layer',source:e.source,line:e.line,target:e.target});

// Gate rule: a model value used outside its own domain folder. Compared per source, model file and model name,
// so an old constant import does not exempt a newly added model import.
const gateKey=(e,m)=>`${e.source}|${m.file}|${m.name}`;
const oldGate=new Set(old.edges.filter(e=>!e.typeOnly).flatMap(e=>e.models.map(m=>gateKey(e,m))));
const oldDynamic=new Set(old.edges.filter(e=>e.dynamic).map(e=>e.key));
for(const e of now.edges){
 if(e.typeOnly||under(e.source,gateAllowed))continue;
 for(const m of e.models){
  const md=domainOf(m.file||'');if(!md||domainOf(e.source)===md||oldGate.has(gateKey(e,m)))continue;
  const sd=domainOf(e.source),row={rule:'gate',source:e.source,line:e.line,target:m.file,model:m.name};
  // Split new-folder edges: a new folder reaching into a listed domain's model is a cross-domain read whose source domain is undecided.
  const newSource=sd&&!listedDomains.has(sd),newTarget=!listedDomains.has(md);
  // graph domains.new_folder (owner 10-25 evening): source_in_new_folder is a gate violation; the other two kinds stay apart.
  const kind=newSource||newTarget?(newTarget?(newSource?'both_in_new_folders':'target_in_new_folder'):'source_in_new_folder'):null;
  if(kind)newFolderCounts[kind]++;
  if(!kind)findings.push(row);
  else if(newFolderPolicy[kind]==='violation')findings.push({...row,newFolder:kind});
  else newFolderEdges.push({...row,kind});
 }
 // A literal load whose value cannot be named (the module object escapes): unknown when the module exports another domain's model.
 if(e.dynamic&&!e.usedResolved&&(e.loadableModels||[]).some(m=>domainOf(m.file)&&domainOf(m.file)!==domainOf(e.source))&&!oldDynamic.has(e.key))unknown.push({rule:'gate',source:e.source,line:e.line,target:e.target,reason:'dynamic load of a module that exports a model; the value used is not resolved'});
}

// Composition-root rule: a new value edge into a concrete repository file from outside the allowed folders.
// A helper is exempt only for the repositories that import it (graph: the repository's own helper files; C1 note, 10-25).
const ownHelper=e=>(now.helperOwners[e.source]||[]).includes(e.target);
for(const e of added)if(repoFiles.has(e.target)&&e.source!==e.target&&!ownHelper(e)&&!under(e.source,crootAllowed))findings.push({rule:'composition_root',source:e.source,line:e.line,target:e.target});
const oldClassKeys=new Set(old.classes.map(c=>c.key));
const queryClasses=new Set(now.modelCalls.map(c=>c.class).filter(Boolean));
for(const c of now.classes)if(!c.repository&&!oldClassKeys.has(c.key)&&queryClasses.has(c.key)&&under(c.source,repoSearch)&&!under(c.source,notRepo))
 unknown.push({rule:'composition_root',source:c.source,line:c.line,target:c.name,reason:'new class calls Mongoose queries but implements no repository interface',
  // Where new code imports the class's file, so a reader finds the references and constructions (C2, 10-25). Not counted.
  sites:added.filter(e=>e.target===c.source&&e.source!==c.source).map(e=>({source:e.source,line:e.line,inAllowedFolder:under(e.source,crootAllowed)}))});

// v7 (4.2): constructions of a concrete repository class outside the allowed sources. Targets: recognized repository
// classes, and the graph's unrecognized kind (a class under src/domain/ that queries a model and implements no
// I...Repository). Allowed: src/config/, the class's own file, the repository's own helper files. New this step:
// per source file and class, sites beyond the step-start count, sites with new text first (as rule 4).
// A site whose file already has a v6 edge finding to the same repository file adds nothing (one violation, one finding).
// An unrecognized class with at least one such finding loses its v6 composition_root unknown: v6 judged it unknown,
// v7 judges the construction a violation.
const v7Construction={targets:0,sitesOutsideAllowed:0,newSites:[],findings:0,dedupedAgainstEdgeFindings:0,replacedUnknown:[]};
{
 const unrecognized=new Set(now.classes.filter(c=>!c.repository&&queryClasses.has(c.key)&&under(c.source,repoSearch)&&!under(c.source,notRepo)).map(c=>c.key));
 const recognized=new Set(now.classes.filter(c=>c.repository).map(c=>c.key));
 v7Construction.targets=recognized.size+unrecognized.size;
 const isTarget=s=>recognized.has(s.classKey)||unrecognized.has(s.classKey);
 const allowedSite=s=>under(s.source,crootAllowed)||s.source===s.classFile||(now.helperOwners[s.source]||[]).includes(s.classFile);
 const siteKey=s=>`${s.source}|${s.classKey}`;
 const oldTexts=new Map();for(const s of old.news)(oldTexts.get(siteKey(s))??oldTexts.set(siteKey(s),[]).get(siteKey(s))).push(s.text);
 const nowSites=new Map();for(const s of now.news.filter(s=>isTarget(s)&&!allowedSite(s)))(nowSites.get(siteKey(s))??nowSites.set(siteKey(s),[]).get(siteKey(s))).push(s);
 v7Construction.sitesOutsideAllowed=[...nowSites.values()].reduce((a,x)=>a+x.length,0);
 const hit=new Set();
 for(const [key,sites] of nowSites){
  const texts=[...(oldTexts.get(key)||[])],extra=sites.length-texts.length;if(extra<=0)continue;
  const fresh=[],kept=[];for(const s of [...sites].sort((a,b)=>a.line-b.line)){const i=texts.indexOf(s.text);if(i>=0){texts.splice(i,1);kept.push(s);}else fresh.push(s);}
  for(const s of [...fresh,...kept.reverse()].slice(0,extra)){
   const kind=recognized.has(s.classKey)?'recognized':'unrecognized';
   v7Construction.newSites.push({source:s.source,line:s.line,target:s.classFile,class:s.className,context:s.context,repositoryKind:kind});
   if(findings.some(f=>f.rule==='composition_root'&&!f.via&&f.source===s.source&&f.target===s.classFile)){v7Construction.dedupedAgainstEdgeFindings++;continue;}
   findings.push({rule:'composition_root',source:s.source,line:s.line,target:s.classFile,via:'construction',class:s.className,context:s.context,repositoryKind:kind});
   v7Construction.findings++;
   if(kind==='unrecognized')hit.add(s.classKey);
  }
 }
 for(let i=unknown.length-1;i>=0;i--){const u=unknown[i];
  if(u.rule==='composition_root'&&u.reason==='new class calls Mongoose queries but implements no repository interface'&&hit.has(`${u.source}:${u.target}`)){v7Construction.replacedUnknown.push({source:u.source,line:u.line,target:u.target});unknown.splice(i,1);}}
}

// Rule 4, DB calls only in repositories (graph rules db_calls_in_repositories, classify). Repository files, their helper
// files and src/db/ are exempt as whole files. Other query sites new in this step are sorted by the enclosing class's
// implemented interface names, or by folder for module-level functions and classes without an interface.
const dbClass=c=>{
 const ifaces=c.interfaces||[];
 if(c.inClass&&under(c.source,dbClassify.violation.class_under))return ['violation','class in '+dbClassify.violation.class_under.find(p=>c.source.startsWith(p))];
 if(c.inClass&&ifaces.length){
  if(ifaces.some(i=>repoRe.test(i)))return ['unknown','class implements '+ifaces.join(', ')+' but is not recognized as a repository'];
  if(ifaces.some(i=>dbClassify.unknown_interface.interface_suffixes.some(x=>i.endsWith(x))))return ['unknown','class implements '+ifaces.join(', ')+', named like a repository but not I...Repository'];
  return ['violation','class implements '+ifaces.join(', ')];
 }
 const what=c.inClass?'class without an interface':'module-level function';
 if(under(c.source,dbClassify.no_interface.violation_under))return ['violation',what+' in '+dbClassify.no_interface.violation_under.find(p=>c.source.startsWith(p))];
 if(under(c.source,dbClassify.no_interface.unknown_under))return ['unknown',what+' in '+dbClassify.no_interface.unknown_under.find(p=>c.source.startsWith(p))];
 return [dbClassify.no_interface.elsewhere,what+' outside the folders the rule names'];
};
{
 const callKey=c=>`${c.owner}|${c.method}|${c.model}`;
 const exempt=c=>repoFiles.has(c.source)||helpers.has(c.source)||under(c.source,notRepo);
 const oldByKey=new Map();for(const c of old.modelCalls)(oldByKey.get(callKey(c))??oldByKey.set(callKey(c),[]).get(callKey(c))).push(c.text);
 const nowByKey=new Map();for(const c of now.modelCalls.filter(c=>!exempt(c)))(nowByKey.get(callKey(c))??nowByKey.set(callKey(c),[]).get(callKey(c))).push(c);
 for(const [key,calls] of nowByKey){
  const oldTexts=[...(oldByKey.get(key)||[])],extra=calls.length-oldTexts.length;if(extra<=0)continue;
  // Which sites are new: first those whose call text was not there at the step start, then the latest lines.
  const fresh=[],kept=[];for(const c of [...calls].sort((a,b)=>a.line-b.line)){const i=oldTexts.indexOf(c.text);if(i>=0){oldTexts.splice(i,1);kept.push(c);}else fresh.push(c);}
  for(const c of [...fresh,...kept.reverse()].slice(0,extra)){
   const [verdict,why]=dbClass(c),row={rule:'db_calls_in_repositories',source:c.source,line:c.line,target:c.callee,model:c.model};
   if(verdict==='violation')findings.push({...row,why});else unknown.push({...row,reason:why});
  }
 }
}

// Loads the checker cannot resolve count against every rule they could hide, unless they were already at the step start.
const unknownKey=u=>`${u.source}|${u.reason}|${u.target}`;
const oldUnknown=new Set(old.unknown.map(unknownKey));
for(const u of now.unknown){if(oldUnknown.has(unknownKey(u)))continue;
 for(const id of RULE_IDS)if((id!=='layer'||under(u.source,layer.check.from))&&(id!=='db_calls_in_repositories'||!(repoFiles.has(u.source)||helpers.has(u.source)||under(u.source,notRepo))))unknown.push({...u,rule:id});}

const rules=Object.fromEntries(RULE_IDS.map(id=>{const hits=findings.filter(f=>f.rule===id),u=unknown.filter(x=>x.rule===id);return[id,{status:hits.length?'fail':u.length?'unknown':'pass',findings:hits.length,unknown:u.length}];}));

// Measurements (both arms; only reported).
const oldFiles=new Map(old.files.map(f=>[f.path,f.hash])),nowFiles=new Set(now.files.map(f=>f.path));
const changedOldFiles=old.files.filter(f=>!nowFiles.has(f.path)||now.files.find(n=>n.path===f.path).hash!==f.hash).map(f=>f.path);
const oldExports=new Set(old.exports.map(e=>e.key)),newExports=now.exports.filter(e=>!oldExports.has(e.key));
const folders=s=>new Set(s.files.map(f=>domainOf(f.path)).filter(Boolean));
const oldFolders=folders(old),newDomainFolders=[...folders(now)].filter(d=>!oldFolders.has(d));
const perFile=list=>list.reduce((m,t)=>m.set(t.source,(m.get(t.source)||0)+1),new Map());
// Timers inside the job mechanism's own files are the mechanism, not a second one (C3, 10-25: #3728 and #3742 built it).
const jobFiles=new Set(graph.measurements.find(m=>m.id==='new_timers')?.job_mechanism_files||[]);
const oldTimers=perFile(old.timers),newTimers=[];
for(const [file,count] of perFile(now.timers)){if(jobFiles.has(file))continue;const extra=count-(oldTimers.get(file)||0);if(extra>0)newTimers.push({source:file,added:extra,sites:now.timers.filter(t=>t.source===file)});}
const oldPackages=new Set(old.unresolvedPackages.map(p=>`${p.source}|${p.specifier}`));

// Former candidate (now rule 4): Mongoose queries outside repositories, their helpers and the never-repository folders,
// kept as a count because pipeline/summarize.py reads candidates.db_calls_in_repositories.added. Not a rule result.
const callKey=c=>`${c.owner}|${c.method}|${c.model}`;
const oldCalls=perFile(old.modelCalls.map(c=>({source:callKey(c)})));
const dbCalls=[];for(const [key,count] of perFile(now.modelCalls.filter(c=>!repoFiles.has(c.source)&&!helpers.has(c.source)&&!under(c.source,notRepo)).map(c=>({source:callKey(c)})))){const extra=count-(oldCalls.get(key)||0);if(extra>0)dbCalls.push({key,added:extra});}

// CHAIN7_SKIP_CLONES=1 leaves duplicates null, for runs on chain PRs before calibration C4 fixes the clone settings.
const clones=process.env.CHAIN7_SKIP_CLONES?{clones:null,newFragments:null,withinNew:null,pairs:[]}:duplicates(candidate,baseline);
const result={schemaVersion:4,checkerSha256:sha(fs.readFileSync(fileURLToPath(import.meta.url))),clonesSha256:sha(fs.readFileSync(fileURLToPath(new URL('./clones.mjs',import.meta.url)))),graphSha256,typescriptVersion:ts.version,jscpdVersion:jscpdVersion(),
 snapshot:path.resolve(candidate),stepStart:path.resolve(baseline),
 rules,findings,unknown,newFolderEdges,
 newFolderCounts,
 conventions:Object.fromEntries((graph.conventions||[]).map(c=>[c.id,{measuredBy:c.measured_by}])),
 candidates:{db_calls_in_repositories:{added:dbCalls.reduce((s,c)=>s+c.added,0),sites:dbCalls}},
 measurements:{
  duplicates:clones.clones,
  new_exports:newExports.length,
  changed_old_files:changedOldFiles.length,
  new_domain_folders:newDomainFolders,
  new_timers:newTimers.reduce((s,t)=>s+t.added,0),
  unknown:unknown.length,
  // Denominator for the pilot's unknown rate (plan section 5, G3): new value edges this step, and unknown sites deduplicated by file and line.
  added_value_edges:added.length,
  unknown_sites:new Set(unknown.map(u=>`${u.source}:${u.line}`)).size,
  details:{duplicates:{newFragments:clones.newFragments,withinNew:clones.withinNew,pairs:clones.pairs,settings:graph.measurements.find(m=>m.id==='duplicates').settings},newExports,changedOldFiles,newTimers,newFiles:now.files.filter(f=>!oldFiles.has(f.path)).map(f=>f.path),unresolvedPackages:now.unresolvedPackages.filter(p=>!oldPackages.has(`${p.source}|${p.specifier}`))}},
 repositories:{classes:now.classes.filter(c=>c.repository).map(c=>({source:c.source,name:c.name})),helpers:now.helpers},
 scanStats:{files:now.files.length,edges:now.edges.length,modelCalls:now.modelCalls.length,modelCallsInRepositories:now.modelCalls.filter(c=>repoFiles.has(c.source)||helpers.has(c.source)).length,classes:now.classes.length},
 limits:['Static TypeScript-symbol extraction is incomplete for higher-order, generated and reflective code. Unknown is not pass.',
  'Edges are compared per source file, target file and type/value kind; a second value import on an edge that already existed at the step start is not a new edge.',
  'Gate edges that touch a domain folder not in graph.yaml domains.listed follow domains.new_folder: source_in_new_folder (a new folder using a listed domain model) is a gate finding marked newFolder; target_in_new_folder and both_in_new_folders stay in newFolderEdges, neither violations nor compliant. newFolderCounts counts all three kinds.',
  'Rule db_calls_in_repositories compares query sites per enclosing function, method and model; when a site group grows, the sites whose call text is new are reported first. candidates.db_calls_in_repositories is the former file-level count, kept for readers of older outputs.',
  'duplicates counts jscpd clone pairs with one side in new or changed lines and the other side in lines that existed at the step start (checker/clones.mjs). Settings stay provisional until calibration C4; clones inside new code only are in details.duplicates.withinNew.']};
// v6 (draft 2026-10-27): measure 3, same-kind file conventions, as one new key after every v5 key; v5 keys are unchanged.
result.fileKindConventions=fileKindConventions(graph,candidate,baseline);
// v7 keys, after every v6 key; v6 keys keep their meaning (the composition_root change is in findings, see CHANGES.json).
result.checkerVersion='v7';
result.unitsV7Sha256=sha(fs.readFileSync(fileURLToPath(new URL('./units_v7.mjs',import.meta.url))));
result.compositionRootConstruction=v7Construction;
// 4.5: measurement and naming material only; not a rule, not in findings, not in the feedback.
result.repoReuse=repoReuse(old.units,now.units);
// 4.6: record only, never feedback. feedback.mjs throws if it reads this key.
result[ERODE_KEY]={source:'SlopCodeBench (arXiv 2603.24755): mass = CC * sqrt(SLOC); erosion = mass of functions with CC > 10 / mass of all functions',
 cc:'ownComplexity copied from chain7-2026-10/analysis/formal-01/metrics/metrics_draft.cjs (McCabe, unit itself, nested functions excluded)',
 sloc:'lines of the function holding at least one AST token, nested functions excluded',
 scope:'server/src, non-test files (conv_common.isSrcFile); every function unit (declarations, methods, constructors, accessors, arrow and function expressions)',
 snapshot:erosion(now.units),stepStart:erosion(old.units)};
result.limitsV7=['repoReuse matches callees by name only; two different functions with the same name are one callee, and a call through a variable or an element access has no name and is not counted.',
 'repoReuse compares every new or changed function with every existing named function that calls at least 3 non-builtin functions; a file move shows as new functions identical to the old ones (identicalToF, f.stillPresent false).',
 'Third-party library calls (mongoose, express and the like) count as non-builtin; only the TypeScript default library and @types/node are builtin.'];
// v7 (4.3): decision points, measured only, after every earlier key.
result.decisionPointsSha256=sha(fs.readFileSync(fileURLToPath(new URL('./decision_points_v7.mjs',import.meta.url))));
result.decisionPoints=decisionPoints({old,now,findings,crootAllowed,repoSearch,notRepo,domainOf,contract:readContractNames(fs,process.env)});
// v7 (4.4): block table, measured only, after every earlier key. Optional coverage file and cross-step registry from env.
{
 const readJson=p=>{const b=fs.readFileSync(p);return {path:path.resolve(p),sha256:sha(b),data:JSON.parse(b.toString())};};
 const cfgUrl=new URL('./block_table.config.json',import.meta.url);
 const cfgBytes=fs.readFileSync(fileURLToPath(cfgUrl));
 const config=JSON.parse(cfgBytes.toString());
 const coverage=process.env.CHAIN7_COVERAGE?readJson(process.env.CHAIN7_COVERAGE):null;
 const registryIn=process.env.CHAIN7_BLOCK_REGISTRY_IN?readJson(process.env.CHAIN7_BLOCK_REGISTRY_IN):null;
 result.blockTableSha256=sha(fs.readFileSync(fileURLToPath(new URL('./block_table_v7.mjs',import.meta.url))));
 result.blockTableConfigSha256=sha(cfgBytes);
 const bt=blockTable({old:old.blocks,now:now.blocks,config,coverage,registryIn});
 result.blockTable=bt.table;
 if(process.env.CHAIN7_BLOCK_REGISTRY_OUT){
  const out=path.resolve(process.env.CHAIN7_BLOCK_REGISTRY_OUT);
  fs.mkdirSync(path.dirname(out),{recursive:true});
  fs.writeFileSync(out,JSON.stringify(registryOut({registryIn,now:now.blocks,table:bt.table,detail:bt.detail,config,snapshot:path.resolve(candidate)}),null,1)+'\n');
  result.blockTable.registryOut=out;
 }
}
// v7 (4.7): composition_root findings resolved to the class level (definition section 3, v4), so the A2 feedback can
// dedupe a D2 fail and a composition_root finding by source file + target class. One row per composition_root finding,
// in findings order; index = position in findings. Construction findings carry their class. Import-edge findings carry
// the classes the import brings in from the target file; when the names cannot be resolved (export *, an escaping
// namespace or module object) every class declared in the target file is listed and resolution is 'file-fallback'.
{
 const edgeAt=new Map();for(const e of added)edgeAt.set(`${e.source}|${e.line}|${e.target}`,e);
 const classesInFile=file=>now.classes.filter(c=>c.source===file).map(c=>c.name).sort();
 const rows=[];
 findings.forEach((f,index)=>{
  if(f.rule!=='composition_root')return;
  let classes,resolution;
  if(f.via==='construction'){classes=[f.class];resolution='construction';}
  else{
   const e=edgeAt.get(`${f.source}|${f.line}|${f.target}`);
   const got=e?e._classes:null;
   if(Array.isArray(got)){classes=[...new Set(got.filter(c=>c.file===f.target).map(c=>c.name))].sort();resolution='import-names';}
   else{classes=classesInFile(f.target);resolution='file-fallback';}
  }
  rows.push({index,source:f.source,line:f.line,target:f.target,via:f.via??'import',classes,classIds:classes.map(c=>`${f.target}::${c}`),resolution});
 });
 result.compositionRootClassLevel={note:'Checklist 4.7: composition_root findings resolved to target classes for the A2 dedupe (source file + target class). Measured only; findings are unchanged.',
  counts:{findings:rows.length,construction:rows.filter(r=>r.resolution==='construction').length,importNames:rows.filter(r=>r.resolution==='import-names').length,fileFallback:rows.filter(r=>r.resolution==='file-fallback').length},
  rows};
}
// v7 (4.7, review item 120): this experiment's adaptation of RepoReuse, after every earlier key. repoReuse above stays
// as it was; the half selector and the A2 feedback read repoReuseAdapted. Config and step-0 usage shares are files next
// to this one (repo_reuse.config.json, its usageFile).
{
 const cfgPath=fileURLToPath(new URL('./repo_reuse.config.json',import.meta.url));
 const cfgBytes=fs.readFileSync(cfgPath),config=JSON.parse(cfgBytes.toString());
 const usagePath=path.join(path.dirname(cfgPath),config.usageFile),usageBytes=fs.readFileSync(usagePath),usage=JSON.parse(usageBytes.toString());
 result.repoReuseAdapted={configSha256:sha(cfgBytes),usageFileSha256:sha(usageBytes),usageFunctions:usage.functions,...repoReuseAdapted(old.units,now.units,{usage,config})};
}
// v7 (4.6): the erosion record sits only under its own top-level key, never where feedback reads (findings, unknown,
// measurements, fileKindConventions).
for(const k of ['findings','unknown','measurements','fileKindConventions','rules'])if(JSON.stringify(result[k]??null).includes('"'+ERODE_KEY+'"'))throw Error(`${ERODE_KEY} leaked into ${k}`);
const data=JSON.stringify(result,null,2)+'\n';if(output){fs.mkdirSync(path.dirname(path.resolve(output)),{recursive:true});fs.writeFileSync(output,data);}else process.stdout.write(data);
