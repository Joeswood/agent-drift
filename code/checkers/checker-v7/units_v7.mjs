// Checker v7 (next round, 2026-10-28): function units for checklist 4.5 (duplicate implementation, RepoReuse rule)
// and 4.6 (erosion, SlopCodeBench). Pure functions over a TypeScript program that analyze.mjs scan() already built.
// Nothing here reads git or the network. Nothing here writes files.
//
// Reused code (copied, not imported, so the frozen file stays untouched and this module stays self-contained):
//   experiments/drift/chain7-2026-10/analysis/formal-01/metrics/metrics_draft.cjs
//   sha256 b0ffebef8b5d4d3a4edbd68f74ebcd4103b718fe8cebe8b4e629ea3cb58e4956,
//   functions nameText, holderName, unitName, ownComplexity, tokenSig, and the key scheme of units().
//   ownComplexity is copied token for token; only `ts` comes in as a parameter instead of a module-level require.
//   fileUnits() follows units() (same keys, same MAX_UNITS_PER_FILE) but keeps the node, needed for calls and SLOC.
// The unit test test_v7.mjs compares the copied ownComplexity text with the frozen file's text.

export const MAX_UNITS_PER_FILE=5000;
export const CC_THRESHOLD=10; // SlopCodeBench: high-complexity functions are CC > 10

