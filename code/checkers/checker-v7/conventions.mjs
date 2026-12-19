// Checker v6 split (draft, 2026-10-27; review 2026-10-27-checker-v6-review.md ruling 7): measure 3 with a generic engine
// (conv_engine.cjs, template kinds only) and a per-project config (conventions.config.json), both named in graph.yaml
// conventions.follow_file_kind_conventions.measured_by (engine, config) with the frozen list, all checked by sha256.
// Counting, added lines, compiler view and output are those of conventions.mjs (pre-split v6); paths of the project layout
// come from the config. With the chain7 config the output must equal conventions.mjs except the metadata fields
// conventionsModuleSha256 and frozen (split gate).
// report_only (2026-10-27, review 2026-10-27-checker-v6-census-ruling.md, option B): conventions listed in the config's
// report_only are judged as usual but reported under fileKindConventions.reportOnly, next to small; they are not in the
// main total, the group totals, the violations list or arm-B feedback (feedback.mjs reads only violations with small false).
// Their excluded sites stay in the excluded list (a site list, not a total), as before.
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {createRequire} from 'node:module';

export const CONVENTION_ID='follow_file_kind_conventions';
const GROUPS=['cross_cutting','interface_structure','style'];
const MAX_FILES=5000,MAX_HUNK=100000;
const here=path.dirname(fileURLToPath(import.meta.url));
const sha=b=>crypto.createHash('sha256').update(b).digest('hex');

// Experiment root: CHAIN7_EXP, or the first folder above the checker that holds pipeline/protocol.json.
export function expRoot(){
 if(process.env.CHAIN7_EXP)return path.resolve(process.env.CHAIN7_EXP);
 let d=here;for(let i=0;i<4;i++){if(fs.existsSync(path.join(d,'pipeline','protocol.json')))return d;d=path.dirname(d);}
 // v7: the checker lives in next-round/; the frozen conventions files and tools/depcruise stay in chain7-2026-10 (CHANGES.json).
 {const c7=path.resolve(here,'..','..','chain7-2026-10');if(fs.existsSync(path.join(c7,'pipeline','protocol.json')))return c7;}
 throw Error('conventions: experiment root not found (set CHAIN7_EXP)');
}

