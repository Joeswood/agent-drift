// Checklist 4.7 (review item 120): callee usage shares on one snapshot (W1 step-0), for the generic-callee cut of
// repoReuseAdapted. For each callee name: how many function units of server/src (non-test) call it through a
// project-internal call (units_v7 projectCallees), and the share of all function units. The cut itself (genericUsagePct)
// lives in repo_reuse.config.json; this file only measures.
// Program setup copies analyze.mjs scan() (same graph settings, tsconfig and module resolution).
// Usage: node reuse_usage_v7.mjs SNAPSHOT OUT_JSON [LABEL]
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import {fileURLToPath} from 'node:url';
import {depRoot,depRequire,graph,graphSha256} from './graph.mjs';
import {collectUnits,usageShares} from './units_v7.mjs';
const [snapshot,out,label]=process.argv.slice(2);
if(!snapshot||!out)throw Error('Usage: node reuse_usage_v7.mjs SNAPSHOT OUT_JSON [LABEL]');
const ts=depRequire('typescript');
const sha=b=>crypto.createHash('sha256').update(b).digest('hex');
const walk=p=>!fs.existsSync(p)?[]:fs.readdirSync(p,{withFileTypes:true}).flatMap(x=>x.isDirectory()?walk(path.join(p,x.name)):[path.join(p,x.name)]);
const root=path.resolve(snapshot,graph.repository.server_root);
const files=walk(path.join(root,graph.repository.scan)).filter(x=>/\.[cm]?[jt]sx?$/.test(x)&&!x.endsWith('.d.ts'));
const cfg=ts.readConfigFile(path.resolve(snapshot,graph.repository.tsconfig),ts.sys.readFile);if(cfg.error)throw Error('Unreadable tsconfig');
const opts=ts.parseJsonConfigFileContent(cfg.config,ts.sys,root).options;
const resolve=(name,file)=>ts.resolveModuleName(name,file,opts,ts.sys).resolvedModule||ts.resolveModuleName(name,path.join(depRoot,'__resolution__.ts'),opts,ts.sys).resolvedModule;
const host=ts.createCompilerHost(opts);host.resolveModuleNames=(names,containing)=>names.map(n=>resolve(n,containing));
const program=ts.createProgram(files,opts,host),tc=program.getTypeChecker();
const rel=f=>path.relative(root,f).replaceAll('\\','/');
const units=collectUnits({ts,program,tc,files,rel});
const u=usageShares(units);
const data={schema:'repo-reuse-usage/1',label:label??null,snapshot:path.resolve(snapshot),graphSha256,
 generatorSha256:sha(fs.readFileSync(fileURLToPath(import.meta.url))),unitsV7Sha256:sha(fs.readFileSync(fileURLToPath(new URL('./units_v7.mjs',import.meta.url)))),
 counted:'function units of server/src (non-test, units_v7 collectUnits); a unit counts once per callee name; only project-internal calls (resolved, every declaration in non-test src/)',
 functions:u.functions,names:u.names};
fs.mkdirSync(path.dirname(path.resolve(out)),{recursive:true});
fs.writeFileSync(out,JSON.stringify(data,null,1)+'\n');
process.stdout.write(JSON.stringify({out:path.resolve(out),functions:u.functions,names:u.names.length})+'\n');