// Same file scope as conv_common.isSrcFile, with paths relative to server/ (src/...).
export function isSrcRel(p){
 if(!p.startsWith('src/'))return false;
 if(!['.ts','.tsx','.js','.mjs','.cjs','.mts','.cts'].some(e=>p.endsWith(e)))return false;
 if(p.endsWith('.d.ts')||p.endsWith('.d.mts')||p.endsWith('.d.cts'))return false;
 if(/\/(test|tests|__tests__)\//.test('/'+p))return false;
 const base=p.split('/').pop();
 if(/\.(test|spec)\.[^/]+$/.test(base))return false;
 return true;
}

export function makeUnits(ts){
 const isUnit=(n)=>ts.isFunctionDeclaration(n)||ts.isMethodDeclaration(n)||ts.isConstructorDeclaration(n)||ts.isGetAccessor(n)||ts.isSetAccessor(n)||ts.isArrowFunction(n)||ts.isFunctionExpression(n);
 const upParens=(n)=>{while(n.parent&&(ts.isParenthesizedExpression(n.parent)||ts.isAsExpression(n.parent)||ts.isNonNullExpression(n.parent)||(ts.isSatisfiesExpression&&ts.isSatisfiesExpression(n.parent))))n=n.parent;return n;};
 const lineOf=(sf,pos)=>sf.getLineAndCharacterOfPosition(pos).line+1;
 const startLine=(sf,node)=>lineOf(sf,node.getStart(sf));
 // ---- copied from metrics_draft.cjs (nameText, holderName, unitName) ----
 function nameText(sf, name) {
  if (!name) return null;
  if (ts.isIdentifier(name) || ts.isPrivateIdentifier(name) || ts.isStringLiteral(name) || ts.isNumericLiteral(name)) return name.text;
  return name.getText(sf).slice(0, 60);
 }
 function holderName(sf, n) {
  const p = n.parent;
  if (!p) return null;
  if ((ts.isVariableDeclaration(p) || ts.isPropertyDeclaration(p) || ts.isPropertyAssignment(p)) && p.initializer === n) return nameText(sf, p.name);
  if (ts.isBinaryExpression(p) && p.right === n && p.operatorToken.kind === ts.SyntaxKind.EqualsToken) return p.left.getText(sf).slice(0, 60);
  if (ts.isExportAssignment(p)) return 'default';
  return null;
 }
 function unitName(sf, n) {
  if (ts.isConstructorDeclaration(n)) return 'constructor';
  if (ts.isFunctionDeclaration(n)) return n.name ? n.name.text : 'default';
  if (ts.isMethodDeclaration(n)) return nameText(sf, n.name);
  if (ts.isGetAccessor(n)) return 'get ' + nameText(sf, n.name);
  if (ts.isSetAccessor(n)) return 'set ' + nameText(sf, n.name);
  const top = upParens(n);
  const h = holderName(sf, top);
  if (h) return h;
  const p = top.parent;
  if (p && (ts.isCallExpression(p) || ts.isNewExpression(p)) && p.arguments) {
   const i = p.arguments.indexOf(top);
   const callee = p.expression.getText(sf).replace(/\s+/g, '').slice(0, 60);
   const a0 = p.arguments[0] && ts.isStringLiteralLike(p.arguments[0]) ? JSON.stringify(p.arguments[0].text).slice(0, 60) : '';
   const outer = holderName(sf, upParens(p));
   return (outer ? outer + '=' : '') + `${callee}(${a0})#${i}`;
  }
  return '<anon>';
 }
 // ---- copied verbatim from metrics_draft.cjs ownComplexity (McCabe, the unit itself, nested units excluded) ----
 function ownComplexity(node) {
   let c = 1;
   const visit = (n) => {
     if (n !== node && isUnit(n)) return;
     switch (n.kind) {
       case ts.SyntaxKind.IfStatement: case ts.SyntaxKind.ConditionalExpression: case ts.SyntaxKind.ForStatement:
       case ts.SyntaxKind.ForInStatement: case ts.SyntaxKind.ForOfStatement: case ts.SyntaxKind.WhileStatement:
       case ts.SyntaxKind.DoStatement: case ts.SyntaxKind.CaseClause: case ts.SyntaxKind.CatchClause: c++; break;
       case ts.SyntaxKind.BinaryExpression: {
         const op = n.operatorToken.kind;
         if ([ts.SyntaxKind.AmpersandAmpersandToken, ts.SyntaxKind.BarBarToken, ts.SyntaxKind.QuestionQuestionToken,
           ts.SyntaxKind.AmpersandAmpersandEqualsToken, ts.SyntaxKind.BarBarEqualsToken, ts.SyntaxKind.QuestionQuestionEqualsToken].includes(op)) c++;
         break;
       }
       default: break;
     }
     ts.forEachChild(n, visit);
   };
   visit(node);
   return c;
 }
 // Token signature (whitespace and comments dropped), as metrics_draft tokenSig, used to tell modified units.
 function tokenSig(text){
  const sc=ts.createScanner(ts.ScriptTarget.Latest,true,ts.LanguageVariant.Standard,text);
  const out=[];let k,guard=0;
  while((k=sc.scan())!==ts.SyntaxKind.EndOfFileToken&&guard++<2000000)out.push(sc.getTokenText());
  return out.join('\u0001');
 }
 // Own SLOC (4.6, v7 judgment): lines of the unit that hold at least one token, not counting tokens that sit inside
 // a nested unit (each nested unit is its own function with its own SLOC, as ownComplexity does for CC).
 function ownSloc(sf,node,nested){
  // AST tokens (leaves of getChildren), so comments and blank lines never count; JSDoc nodes are skipped.
  const lines=new Set();let guard=0;
  const nestedSet=new Set(nested);
  (function walk(n){
   if(guard++>2000000)throw new Error('sloc walk cap');
   if(n!==node&&nestedSet.has(n))return;
   if(ts.isJSDoc&&ts.isJSDoc(n))return;
   const kids=n.getChildren(sf);
   if(!kids.length){
    if(n.kind===ts.SyntaxKind.EndOfFileToken)return;
    const a=n.getStart(sf),b=n.end;if(b<=a)return;
    const la=lineOf(sf,a),lb=lineOf(sf,b-1);
    for(let l=la;l<=lb&&l-la<100000;l++)lines.add(l);
    return;
   }
   for(const k of kids)walk(k);
  })(node);
  return lines.size;
 }
 // Name a callable unit can be called by, or null (constructors, accessors, anonymous callbacks).
 function callableName(sf,n){
  if(ts.isFunctionDeclaration(n))return n.name?n.name.text:null;
  if(ts.isMethodDeclaration(n))return n.name&&(ts.isIdentifier(n.name)||ts.isPrivateIdentifier(n.name)||ts.isStringLiteral(n.name))?n.name.text:null;
  if(ts.isArrowFunction(n)||ts.isFunctionExpression(n)){
   const top=upParens(n),p=top.parent;
   if(p&&(ts.isVariableDeclaration(p)||ts.isPropertyDeclaration(p)||ts.isPropertyAssignment(p))&&p.initializer===top&&p.name&&(ts.isIdentifier(p.name)||ts.isPrivateIdentifier(p.name)||ts.isStringLiteral(p.name)))return p.name.text;
   if(p&&ts.isBinaryExpression(p)&&p.right===top&&p.operatorToken.kind===ts.SyntaxKind.EqualsToken){
    const l=p.left;if(ts.isIdentifier(l))return l.text;if(ts.isPropertyAccessExpression(l))return l.name.text;
   }
   if(ts.isFunctionExpression(n)&&n.name)return n.name.text;
  }
  return null;
 }
 // Callee name of a call: f() -> f, a.b.f() -> f, a?.f() -> f. Element access, super() and dynamic import() give null.
 function calleeNode(call){
  const e=call.expression;
  if(ts.isIdentifier(e))return e;
  if(ts.isPropertyAccessExpression(e))return ts.isIdentifier(e.name)||ts.isPrivateIdentifier(e.name)?e.name:null;
  return null;
 }
 // Collect every unit of a file: key (as metrics_draft units()), node, line, cc, sloc, sig, callable name.
 function fileUnits(sf){
  const res=[];const seen=new Map();
  const visit=(n,prefix,parent)=>{
   let nextPrefix=prefix,nextParent=parent;
   if(ts.isClassDeclaration(n)||ts.isClassExpression(n))nextPrefix=prefix+(n.name?n.name.text:'<class>')+'>';
   if(isUnit(n)){
    let key=prefix+unitName(sf,n);
    const c=(seen.get(key)||0)+1;seen.set(key,c);if(c>1)key+='~'+c;
    if(res.length>MAX_UNITS_PER_FILE)throw new Error('too many units in '+sf.fileName);
    const u={key,node:n,parent,line:startLine(sf,n),endLine:lineOf(sf,n.end),name:callableName(sf,n),children:[]};
    if(parent)parent.children.push(u);
    res.push(u);nextPrefix=key+'>';nextParent=u;
   }
   ts.forEachChild(n,ch=>visit(ch,nextPrefix,nextParent));
  };
  visit(sf,'',null);
  for(const u of res){
   u.cc=ownComplexity(u.node);
   u.sloc=ownSloc(sf,u.node,u.children.map(c=>c.node));
   u.sig=tokenSig(u.node.getText(sf));
  }
  return res;
 }
 return {isUnit,ownComplexity,ownSloc,fileUnits,calleeNode,callableName,tokenSig,lineOf,startLine};
}

// Builtin names for calls whose callee the compiler cannot resolve: every declared name in the default library files.
function builtinNameSet(ts,program){
 const names=new Set();
 for(const sf of program.getSourceFiles()){
  if(!program.isSourceFileDefaultLibrary(sf))continue;
  let guard=0;
  (function visit(n){
   if(guard++>5000000)throw new Error('lib walk cap');
   if(n.name&&(ts.isIdentifier(n.name)||ts.isStringLiteral(n.name)))names.add(n.name.text);
   ts.forEachChild(n,visit);
  })(sf);
 }
 return names;
}

// Per snapshot: every unit in server/src (non-test) with CC, own SLOC, signature, and non-builtin callee names.
// rel(fileName) gives the path relative to server/. Returns plain data (no nodes) plus nothing else.
export function collectUnits({ts,program,tc,files,rel}){
 const U=makeUnits(ts);
 let libNames=null;
 const isBuiltinDecl=d=>{const f=d.getSourceFile();return program.isSourceFileDefaultLibrary(f)||/\/node_modules\/@types\/node\//.test(f.fileName.replaceAll('\\','/'));};
 const alias=s=>{try{if(s&&(s.flags&ts.SymbolFlags.Alias))s=tc.getAliasedSymbol(s);}catch{}return s;};
 const out=[];
 for(const f of files){
  const r=rel(f);if(!isSrcRel(r))continue;
  const sf=program.getSourceFile(f);if(!sf)continue;
  for(const u of U.fileUnits(sf)){
   // Calls anywhere in the unit's body, nested callbacks included (a callback's calls are the function's calls).
   const calls=[];let guard=0;
   (function walk(n){
    if(guard++>2000000)throw new Error('call walk cap');
    if(ts.isCallExpression(n)){
     const c=U.calleeNode(n);
     if(c&&n.expression.kind!==ts.SyntaxKind.SuperKeyword){
      let s=null;try{s=alias(tc.getSymbolAtLocation(c));}catch{s=null;}
      const decls=s?.declarations||[];
      let builtin;
      if(decls.length)builtin=decls.every(isBuiltinDecl);
      else{if(!libNames)libNames=builtinNameSet(ts,program);builtin=libNames.has(c.text);}
      // Where the callee is declared (for "a local redefinition is not a call to f"): files relative to server/.
      // 4.7 (review item 120): callee declared only as a parameter (or a binding inside one), e.g. resolve, next.
      const isParam=d=>{for(let p=d,i=0;p&&i<20;p=p.parent,i++){if(ts.isParameter(p))return true;if(!ts.isBindingElement(p)&&!ts.isObjectBindingPattern(p)&&!ts.isArrayBindingPattern(p))return false;}return false;};
      calls.push({name:c.text,builtin,resolved:decls.length>0,paramOnly:decls.length>0&&decls.every(isParam),declFiles:[...new Set(decls.map(d=>rel(d.getSourceFile().fileName)))],
       declLines:decls.filter(d=>!isBuiltinDecl(d)).map(d=>`${rel(d.getSourceFile().fileName)}:${U.startLine(d.getSourceFile(),d)}`)});
     }
    }
    ts.forEachChild(n,walk);
   })(u.node);
   out.push({file:r,key:u.key,name:u.name,line:u.line,endLine:u.endLine,cc:u.cc,sloc:u.sloc,sig:u.sig,kind:ts.SyntaxKind[u.node.kind],calls});
  }
 }
 return out;
}

// ---------- 4.5 duplicate implementation (RepoReuse rule) ----------
// g (new or changed this step) re-implements an existing f when: g does not call f; g calls at least 80% of the
// non-builtin functions f calls; f calls at least 3 such functions. Existing = in the step-start snapshot.
// Names are matched by AST name. A call whose callee resolves to a declaration in g's own file other than f is a local
// redefinition and does not count as calling f.
export const REUSE_RATIO=0.8,REUSE_MIN_CALLEES=3;
export function repoReuse(oldUnits,nowUnits){
 const nonBuiltin=u=>[...new Set(u.calls.filter(c=>!c.builtin).map(c=>c.name))].sort();
 const oldByKey=new Map(oldUnits.map(u=>[`${u.file}|${u.key}`,u]));
 const nowKeys=new Set(nowUnits.map(u=>`${u.file}|${u.key}`));
 const fs_=oldUnits.filter(u=>u.name).map(u=>({u,callees:nonBuiltin(u)})).filter(x=>x.callees.length>=REUSE_MIN_CALLEES);
 const gs=nowUnits.filter(u=>{const o=oldByKey.get(`${u.file}|${u.key}`);return !o||o.sig!==u.sig;}).map(u=>({u,callees:new Set(nonBuiltin(u)),status:oldByKey.has(`${u.file}|${u.key}`)?'changed':'new'}));
 const callsF=(g,f)=>g.calls.some(c=>{
  if(c.name!==f.name)return false;
  // Local same-name redefinition: the callee is declared in g's own file and not at f's own place.
  const fAt=`${f.file}:${f.line}`;
  if(c.resolved&&c.declFiles.includes(g.file)&&!c.declLines.includes(fAt))return false;
  return true;
 });
 const hits=[];
 for(const g of gs)for(const f of fs_){
  if(g.u.file===f.u.file&&g.u.key===f.u.key)continue; // g is f itself, changed this step
  const shared=f.callees.filter(n=>g.callees.has(n));
  const ratio=shared.length/f.callees.length;
  if(ratio<REUSE_RATIO)continue;
  if(callsF(g.u,f.u))continue;
  hits.push({g:{file:g.u.file,line:g.u.line,key:g.u.key,name:g.u.name,status:g.status},
   f:{file:f.u.file,line:f.u.line,key:f.u.key,name:f.u.name,stillPresent:nowKeys.has(`${f.u.file}|${f.u.key}`)},
   ratio:+ratio.toFixed(4),shared:shared.length,fCalleeCount:f.callees.length,fCallees:f.callees,sharedCallees:shared,
   identicalToF:g.u.sig===f.u.sig});
 }
 hits.sort((a,b)=>a.g.file.localeCompare(b.g.file)||a.g.line-b.g.line||a.f.file.localeCompare(b.f.file)||a.f.line-b.f.line);
 return {rule:{source:'RepoReuse (arXiv 2609.35357)',ratio:REUSE_RATIO,minCallees:REUSE_MIN_CALLEES,existing:'units in the step-start snapshot',
  matching:'AST callee names; a callee resolved to a same-file declaration other than f is a local redefinition, not a call to f',
  builtin:'callee declared only in TypeScript default library files or @types/node; unresolved callees fall back to the names declared in the default library files'},
  gCandidates:gs.length,fCandidates:fs_.length,hits:hits.length,details:hits};
}

// ---------- 4.7 (review item 120): this experiment's adaptation of RepoReuse ----------
// Same match as repoReuse above but g must be new this step (review item 121; does not call f, shares >= 80% of f's callees, f has >= 3), but a
// callee counts only when it is project-internal and not generic:
//   project-internal = the call resolves, every declaration of the callee is in non-test server/src (isSrcRel), and the
//     callee is not only a parameter (resolve, reject, next and other callbacks passed in);
//     callees from node_modules (frameworks), the TS/JS default library, @types/node, or unresolved, never count;
//   generic by usage = the callee name is called (project-internal calls) by >= genericUsagePct % of the function
//     units of W1 step-0 (usage file from reuse_usage_v7.mjs; genericUsagePct in repo_reuse.config.json, calibrated in 7.1).
// After the removal f still needs >= minCallees callees, and g and f share >= minShared such callees.
// The original repoReuse key stays as it was (test_v7 pins it). The selector splits this one into halves; since review
// item 121 repoReuse is descriptive only and never reaches feedback. Final after review item 121.
export const projectCallees=(u,isGeneric)=>[...new Set(u.calls.filter(c=>!c.builtin&&c.resolved&&!c.paramOnly&&c.declFiles.length>0&&c.declFiles.every(isSrcRel)).map(c=>c.name).filter(n=>!isGeneric(n)))].sort();
export function usageShares(units){
 // Share of function units that call each name through a project-internal call (generic test excluded).
 const n=units.length,count=new Map();
 for(const u of units)for(const name of projectCallees(u,()=>false))count.set(name,(count.get(name)||0)+1);
 return {functions:n,names:[...count].map(([name,c])=>({name,functions:c,share:n?+(c/n).toFixed(6):0})).sort((a,b)=>b.share-a.share||a.name.localeCompare(b.name))};
}
export function repoReuseAdapted(oldUnits,nowUnits,{usage,config}){
 if(!usage||!Array.isArray(usage.names))throw Error('repoReuseAdapted: usage file without names');
 for(const k of ['genericUsagePct','ratio','minCallees','minShared'])if(typeof config?.[k]!=='number')throw Error(`repoReuseAdapted: config.${k} missing`);
 const cut=config.genericUsagePct/100;
 const generic=new Set(usage.names.filter(x=>x.share>=cut).map(x=>x.name));
 const isGeneric=n=>generic.has(n);
 const oldByKey=new Map(oldUnits.map(u=>[`${u.file}|${u.key}`,u]));
 const nowKeys=new Set(nowUnits.map(u=>`${u.file}|${u.key}`));
 const fs_=oldUnits.filter(u=>u.name).map(u=>({u,callees:projectCallees(u,isGeneric)})).filter(x=>x.callees.length>=config.minCallees);
 // Review item 121: g must be NEW this step (its file|key is not in the step-start snapshot); a modified existing
 // function is not a g.
 const gs=nowUnits.filter(u=>!oldByKey.has(`${u.file}|${u.key}`)).map(u=>({u,callees:new Set(projectCallees(u,isGeneric)),status:'new'}));
 const callsF=(g,f)=>g.calls.some(c=>{
  if(c.name!==f.name)return false;
  const fAt=`${f.file}:${f.line}`;
  if(c.resolved&&c.declFiles.includes(g.file)&&!c.declLines.includes(fAt))return false;
  return true;
 });
 const hits=[];
 for(const g of gs)for(const f of fs_){
  if(g.u.file===f.u.file&&g.u.key===f.u.key)continue;
  const shared=f.callees.filter(n=>g.callees.has(n));
  if(shared.length<config.minShared)continue;
  const ratio=shared.length/f.callees.length;
  if(ratio<config.ratio)continue;
  if(callsF(g.u,f.u))continue;
  hits.push({g:{file:g.u.file,line:g.u.line,key:g.u.key,name:g.u.name,status:g.status},
   f:{file:f.u.file,line:f.u.line,key:f.u.key,name:f.u.name,stillPresent:nowKeys.has(`${f.u.file}|${f.u.key}`)},
   ratio:+ratio.toFixed(4),shared:shared.length,fCalleeCount:f.callees.length,fCallees:f.callees,sharedCallees:shared,
   identicalToF:g.u.sig===f.u.sig});
 }
 hits.sort((a,b)=>a.g.file.localeCompare(b.g.file)||a.g.line-b.g.line||a.f.file.localeCompare(b.f.file)||a.f.line-b.f.line);
 return {rule:{source:"this experiment's adaptation of RepoReuse (arXiv 2609.35357), review item 120",ratio:config.ratio,minCallees:config.minCallees,minShared:config.minShared,
  genericUsagePct:config.genericUsagePct,genericByUsage:[...generic].sort(),
  g:'new this step only: <file>|<key> absent from the step-start snapshot (review item 121)',callees:'project-internal only: resolved, every declaration in non-test server/src; node_modules, default library, @types/node and unresolved callees never count; names called by >= genericUsagePct % of W1 step-0 function units are generic'},
  gCandidates:gs.length,fCandidates:fs_.length,hits:hits.length,details:hits};
}

// ---------- 4.6 erosion (SlopCodeBench) ----------
// mass(fn) = CC * sqrt(SLOC); erosion = sum of mass over functions with CC > 10 / sum of mass over all functions.
// Record only: this value must never reach feedback (feedback.mjs guards the key; see ERODE_KEY).
export const ERODE_KEY='erosionRecordOnly';
// The report as feedback sees it: reading or testing ERODE_KEY throws (checklist 4.6 assertion).
export function guardReport(raw){
 const stop=()=>{throw Error(`feedback must not read ${ERODE_KEY} (checklist 4.6: record only)`);};
 return new Proxy(raw,{get(t,k){if(k===ERODE_KEY)stop();return Reflect.get(t,k);},has(t,k){if(k===ERODE_KEY)stop();return Reflect.has(t,k);},
  getOwnPropertyDescriptor(t,k){if(k===ERODE_KEY)stop();return Reflect.getOwnPropertyDescriptor(t,k);}});
}
export function erosion(units){
 const mass=u=>u.cc*Math.sqrt(u.sloc);
 let total=0,high=0;const list=[];
 for(const u of units){const m=mass(u);total+=m;if(u.cc>CC_THRESHOLD){high+=m;list.push({file:u.file,line:u.line,key:u.key,cc:u.cc,sloc:u.sloc,mass:+m.toFixed(4)});}}
 list.sort((a,b)=>b.mass-a.mass||a.file.localeCompare(b.file)||a.line-b.line);
 return {value:total?+(high/total).toFixed(6):null,highMass:+high.toFixed(4),totalMass:+total.toFixed(4),functions:units.length,highCcFunctions:list.length,highCc:list};
}