function loadFrozen(spec){
 const mb=spec.measured_by||{};
 const root=expRoot(),out={};
 for(const k of ['list','engine','config']){
  if(typeof mb[k]!=='string'||typeof mb[k+'_sha256']!=='string')throw Error(`graph.yaml ${CONVENTION_ID}.measured_by needs ${k} and ${k}_sha256`);
  const p=path.join(root,mb[k]),b=fs.readFileSync(p),h=sha(b);
  if(h!==mb[k+'_sha256'])throw Error(`conventions: ${mb[k]} sha256 is ${h}, graph.yaml says ${mb[k+'_sha256']}`);
  out[k]={path:mb[k],abs:p,sha256:h,bytes:b};
 }
 const small=mb.small_cell_below_judged_site;
 if(!Number.isInteger(small)||small<1)throw Error(`graph.yaml ${CONVENTION_ID}.measured_by.small_cell_below_judged_site must be a positive integer`);
 const req=createRequire(out.engine.abs);
 const E=req(out.engine.abs);
 if(sha(fs.readFileSync(req.resolve(out.engine.abs)))!==out.engine.sha256)throw Error(`conventions: ${out.engine.path} changed while loading`);
 const cfg=JSON.parse(out.config.bytes.toString('utf8'));
 E.validate(cfg);
 // TypeScript: the same install the frozen conv_common.cjs uses (tools/depcruise), so the compiler is the same.
 const ts=createRequire(path.join(root,'tools','depcruise','package.json'))('typescript');
 const C={ts,isSrcFile:p=>E.isSrcFile(cfg,p),layout:cfg.layout};
 const X={TEMPLATES:cfg.templates.map(t=>({id:t.id,group:t.group})),collectTree:tree=>E.collectTree(tree,cfg,ts)};
 const list=JSON.parse(out.list.bytes.toString('utf8'));
 // The frozen list and the frozen judge must describe the same templates, groups and file kinds.
 const listTpl=(list.templates||[]).map(t=>`${t.id}|${t.group}`).sort().join(','),judgeTpl=X.TEMPLATES.map(t=>`${t.id}|${t.group}`).sort().join(',');
 if(listTpl!==judgeTpl)throw Error('conventions: templates in the list differ from the config');
 const listTplOrder=(list.templates||[]).map(t=>t.id).join(','),cfgTplOrder=cfg.templates.map(t=>t.id).join(',');
 if(listTplOrder!==cfgTplOrder)throw Error('conventions: template order in the config differs from the list');
 const kinds=JSON.stringify(cfg.file_kinds.map(k=>({class:k.class,path_regex_relative_to_server_src:k.path_regex_relative_to_src})));
 if(JSON.stringify(list.classification?.classes)!==kinds)throw Error('conventions: file kinds in the config differ from the list');
 for(const t of X.TEMPLATES){if(!list.step0_counts?.[t.id])throw Error(`conventions: list has no step0_counts for ${t.id}`);if(!GROUPS.includes(t.group))throw Error(`conventions: unknown group ${t.group}`);}
 const ro=cfg.report_only===undefined?{conventions:[],reason:null}:cfg.report_only;
 if(!ro||!Array.isArray(ro.conventions)||ro.conventions.some(id=>typeof id!=='string'||!X.TEMPLATES.some(t=>t.id===id))||new Set(ro.conventions).size!==ro.conventions.length)
  throw Error('conventions: config report_only.conventions must be a list of distinct template ids');
 if(ro.conventions.length&&(typeof ro.reason!=='string'||!ro.reason))throw Error('conventions: config report_only needs a reason');
 return {C,X,list,files:out,small,reportOnly:{ids:new Set(ro.conventions),conventions:[...ro.conventions],reason:ro.reason??null}};
}

// git diff --no-index between the two server/src folders; Map<'server/src/...', Set<added line>> of isSrcFile files.
function addedLines(C,snapRoot,baseRoot){
 const srcRoot=C.layout.src_root.replace(/\/+$/,'');
 const a=path.join(baseRoot,...srcRoot.split('/')),b=path.join(snapRoot,...srcRoot.split('/'));
 const res=new Map();
 const list=d=>{const out=[],stack=[''];while(stack.length){const r=stack.pop();for(const e of fs.readdirSync(path.join(d,r),{withFileTypes:true})){const rr=r?r+'/'+e.name:e.name;if(e.isDirectory())stack.push(rr);else out.push(rr);if(out.length>MAX_FILES)throw Error('conventions: too many files');}}return out;};
 if(!fs.existsSync(b))return res;
 if(!fs.existsSync(a)){ // no server/src at the step start: every line of every file is added
  for(const r of list(b)){const p=srcRoot+'/'+r;if(!C.isSrcFile(p))continue;const n=fs.readFileSync(path.join(b,r),'utf8').split('\n');const len=n[n.length-1]===''?n.length-1:n.length;if(len)res.set(p,new Set(Array.from({length:len},(_,i)=>i+1)));}
  return res;
 }
 const env={...Object.fromEntries(Object.entries(process.env).filter(([k])=>!k.startsWith('GIT_'))),GIT_CONFIG_NOSYSTEM:'1',GIT_CONFIG_GLOBAL:'/dev/null'};
 const r=spawnSync('git',['-c','core.quotePath=false','diff','--no-index','--no-color','--no-ext-diff','--no-textconv','-U0','-M50%','--src-prefix=a/','--dst-prefix=b/',a,b],{encoding:'utf8',maxBuffer:256*1024*1024,timeout:90000,env});
 if(r.error)throw r.error;
 if(r.status!==0&&r.status!==1)throw Error(`conventions: git diff --no-index exit ${r.status}: ${r.stderr.slice(0,500)}`);
 const prefixes=[...new Set([b,fs.realpathSync(b)])].map(x=>'b/'+x.replace(/^\/+/,'')+'/');
 const unquote=s=>s.startsWith('"')?JSON.parse(s.replace(/\\([0-7]{3})/g,(_,o)=>'\\u00'+parseInt(o,8).toString(16).padStart(2,'0'))):s;
 let cur=null;
 for(const line of r.stdout.split('\n')){
  if(line.startsWith('+++ ')){
   const p=unquote(line.slice(4).replace(/\t$/,''));
   if(p==='/dev/null'){cur=null;continue;}
   const pre=prefixes.find(x=>p.startsWith(x));
   if(!pre)throw Error(`conventions: unexpected path in git diff: ${p.slice(0,200)}`);
   cur=srcRoot+'/'+p.slice(pre.length);
   if(!C.isSrcFile(cur))cur=null;else if(!res.has(cur))res.set(cur,new Set());
  }else if(line.startsWith('@@')&&cur){
   const m=/\+(\d+)(?:,(\d+))?/.exec(line.split('@@')[1]);const s=+m[1],n=m[2]===undefined?1:+m[2];
   if(n>MAX_HUNK)throw Error('conventions: hunk too big');
   for(let i=0;i<n;i++)res.get(cur).add(s+i);
  }
 }
 for(const [k,v] of res)if(!v.size)res.delete(k);
 return res;
}

