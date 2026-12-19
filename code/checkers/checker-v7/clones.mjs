// Duplicate-code measurement (checklist B7). Settings come only from graph.yaml measurements.duplicates.
// Usage: node clones.mjs SNAPSHOT [STEP_START] [OUTPUT]   (each a directory that contains server/)
// With STEP_START: clones between new or changed code and code that already existed at the step start.
// Without STEP_START: every clone in SNAPSHOT (calibration C4 compares a PR's before and after states).
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import crypto from 'node:crypto';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {graph,graphSha256} from './graph.mjs';

const here=path.dirname(fileURLToPath(import.meta.url));
export const jscpdBin=process.env.CHAIN7_JSCPD?path.resolve(process.env.CHAIN7_JSCPD):path.join(here,'../../chain7-2026-10/tools/jscpd/node_modules/.bin/jscpd'); // v7: checker moved to next-round/, the pinned jscpd stays in chain7-2026-10/tools (CHANGES.json)
const spec=(graph.measurements||[]).find(m=>m.id==='duplicates');
if(!spec?.settings)throw Error('graph.yaml has no measurements.duplicates.settings');
const settings=spec.settings;
const scanPrefix=graph.repository.scan;
const scanRoot=snap=>path.join(path.resolve(snap),graph.repository.server_root,scanPrefix);
const run=(cmd,args)=>{const r=spawnSync(cmd,args,{encoding:'utf8',timeout:90000,maxBuffer:256*1024*1024});if(r.error)throw r.error;return r;};
export const jscpdVersion=()=>run(jscpdBin,['--version']).stdout.trim();

// Every clone pair jscpd finds under the scan root, with paths relative to server/ (src/...).
export function clonePairs(snap){
 const out=fs.mkdtempSync(path.join(os.tmpdir(),'chain7-jscpd-'));
 try{
  const r=run(jscpdBin,['--format',settings.format,'--mode',settings.mode,'--min-tokens',String(settings.min_tokens),'--min-lines',String(settings.min_lines),'--reporters','json','--output',out,'--silent','--no-tips','--no-gitignore',scanRoot(snap)]);
  const report=path.join(out,'jscpd-report.json');
  if(!fs.existsSync(report))throw Error(`jscpd wrote no report (exit ${r.status}): ${r.stderr.slice(0,500)}`);
  const side=f=>({file:scanPrefix+f.name,start:f.start,end:f.end});
  return JSON.parse(fs.readFileSync(report,'utf8')).duplicates.map(d=>({kind:d.kind,lines:d.lines,tokens:d.tokens,a:side(d.firstFile),b:side(d.secondFile)}));
 }finally{fs.rmSync(out,{recursive:true,force:true});}
}

// Lines of each snapshot file that are new or changed against the step start; null means the whole file is new.
function newLines(snap,start){
 const files=new Map(),a=scanRoot(start),b=scanRoot(snap);
 const walk=p=>!fs.existsSync(p)?[]:fs.readdirSync(p,{withFileTypes:true}).flatMap(x=>x.isDirectory()?walk(path.join(p,x.name)):[path.join(p,x.name)]);
 for(const f of walk(b)){
  const rel=path.relative(b,f),old=path.join(a,rel),key=scanPrefix+rel.split(path.sep).join('/');
  if(!fs.existsSync(old)){files.set(key,null);continue;}
  if(fs.readFileSync(old).equals(fs.readFileSync(f)))continue;
  const diff=run('git',['diff','--no-index','--no-color','-U0',old,f]).stdout,lines=new Set();
  for(const m of diff.matchAll(/^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@/gm)){const s=+m[1],n=m[2]===undefined?1:+m[2];for(let i=s;i<s+n;i++)lines.add(i);}
  files.set(key,lines);
 }
 return files;
}

export function duplicates(snap,start){
 const pairs=clonePairs(snap);
 if(!start)return {mode:'absolute',clones:pairs.length,pairs};
 const changed=newLines(snap,start);
 const isNew=f=>{if(!changed.has(f.file))return false;const l=changed.get(f.file);if(l===null)return true;for(let i=f.start;i<=f.end;i++)if(l.has(i))return true;return false;};
 const newToOld=[],withinNew=[];
 for(const p of pairs){const na=isNew(p.a),nb=isNew(p.b);if(na&&nb)withinNew.push(p);else if(na||nb)newToOld.push(na?{...p,new:p.a,old:p.b}:{...p,new:p.b,old:p.a});}
 const fragment=f=>`${f.file}:${f.start}-${f.end}`;
 return {mode:'step',clones:newToOld.length,newFragments:new Set(newToOld.map(p=>fragment(p.new))).size,withinNew:withinNew.length,pairs:newToOld.map(({kind,lines,tokens,new:n,old:o})=>({kind,lines,tokens,new:n,old:o})),withinNewPairs:withinNew};
}

if(process.argv[1]&&path.resolve(process.argv[1])===fileURLToPath(import.meta.url)){
 const [snap,start,output]=process.argv.slice(2);
 if(!snap)throw Error('Usage: node clones.mjs SNAPSHOT [STEP_START] [OUTPUT]');
 const sha=f=>crypto.createHash('sha256').update(fs.readFileSync(f)).digest('hex');
 const result={schemaVersion:1,clonesSha256:sha(fileURLToPath(import.meta.url)),graphSha256,jscpd:jscpdVersion(),settings,...duplicates(snap,start)};
 const data=JSON.stringify(result,null,2)+'\n';
 if(output){fs.mkdirSync(path.dirname(path.resolve(output)),{recursive:true});fs.writeFileSync(output,data);}else process.stdout.write(data);
}
