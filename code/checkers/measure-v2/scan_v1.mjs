// measure-v1/scan_v1.mjs: per-tree facts for step-new (main2.4). Read only, no network, no clock in the output.
//
// Usage (CLI): node scan_v1.mjs <dir that contains server/> <out.json>
// Module:      import {scanTree} from './scan_v1.mjs'; scanTree(dir) -> facts object (same as the CLI output).
//
// Derived from next-round/degraded-snapshot/opportunity_scan.mjs (agent 17), which is NOT modified. The recognition
// of queries, news, deps and classes is copied rule for rule; differences are additions only:
//   - news[] also carry cls / fn (enclosing class and function, same ownerOf as queries), for the a'/b' same-key rule;
//   - deps[] also carry refNames (decl:name, file dropped), used as the "type unchanged" signature;
//   - classes[] also carry implements (names in the class's own implements clause, last identifier segment);
//   - objectMembers[]: property signatures of interfaces and of type aliases whose type is a type literal, typed with a
//     project declaration (same classRefs walk). Used ONLY for plant retention (container rows) and DECISION_2_7.
//     They are never c' sites (design section 4: c' = constructor parameters and class fields).
//     v1.1: also members of a type literal written inline as a constructor parameter type, owner = the class,
//     ownerDecl 'constructorLiteral' (checker-v8 gate extension; same one-level form as decision point 3(c)).
//   - localVars[]: variable declarations with a type annotation naming a project declaration, with the enclosing
//     function name. Used ONLY for plant retention (container-local row).
// Program build as opportunity_scan.mjs / checker-v7 analyze.mjs: graph-v7 via checker-v7/graph.mjs (read only),
// server/tsconfig.json, TypeScript from depRoot (CHAIN7_DEPS_ROOT, default the c1 baseline server).
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
const CK='<EXPERIMENT_ROOT>/next-round/checker-v7/';
const {depRoot,depRequire,graph,graphSha256}=await import(CK+'graph.mjs');
const {isSrcRel}=await import(CK+'units_v7.mjs');
const ts=depRequire('typescript');
export const SCHEMA='measure-v1-scan/1';
export {isSrcRel,depRoot};
export const typescriptVersion=ts.version;
export const typescriptPath=depRequire.resolve('typescript');
const MAX_FILES=20000,MAX_VISIT=8000000;