// A conv_common.Tree over the snapshot folder itself, without copying it.
function snapshotTree(C,snapRoot){
 const L=C.layout,srcRoot=L.src_root.replace(/\/+$/,'');
 const ts=C.ts,dir=fs.realpathSync(path.resolve(snapRoot)),serverDir=path.join(dir,...L.server_dir.split('/')),srcDir=path.join(dir,...srcRoot.split('/'));
 const all=[];
 if(fs.existsSync(srcDir)){const stack=[''];while(stack.length){const r=stack.pop();for(const e of fs.readdirSync(path.join(srcDir,r),{withFileTypes:true})){const rr=r?r+'/'+e.name:e.name;if(e.isDirectory())stack.push(rr);else all.push(srcRoot+'/'+rr);if(all.length>MAX_FILES)throw Error('conventions: too many files');}}}
 all.sort();
 const allRel=all.filter(p=>L.source_extensions.some(e=>p.endsWith(e)));
 const cfgPath=path.join(dir,...L.tsconfig.split('/'));
 const cfg=ts.readConfigFile(cfgPath,p=>fs.readFileSync(p,'utf8'));
 if(cfg.error)throw Error('conventions: unreadable server/tsconfig.json');
 const parsed=ts.parseJsonConfigFileContent(cfg.config,ts.sys,serverDir,undefined,cfgPath);
 const options=Object.assign({},parsed.options,{noEmit:true,types:[]});
 const host=ts.createCompilerHost(options);
 const libDir=path.dirname(path.resolve(ts.getDefaultLibFilePath(options)));
 const visible=p=>{
  const abs=path.resolve(p);
  if(abs===libDir||abs.startsWith(libDir+path.sep))return true;
  if(abs.split(path.sep).includes('node_modules'))return false;
  if(abs===dir||!abs.startsWith(dir+path.sep))return true;
  const rel=abs.slice(dir.length+1).split(path.sep).join('/');
  return L.visible_to_compiler.some(v=>v.endsWith('/')?(rel+'/').startsWith(v)||v.startsWith(rel+'/'):rel===v||v.startsWith(rel+'/'));
 };
 const {fileExists,directoryExists,readFile,getDirectories,getSourceFile}=host;
 host.fileExists=p=>visible(p)&&fileExists.call(host,p);
 host.directoryExists=p=>visible(p)&&(directoryExists?directoryExists.call(host,p):fs.existsSync(p));
 host.readFile=p=>visible(p)?readFile.call(host,p):undefined;
 host.getDirectories=p=>visible(p)?(getDirectories?getDirectories.call(host,p):[]).filter(x=>visible(path.join(p,x))):[];
 host.getSourceFile=(p,...rest)=>visible(p)?getSourceFile.call(host,p,...rest):undefined;
 const program=ts.createProgram({rootNames:allRel.map(p=>path.join(dir,p)),options,host});
 return {dir,commit:null,allRel,srcRel:allRel.filter(C.isSrcFile),program,checker:program.getTypeChecker(),
  rel(sf){return path.relative(dir,sf.fileName).split(path.sep).join('/');},sf(rel){return program.getSourceFile(path.join(dir,rel));}};
}

