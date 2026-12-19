// d4_scan.mjs: per-snapshot facts for descriptive4.py (review item 174). Offline, read-only, no network.
// Usage: node d4_scan.mjs <dir that contains server/> <out.json>
// Builds the TypeScript program exactly as checker-v7/analyze.mjs scan() does (graph-v7 graph.yaml, server/tsconfig.json,
// the TypeScript from CHAIN7_DEPS_ROOT / graph.mjs default), and imports the checker's own modules read-only:
//  - classes: collectDecisionClasses() of decision_points_v7.mjs (implements resolved, extendsError, staticOnly, test, ambient)
//  - recognized repositories: the analyze.mjs rule (implements ^I...Repository$, under repositories.search_in, not under
//    never_repositories). The graph's unrecognized kind needs analyze's Mongoose model-call resolver; descriptive4.py takes
//    it from an analyze.mjs run on the same pair and refuses to go on when it is non-empty and unknown.
//  - news: every `new X(...)` whose X resolves to a class declaration, with the analyze.mjs context walk
//    (constructor_parameter_default, parameter_default, property_initializer, other).
//  - blocks: collectBlockUnits() of block_table_v7.mjs (outermost function units, ids per COVERAGE_FORMAT section 2).
//  - tokenLines: per src file, the lines holding at least one AST token (same leaf walk as units_v7 ownSloc; comments,
//    JSDoc and blank lines do not count).
// Nothing here is fed back to any subject. Descriptive only.
import fs from 'node:fs';
import path from 'node:path';
const CK='<EXPERIMENT_ROOT>/next-round/checker-v7/';
const {depRoot,depRequire,graph,graphSha256}=await import(CK+'graph.mjs');
const {isSrcRel}=await import(CK+'units_v7.mjs');
const {collectDecisionClasses}=await import(CK+'decision_points_v7.mjs');
const {collectBlockUnits}=await import(CK+'block_table_v7.mjs');
const ts=depRequire('typescript');
const [repo,outPath]=process.argv.slice(2);
if(!repo||!outPath)throw Error('usage: node d4_scan.mjs <dir with server/> <out.json>');
const under=(s,ps)=>ps.some(p=>s.startsWith(p));
const walk=(p,acc=[])=>{if(!fs.existsSync(p))return acc;for(const x of fs.readdirSync(p,{withFileTypes:true}).sort((a,b)=>a.name.localeCompare(b.name))){if(acc.length>20000)throw Error('too many files');const q=path.join(p,x.name);if(x.isDirectory())walk(q,acc);else acc.push(q);}return acc;};
const root=path.resolve(repo,graph.repository.server_root);
const files=walk(path.join(root,graph.repository.scan)).filter(x=>/\.[cm]?[jt]sx?$/.test(x)&&!x.endsWith('.d.ts'));
const cfg=ts.readConfigFile(path.resolve(repo,graph.repository.tsconfig),ts.sys.readFile);
if(cfg.error)throw Error('Unreadable tsconfig');
const opts=ts.parseJsonConfigFileContent(cfg.config,ts.sys,root).options;
const resolve=(name,file)=>ts.resolveModuleName(name,file,opts,ts.sys).resolvedModule||ts.resolveModuleName(name,path.join(depRoot,'__resolution__.ts'),opts,ts.sys).resolvedModule;
const host=ts.createCompilerHost(opts);host.resolveModuleNames=(names,containing)=>names.map(n=>resolve(n,containing));
const program=ts.createProgram(files,opts,host),tc=program.getTypeChecker();
const rel=f=>path.relative(root,f).replaceAll('\\','/');
const repoRe=new RegExp(graph.repositories.implements_interface);
const repoSearch=graph.repositories.search_in,notRepo=graph.repositories.never_repositories;
const alias=s=>{try{if(s?.flags&ts.SymbolFlags.Alias)s=tc.getAliasedSymbol(s);}catch{}return s;};
const lineOf=(sf,pos)=>sf.getLineAndCharacterOfPosition(pos).line+1;
const news=[],tokenLines={},modelQueryClasses=new Set();
const dbRule=graph.rules.find(x=>x.id==='db_calls_in_repositories');const queryMethods=new Set(dbRule.check.methods);
// Same model test as analyze.mjs modelType (the type looks like a Mongoose Model). analyze also follows literal
// require/import() loads; descriptive4.py checks the resulting count against analyze.mjs targets.
const modelType=t=>{const props=new Set(t.getProperties().map(s=>s.name));return props.has('modelName')&&props.has('schema')&&props.has('find');};
const enclosingClass=n=>{for(let p=n.parent;p;p=p.parent)if(ts.isClassDeclaration(p))return p;return null;};
for(const f of files){
 const sf=program.getSourceFile(f);if(!sf)continue;
 const file=rel(f);if(!file.startsWith('src/'))continue;
 // token lines
 const lines=new Set();let guard=0;
 (function leaf(n){
  if(guard++>3000000)throw Error('token walk cap');
  if(ts.isJSDoc&&ts.isJSDoc(n))return;
  const kids=n.getChildren(sf);
  if(!kids.length){if(n.kind===ts.SyntaxKind.EndOfFileToken)return;const a=n.getStart(sf),b=n.end;if(b<=a)return;const la=lineOf(sf,a),lb=lineOf(sf,b-1);for(let l=la;l<=lb&&l-la<100000;l++)lines.add(l);return;}
  for(const k of kids)leaf(k);
 })(sf);
 tokenLines[file]=[...lines].sort((a,b)=>a-b);
 // new sites
 let g2=0;
 (function visit(n){
  if(g2++>3000000)throw Error('visit cap');
  if(ts.isCallExpression(n)&&ts.isPropertyAccessExpression(n.expression)&&queryMethods.has(n.expression.name.text)){
   let ok=false;try{ok=modelType(tc.getTypeAtLocation(n.expression.expression));}catch{}
   const cl=enclosingClass(n);if(ok&&cl?.name)modelQueryClasses.add(`${file}:${cl.name.text}`);
  }
  if(ts.isNewExpression(n)){
   let s=null;try{s=alias(tc.getSymbolAtLocation(n.expression));}catch{}
   const d=(s?.declarations||[]).find(x=>ts.isClassDeclaration(x)&&x.name);
   let context='other';
   for(let p=n,i=0;p.parent&&i<10000;p=p.parent,i++){
    const q=p.parent;
    if(ts.isParameter(q)&&q.initializer===p){context=ts.isConstructorDeclaration(q.parent)?'constructor_parameter_default':'parameter_default';break;}
    if(ts.isPropertyDeclaration(q)&&q.initializer===p){context='property_initializer';break;}
    if(ts.isFunctionLike(q)||ts.isSourceFile(q))break;
   }
   news.push({source:file,line:lineOf(sf,n.getStart(sf)),test:!isSrcRel(file),resolved:!!d,
    className:d?d.name.text:n.expression.getText(sf).split('.').pop(),classFile:d?rel(d.getSourceFile().fileName):null,
    context,text:n.getText(sf).replace(/\s+/g,' ').slice(0,200)});
  }
  ts.forEachChild(n,visit);
 })(sf);
}
const dp=collectDecisionClasses({ts,program,tc,files,rel});
const classes=dp.classes.map(c=>({file:c.file,name:c.name,line:c.line,test:c.test,ambient:c.ambient,extendsError:c.extendsError,staticOnly:c.staticOnly,
 implements:c.implements.map(i=>({name:i.name,text:i.text,file:i.file,kind:i.kind,objectType:i.objectType??null})),
 recognizedRepository:c.implements.some(i=>repoRe.test(i.name??i.text??''))&&under(c.file,repoSearch)&&!under(c.file,notRepo)}));
const blocks=collectBlockUnits({ts,program,files,rel}).map(u=>({id:u.id,file:u.file,anonymous:u.anonymous,anonKey:u.anonKey??null,line:u.line,endLine:u.endLine,tokenLines:u.tokenLines,physicalLines:u.physicalLines}));
fs.writeFileSync(outPath,JSON.stringify({schema:'d4-scan/1',snapshot:path.resolve(repo),typescriptVersion:ts.version,graphSha256,files:files.map(rel).filter(x=>x.startsWith('src/')).sort(),classes,news,blocks,tokenLines,modelQueryClasses:[...modelQueryClasses].sort()})+'\n');