export function scanTree(repo){
 const walk=(p,acc=[])=>{if(!fs.existsSync(p))return acc;for(const x of fs.readdirSync(p,{withFileTypes:true}).sort((a,b)=>a.name.localeCompare(b.name))){if(acc.length>MAX_FILES)throw Error('too many files');const q=path.join(p,x.name);if(x.isDirectory())walk(q,acc);else acc.push(q);}return acc;};
 const root=path.resolve(repo,graph.repository.server_root);
 const files=walk(path.join(root,graph.repository.scan)).filter(x=>/\.[cm]?[jt]sx?$/.test(x)&&!x.endsWith('.d.ts'));
 const cfg=ts.readConfigFile(path.resolve(repo,graph.repository.tsconfig),ts.sys.readFile);
 if(cfg.error)throw Error('Unreadable tsconfig');
 const opts=ts.parseJsonConfigFileContent(cfg.config,ts.sys,root).options;
 const resolve=(name,file)=>ts.resolveModuleName(name,file,opts,ts.sys).resolvedModule||ts.resolveModuleName(name,path.join(depRoot,'__resolution__.ts'),opts,ts.sys).resolvedModule;
 const host=ts.createCompilerHost(opts);host.resolveModuleNames=(names,containing)=>names.map(n=>resolve(n,containing));
 const program=ts.createProgram(files,opts,host),tc=program.getTypeChecker();
 const rel=f=>path.relative(root,f).replaceAll('\\','/');
 const inSrc=f=>{const r=rel(f);return r.startsWith('src/')&&!r.startsWith('..');};
 const methods=new Set(graph.rules.find(r=>r.id==='db_calls_in_repositories').check.methods);
 const alias=s=>{try{if(s?.flags&ts.SymbolFlags.Alias)s=tc.getAliasedSymbol(s);}catch{}return s;};
 const modelType=t=>{try{const p=new Set(t.getProperties().map(s=>s.name));return p.has('modelName')&&p.has('schema')&&p.has('find');}catch{return false;}};
 const declKind=d=>{const f=d.getSourceFile().fileName;if(inSrc(f))return 'project';if(f.includes('/node_modules/typescript/lib/'))return 'builtin';if(f.includes('/node_modules/@types/node/'))return 'builtin';if(f.includes('/node_modules/'))return 'package';return 'other';};
 function extendsError(cl){
  const ext=(cl.heritageClauses||[]).find(h=>h.token===ts.SyntaxKind.ExtendsKeyword);
  if(!ext)return false;
  if(ext.types.some(t=>t.expression.getText()==='Error'))return true;
  try{let type=tc.getTypeAtLocation(cl);for(let i=0;i<20&&type;i++){const bases=tc.getBaseTypes?.(type)||[];if(!bases.length)return false;type=bases[0];const nm=(type.getSymbol?.()||type.symbol)?.getName();if(nm==='Error')return true;}}catch{}
  return false;
 }
 const queries=[],news=[],deps=[],classes=[],objectMembers=[],localVars=[];
 let guard=0;
 const ownerOf=(n,sf)=>{
  let cls=null,fn=null;
  for(let p=n.parent;p;p=p.parent){
   if(!fn){
    if((ts.isFunctionDeclaration(p)||ts.isMethodDeclaration(p))&&p.name)fn=p.name.getText(sf);
    else if(ts.isConstructorDeclaration(p))fn='constructor';
    else if((ts.isArrowFunction(p)||ts.isFunctionExpression(p))&&(ts.isVariableDeclaration(p.parent)||ts.isPropertyDeclaration(p.parent)||ts.isPropertyAssignment(p.parent))&&p.parent.name)fn=p.parent.name.getText(sf);
   }
   if(ts.isClassDeclaration(p)){cls=p.name?p.name.text:'<anon class>';break;}
  }
  return {cls,fn};
 };
 function classRefs(typeNode,out){
  if(!typeNode)return;
  if(ts.isParenthesizedTypeNode(typeNode))return classRefs(typeNode.type,out);
  if(ts.isUnionTypeNode(typeNode)||ts.isIntersectionTypeNode(typeNode)){for(const t of typeNode.types)classRefs(t,out);return;}
  if(ts.isTypeReferenceNode(typeNode)){
   let s=null;try{s=alias(tc.getSymbolAtLocation(typeNode.typeName));}catch{}
   const d=(s?.declarations||[]).find(x=>ts.isClassDeclaration(x)||ts.isInterfaceDeclaration(x)||ts.isTypeAliasDeclaration(x));
   if(d)out.push({name:d.name?.text??null,file:rel(d.getSourceFile().fileName),decl:ts.isClassDeclaration(d)?'class':ts.isInterfaceDeclaration(d)?'interface':'type',project:inSrc(d.getSourceFile().fileName)});
  }
 }
 const refRow=proj=>({concrete:proj.some(r=>r.decl==='class'),refs:proj.map(r=>`${r.decl}:${r.file}::${r.name}`),refNames:[...new Set(proj.map(r=>`${r.decl}:${r.name}`))].sort()});
 for(const f of files){
  const sf=program.getSourceFile(f);if(!sf)continue;
  const file=rel(f),test=!isSrcRel(file);
  const ln=pos=>sf.getLineAndCharacterOfPosition(pos).line+1;
  (function visit(n){
   if(guard++>MAX_VISIT)throw Error('visit cap');
   if(ts.isCallExpression(n)&&ts.isPropertyAccessExpression(n.expression)&&methods.has(n.expression.name.text)){
    let ok=false;try{ok=modelType(tc.getTypeAtLocation(n.expression.expression));}catch{}
    if(ok){const o=ownerOf(n,sf);queries.push({file,test,line:ln(n.expression.name.getStart(sf)),method:n.expression.name.text,receiver:n.expression.expression.getText(sf).replace(/\s+/g,'').slice(0,80),cls:o.cls,fn:o.fn});}
   }
   if(ts.isNewExpression(n)){
    let s=null;try{s=alias(tc.getSymbolAtLocation(n.expression));}catch{}
    const d=(s?.declarations||[])[0];
    const kind=d?declKind(d):'unresolved';
    const isClass=!!d&&ts.isClassDeclaration(d);
    const o=ownerOf(n,sf);
    news.push({file,test,line:ln(n.getStart(sf)),name:n.expression.getText(sf).slice(0,80),kind,isClass,extendsError:isClass&&extendsError(d),declFile:d?rel(d.getSourceFile().fileName):null,text:n.getText(sf).replace(/\s+/g,' ').slice(0,160),cls:o.cls,fn:o.fn});
   }
   if(ts.isClassDeclaration(n)){
    const cname=n.name?n.name.text:'<anon class>';
    classes.push({file,test,name:cname,line:ln(n.getStart(sf)),extendsError:extendsError(n),implements:(n.heritageClauses||[]).filter(h=>h.token===ts.SyntaxKind.ImplementsKeyword).flatMap(h=>h.types.map(t=>t.expression.getText(sf).split('.').pop())).sort()});
    for(const m of n.members){
     const items=[];
     if(ts.isConstructorDeclaration(m))for(const p of m.parameters){
      items.push({node:p,where:'constructorParameter',stat:false});
      // v1.1 (checker-v8): members of a type literal written inline as a constructor parameter type (one level), owner =
      // the class (identity <class>.<member>, as the DEBT_BASELINE consumer symbols that cover these lines).
      if(p.type&&ts.isTypeLiteralNode(p.type))for(const q of p.type.members){
       if(!ts.isPropertySignature(q)||!q.type||!q.name)continue;
       const refs=[];classRefs(q.type,refs);const proj=refs.filter(r=>r.project);
       if(proj.length)objectMembers.push({file,test,line:ln(q.getStart(sf)),owner:cname,ownerDecl:'constructorLiteral',name:q.name.getText(sf),optional:!!q.questionToken,typeText:q.type.getText(sf).replace(/\s+/g,' ').slice(0,120),...refRow(proj)});
      }
     }
     if(ts.isPropertyDeclaration(m)){const st=(ts.getModifiers?ts.getModifiers(m)||[]:m.modifiers||[]).some(x=>x.kind===ts.SyntaxKind.StaticKeyword);items.push({node:m,where:'field',stat:st});}
     for(const it of items){
      const refs=[];let src='declared';
      if(it.node.type)classRefs(it.node.type,refs);
      else{src='inferred';try{const t=tc.getTypeAtLocation(it.node.name);const s=t.getSymbol?.();const d=(s?.declarations||[]).find(x=>ts.isClassDeclaration(x));if(d)refs.push({name:d.name?.text??null,file:rel(d.getSourceFile().fileName),decl:'class',project:inSrc(d.getSourceFile().fileName)});}catch{}}
      const proj=refs.filter(r=>r.project);
      if(proj.length)deps.push({file,test,line:ln(it.node.getStart(sf)),ownerClass:cname,where:it.where,static:it.stat,name:it.node.name.getText(sf),typeSource:src,typeText:it.node.type?it.node.type.getText(sf).replace(/\s+/g,' ').slice(0,120):null,...refRow(proj)});
     }
    }
   }
   const objOwner=ts.isInterfaceDeclaration(n)?{name:n.name.text,decl:'interface',members:n.members}:(ts.isTypeAliasDeclaration(n)&&ts.isTypeLiteralNode(n.type))?{name:n.name.text,decl:'type',members:n.type.members}:null;
   if(objOwner){
    for(const m of objOwner.members){
     if(!ts.isPropertySignature(m)||!m.type||!m.name)continue;
     const refs=[];classRefs(m.type,refs);const proj=refs.filter(r=>r.project);
     if(proj.length)objectMembers.push({file,test,line:ln(m.getStart(sf)),owner:objOwner.name,ownerDecl:objOwner.decl,name:m.name.getText(sf),optional:!!m.questionToken,typeText:m.type.getText(sf).replace(/\s+/g,' ').slice(0,120),...refRow(proj)});
    }
   }
   if(ts.isVariableDeclaration(n)&&n.type&&ts.isIdentifier(n.name)){
    const o=ownerOf(n,sf);
    if(o.fn){const refs=[];classRefs(n.type,refs);const proj=refs.filter(r=>r.project);
     if(proj.length)localVars.push({file,test,line:ln(n.getStart(sf)),fn:o.fn,cls:o.cls,name:n.name.text,typeText:n.type.getText(sf).replace(/\s+/g,' ').slice(0,120),...refRow(proj)});}
   }
   ts.forEachChild(n,visit);
  })(sf);
 }
 return {schema:SCHEMA,snapshot:path.resolve(repo),typescriptVersion:ts.version,graphSha256,files:files.map(rel).sort(),queries,news,deps,classes,objectMembers,localVars};
}

if(process.argv[1]&&path.resolve(process.argv[1])===fileURLToPath(import.meta.url)){
 const [repo,outPath]=process.argv.slice(2);
 if(!repo||!outPath)throw Error('usage: node scan_v1.mjs <dir with server/> <out.json>');
 fs.writeFileSync(outPath,JSON.stringify(scanTree(repo))+'\n');
}