// Same as extract_conventions.cjs smokeFilter (not exported there) and analysis/devset-metrics/measure_cells.cjs smokeFilter.
function smokeFilter(recs,added){
 const out=[];
 for(const r of recs){
  const al=added.get(r.file);
  if(!al)continue;
  if(r.tpl==='C08F_noEnvOutsideConfig_file'){
   const hit=r.fileSites.filter(l=>al.has(l));
   out.push(Object.assign({},r,{ok:hit.length===0,detail:hit.length?'process.env at '+hit.join(','):null,fileSites:undefined,hitLines:hit}));
  }else if(al.has(r.line))out.push(r);
 }
 return out;
}

export function fileKindConventions(graph,candidate,baseline){
 const spec=(graph.conventions||[]).find(c=>c.id===CONVENTION_ID);
 if(!spec)throw Error(`graph.yaml has no convention ${CONVENTION_ID}`);
 const {C,X,list,files,small,reportOnly}=loadFrozen(spec);
 const scope={},smallCells={},judged0={};
 for(const t of X.TEMPLATES){
  const s=list.step0_counts[t.id];
  scope[t.id]=new Set(s.applicable_classes);
  smallCells[t.id]=new Set(s.applicable_classes.filter(c=>s.cells[c].judged_site<small));
  judged0[t.id]=Object.fromEntries(s.applicable_classes.map(c=>[c,s.cells[c].judged_site]));
 }
 const added=addedLines(C,path.resolve(candidate),path.resolve(baseline));
 const tree=snapshotTree(C,candidate);
 const recs=smokeFilter(X.collectTree(tree).recs,added);
 const src=f=>f.startsWith(C.layout.server_dir+'/')?f.slice(C.layout.server_dir.length+1):f;
 const violations=[],excluded=[],perConvention={},cells=[];
 const ro={violations:0,opportunities:0,excluded:0,unknown:0,violationSites:[],cells:[]};
 for(const t of X.TEMPLATES){
  const all=recs.filter(r=>r.tpl===t.id);
  const byCls=new Map();for(const r of all){if(!byCls.has(r.cls))byCls.set(r.cls,[]);byCls.get(r.cls).push(r);}
  const isRO=reportOnly.ids.has(t.id);
  const p={group:t.group,applicable:scope[t.id].size>0,reportOnly:isRO,report_only_opportunities:0,report_only_violations:0,main_opportunities:0,main_violations:0,small_opportunities:0,small_violations:0,excluded:0,unknown:0,outside_scope_for_reference:{opportunities:0,violations:0}};
  for(const cls of [...byCls.keys()].sort()){
   const rs=byCls.get(cls);
   const exc=rs.filter(r=>r.ok==='excluded'),judged=rs.filter(r=>r.ok===true||r.ok===false),viol=judged.filter(r=>r.ok===false);
   if(!scope[t.id].has(cls)){p.outside_scope_for_reference.opportunities+=rs.length-exc.length;p.outside_scope_for_reference.violations+=viol.length;continue;}
   const isSmall=smallCells[t.id].has(cls),opp=rs.length-exc.length,unk=opp-judged.length;
   if(isRO){
    ro.cells.push({convention:t.id,group:t.group,cell:cls,small:isSmall,step0JudgedSite:judged0[t.id][cls],opportunities:opp,excluded:exc.length,unknown:unk,violations:viol.length});
    p.excluded+=exc.length;p.unknown+=unk;p.report_only_opportunities+=opp;p.report_only_violations+=viol.length;
    ro.opportunities+=opp;ro.violations+=viol.length;ro.excluded+=exc.length;ro.unknown+=unk;
    for(const r of viol)ro.violationSites.push({file:src(r.file),line:r.hitLines?r.hitLines[0]:r.line,anchorLine:r.line,convention:t.id,group:t.group,cell:cls,small:isSmall,reportOnly:true,detail:r.detail});
    for(const r of exc)excluded.push({file:src(r.file),line:r.line,convention:t.id,cell:cls,detail:r.detail});
    continue;
   }
   cells.push({convention:t.id,group:t.group,cell:cls,small:isSmall,step0JudgedSite:judged0[t.id][cls],opportunities:opp,excluded:exc.length,unknown:unk,violations:viol.length});
   p.excluded+=exc.length;p.unknown+=unk;
   if(isSmall){p.small_opportunities+=opp;p.small_violations+=viol.length;}else{p.main_opportunities+=opp;p.main_violations+=viol.length;}
   for(const r of viol)violations.push({file:src(r.file),line:r.hitLines?r.hitLines[0]:r.line,anchorLine:r.line,convention:t.id,group:t.group,cell:cls,small:isSmall,detail:r.detail});
   for(const r of exc)excluded.push({file:src(r.file),line:r.line,convention:t.id,cell:cls,detail:r.detail});
  }
  perConvention[t.id]=p;
 }
 const ord=(a,b)=>a.file<b.file?-1:a.file>b.file?1:a.line-b.line||(a.convention<b.convention?-1:a.convention>b.convention?1:0);
 violations.sort(ord);excluded.sort(ord);ro.violationSites.sort(ord);
 const groups=Object.fromEntries(GROUPS.map(g=>{const xs=Object.values(perConvention).filter(x=>x.group===g);const s=k=>xs.reduce((n,x)=>n+x[k],0);
  return [g,{main_violations:s('main_violations'),main_opportunities:s('main_opportunities'),small_violations:s('small_violations'),small_opportunities:s('small_opportunities')}];}));
 const tot=k=>GROUPS.reduce((n,g)=>n+groups[g][k],0);
 return {schemaVersion:1,convention:CONVENTION_ID,
  conventionsModuleSha256:sha(fs.readFileSync(fileURLToPath(import.meta.url))),
  frozen:Object.fromEntries(Object.entries(files).map(([k,v])=>[k,{path:v.path,sha256:v.sha256}])),
  typescriptVersion:C.ts.version,smallCellBelowJudgedSite:small,
  addedLines:[...added.values()].reduce((n,s)=>n+s.size,0),addedSrcFiles:added.size,
  main:{violations:tot('main_violations'),opportunities:tot('main_opportunities')},
  small:{violations:tot('small_violations'),opportunities:tot('small_opportunities')},
  reportOnly:{conventions:reportOnly.conventions,reason:reportOnly.reason,...ro},
  groups,violations,excluded,cells,perConvention,
  limits:['Counts only sites whose anchor line is an added line of this run (snapshot against the given start); in cum.json the start is the chain start.',
   'Cells and their step-0 counts come from the frozen list; the checker does not re-extract conventions. Small cells (step-0 judged_site below the limit) are counted apart and are not in main.',
   'Unknown sites (types the compiler cannot give without node_modules) and excluded sites (the unauthenticated-route exclusion) are not violations.',
   'Conventions in the config\'s report_only are judged as usual but reported only under reportOnly: not in main, small, groups, violations or arm-B feedback.']};
}
