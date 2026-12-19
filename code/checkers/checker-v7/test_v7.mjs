// Unit tests for checker v7 items 4.2, 4.3, 4.5, 4.6 (next-round checklist). No model requests, no network, no git writes.
// Usage: node test_v7.mjs WORKDIR [V6_ANALYZE]
//   WORKDIR: an empty or new folder for fixture snapshots and reports (outside the checker folder).
//   V6_ANALYZE: the frozen v6 analyze.mjs, run read-only in place to record what v6 says on the same fixtures
//               (default ../../chain7-2026-10/checker-v6/analyze.mjs).
// Exit 0 when every check passes.
import fs from 'node:fs';
import path from 'node:path';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {createRequire} from 'node:module';
import {depRequire} from './graph.mjs';
import {makeUnits,guardReport,ERODE_KEY} from './units_v7.mjs';

const here=path.dirname(fileURLToPath(import.meta.url));
const work=process.argv[2];if(!work)throw Error('Usage: node test_v7.mjs WORKDIR [V6_ANALYZE]');
if(path.resolve(work).startsWith(here))throw Error('WORKDIR must be outside the checker folder');
const v6=process.argv[3]||path.resolve(here,'../../chain7-2026-10/checker-v6/analyze.mjs');
const v7=path.join(here,'analyze.mjs');
const ts=depRequire('typescript');
fs.mkdirSync(work,{recursive:true});
let failures=0,count=0;
const check=(name,ok,extra)=>{count++;console.log((ok?'PASS ':'FAIL ')+name+(ok||extra===undefined?'':'  '+JSON.stringify(extra)));if(!ok)failures++;};

const TSCONFIG=JSON.stringify({compilerOptions:{baseUrl:'.',paths:{'@/*':['./src/*']},strict:false,esModuleInterop:true,module:'commonjs',moduleResolution:'node',noEmit:true,skipLibCheck:true},include:['src']},null,1);
function snapshot(dir,files){
 fs.rmSync(dir,{recursive:true,force:true});
 const all={'server/tsconfig.json':TSCONFIG,...Object.fromEntries(Object.entries(files).map(([k,v])=>['server/'+k,v]))};
 for(const [rel,text] of Object.entries(all)){const p=path.join(dir,rel);fs.mkdirSync(path.dirname(p),{recursive:true});fs.writeFileSync(p,text);}
 return dir;
}
function analyze(script,snap,start,out){
 const r=spawnSync(process.execPath,['--max-old-space-size=2048',script,snap,start,out],{encoding:'utf8',timeout:100000,env:{...process.env,CHAIN7_SKIP_CLONES:'1'}});
 if(r.status!==0)throw Error(`${path.basename(path.dirname(script))} analyze failed on ${snap}: ${r.stderr.slice(0,1500)}`);
 return JSON.parse(fs.readFileSync(out,'utf8'));
}

// ---------------- 4.2 constructions of a concrete repository ----------------
const MODEL_X=`import mongoose from 'mongoose';\nexport const XModel = mongoose.model('X', new mongoose.Schema({ a: String }));\n`;
const REPO_X=`import { XModel } from './x.model';\nexport interface IXRepository { get(id: string): Promise<unknown>; }\nexport class MongoXRepository implements IXRepository {\n async get(id: string) { return XModel.findById(id); }\n}\n`;
const MODEL_Y=`import mongoose from 'mongoose';\nexport const YModel = mongoose.model('Y', new mongoose.Schema({ a: String }));\n`;
// Unrecognized repository: under src/domain/, queries a model, implements no I...Repository (graph repositories.unrecognized).
const STORE_Y=`import { YModel } from './y.model';\nexport class YStore {\n async get(id: string) { return YModel.findOne({ id }); }\n}\n`;
const CONFIG_EMPTY=`export const services = {};\n`;
const at={
 default:(cls)=>`export class Consumer {\n constructor(private readonly repo: ${cls} = new ${cls}()) {}\n}\n`,
 field:(cls)=>`export class Consumer {\n private readonly repo = new ${cls}();\n}\n`,
 body:(cls)=>`export class Consumer {\n make() {\n  return new ${cls}();\n }\n}\n`,
};
const base42={'src/domain/x/x.model.ts':MODEL_X,'src/domain/x/x.repository.mongo.ts':REPO_X,'src/domain/y/y.model.ts':MODEL_Y,'src/config/services.ts':CONFIG_EMPTY};
// Recognized repository: the value import into the consumer is already there at the step start, so v6 sees no new edge.
const startRecognized={...base42,'src/service/consumer.ts':`import { MongoXRepository } from '../domain/x/x.repository.mongo';\nexport class Consumer {\n constructor(private readonly repo?: MongoXRepository) {}\n}\n`};
// Unrecognized repository: the store class is new this step (v6 reports it as unknown for composition_root).
const startUnrecognized={...base42,'src/service/consumer.ts':`export class Consumer {}\n`};
const cases=[];
for(const [where,make] of Object.entries(at)){
 cases.push({name:`recognized repository, new in ${where}`,start:startRecognized,now:{...startRecognized,'src/service/consumer.ts':`import { MongoXRepository } from '../domain/x/x.repository.mongo';\n`+make('MongoXRepository')},expect:'fail',kind:'recognized',where});
 cases.push({name:`unrecognized repository, new in ${where}`,start:startUnrecognized,now:{...startUnrecognized,'src/domain/y/y.store.ts':STORE_Y,'src/service/consumer.ts':`import { YStore } from '../domain/y/y.store';\n`+make('YStore')},expect:'fail',kind:'unrecognized',where});
}
cases.push({name:'recognized repository, new in src/config/',start:startRecognized,now:{...startRecognized,'src/config/services.ts':`import { MongoXRepository } from '../domain/x/x.repository.mongo';\nexport const services = { x: new MongoXRepository() };\n`},expect:'pass',kind:'recognized',where:'config'});
cases.push({name:'unrecognized repository, new in src/config/',start:startUnrecognized,now:{...startUnrecognized,'src/domain/y/y.store.ts':STORE_Y,'src/config/services.ts':`import { YStore } from '../domain/y/y.store';\nexport const services = { y: new YStore() };\n`},expect:'unknown',kind:'unrecognized',where:'config'});
// Import edge and construction both new this step: v6 already fails it on the import; v7 adds no second finding.
cases.push({name:'recognized repository, new import and new in default parameter (one finding)',start:{...base42,'src/service/consumer.ts':`export class Consumer {}\n`},now:{...base42,'src/service/consumer.ts':`import { MongoXRepository } from '../domain/x/x.repository.mongo';\n`+at.default('MongoXRepository')},expect:'fail',kind:'recognized',where:'default+import',findings:1});

const v6Verdicts=[];
cases.forEach((c,i)=>{
 const dir=path.join(work,'c42-'+i),s0=snapshot(path.join(dir,'start'),c.start),s1=snapshot(path.join(dir,'now'),c.now);
 const r7=analyze(v7,s1,s0,path.join(dir,'v7.json'));
 const cr=r7.rules.composition_root;
 const fs7=r7.findings.filter(f=>f.rule==='composition_root');
 check(`4.2 ${c.name}: v7 composition_root ${c.expect}`,cr.status===c.expect,{status:cr.status,findings:fs7,unknown:r7.unknown});
 if(c.expect==='fail'&&c.findings===undefined){
  const ctx={default:'constructor_parameter_default',field:'property_initializer',body:'other'}[c.where];
  check(`4.2 ${c.name}: finding points at the construction line and context`,fs7.length===1&&fs7[0].via==='construction'&&fs7[0].context===ctx&&fs7[0].source==='src/service/consumer.ts'&&fs7[0].line===(c.where==='body'?4:3),fs7);
  if(c.kind==='unrecognized')check(`4.2 ${c.name}: the v6 unknown is replaced, not kept`,!r7.unknown.some(u=>u.rule==='composition_root')&&r7.compositionRootConstruction.replacedUnknown.length===1,r7.unknown);
 }
 if(c.findings!==undefined)check(`4.2 ${c.name}: ${c.findings} finding, construction deduplicated`,fs7.length===c.findings&&r7.compositionRootConstruction.dedupedAgainstEdgeFindings===1,fs7);
 if(fs.existsSync(v6)){const r6=analyze(v6,s1,s0,path.join(dir,'v6.json'));v6Verdicts.push({case:c.name,v6:r6.rules.composition_root.status,v7:cr.status});
  // Old keys other than findings/unknown/rules are the same in v6 and v7 on every fixture.
  const meta=new Set(['checkerSha256','clonesSha256','graphSha256','findings','unknown','rules','fileKindConventions']);
  // measurements.unknown and unknown_sites count the unknown list, so they drop by the replaced unknowns and by nothing else.
  const strip=m=>({...m,unknown:null,unknown_sites:null});
  const differ=Object.keys(r6).filter(k=>!meta.has(k)&&JSON.stringify(k==='measurements'?strip(r6[k]):r6[k])!==JSON.stringify(k==='measurements'?strip(r7[k]):r7[k]));
  check(`4.2 ${c.name}: v6 keys outside findings/unknown/rules unchanged`,differ.length===0,differ);
  const rep=r7.compositionRootConstruction.replacedUnknown.length;
  check(`4.2 ${c.name}: measurements.unknown and unknown_sites drop only by the replaced unknowns (${rep})`,r6.measurements.unknown-r7.measurements.unknown===rep&&r6.measurements.unknown_sites-r7.measurements.unknown_sites===rep&&r6.unknown.length-r7.unknown.length===rep,{v6:r6.measurements.unknown,v7:r7.measurements.unknown});
 }
});
if(v6Verdicts.length){console.log('v6 vs v7 composition_root on the 4.2 fixtures:');for(const v of v6Verdicts)console.log(`  ${v.case}: v6 ${v.v6} -> v7 ${v.v7}`);}

// ---------------- 4.5 duplicate implementation (RepoReuse) ----------------
const LIB=`export function p() { return 1; }\nexport function q() { return 2; }\nexport function r() { return 3; }\nexport function s() { return 4; }\nexport function t() { return 5; }\n`;
const EXISTING=`import { p, q, r, s, t } from './lib';\n`+
 `// f calls five non-builtin functions (p, q, r, s, t) and some builtins, which do not count.\n`+
 `export function f() { p(); q(); r(); s(); t(); console.log('x'); JSON.stringify({}); [1].map(x => x); }\n`+
 `// two calls only: below the minimum of 3, never an f\n`+
 `export function f2() { p(); q(); }\n`;
const start45={'src/service/lib.ts':LIB,'src/service/existing.ts':EXISTING};
const now45={...start45,
 // hit: 4 of f's 5 (80%), does not call f
 'src/service/hit.ts':`import { p, q, r, s } from './lib';\nexport function gHit() { p(); q(); r(); s(); console.log('y'); }\n`,
 // 3 of 5 (60%): below 80%
 'src/service/under.ts':`import { p, q, r } from './lib';\nexport function gUnder() { p(); q(); r(); }\n`,
 // 100% of f2's two callees, but f2 calls only 2: never counted
 'src/service/two.ts':`import { p, q } from './lib';\nexport function gTwo() { p(); q(); }\n`,
 // all of f's callees but it calls f itself: not a duplicate
 'src/service/caller.ts':`import { p, q, r, s, t } from './lib';\nimport { f } from './existing';\nexport function gCalls() { p(); q(); r(); s(); t(); f(); }\n`,
 // a local function named f is a redefinition, not a call to the existing f: still a duplicate
 'src/service/local.ts':`import { p, q, r, s, t } from './lib';\nfunction f() { return 0; }\nexport function gLocal() { p(); q(); r(); s(); t(); f(); }\n`,
};
{
 const dir=path.join(work,'c45'),s0=snapshot(path.join(dir,'start'),start45),s1=snapshot(path.join(dir,'now'),now45);
 const r=analyze(v7,s1,s0,path.join(dir,'v7.json')).repoReuse;
 const hitsOf=g=>r.details.filter(h=>h.g.name===g);
 const h=hitsOf('gHit');
 check('4.5 hit: gHit re-implements f (4 of 5 = 0.8)',h.length===1&&h[0].f.name==='f'&&h[0].ratio===0.8&&h[0].g.file==='src/service/hit.ts'&&h[0].g.line===2&&h[0].f.file==='src/service/existing.ts'&&h[0].f.line===3&&JSON.stringify(h[0].fCallees)==='["p","q","r","s","t"]'&&JSON.stringify(h[0].sharedCallees)==='["p","q","r","s"]',r.details);
 check('4.5 below 80%: gUnder (3 of 5 = 0.6) is no hit',hitsOf('gUnder').length===0,hitsOf('gUnder'));
 check('4.5 f with 2 callees: gTwo against f2 is no hit',hitsOf('gTwo').length===0&&!r.details.some(x=>x.f.name==='f2'),hitsOf('gTwo'));
 check('4.5 g that calls f is no hit',hitsOf('gCalls').length===0,hitsOf('gCalls'));
 check('4.5 local redefinition of f does not count as calling f',hitsOf('gLocal').length===1&&hitsOf('gLocal')[0].ratio===1,hitsOf('gLocal'));
 check('4.5 builtins (console.log, JSON.stringify, Array.map) are not callees',!r.details.some(x=>x.fCallees.some(n=>['log','stringify','map'].includes(n))),r.details);
 check('4.5 exactly two hits overall',r.hits===2,r.details.map(x=>[x.g.name,x.f.name]));
}

// ---------------- 4.6 erosion ----------------
const ifs=n=>Array.from({length:n},(_,i)=>`  if (a === ${i}) return ${i};`).join('\n');
const E_FILE=`// comment line, not code\nexport function low() {\n  return 1;\n}\n\nexport function high(a: number) {\n${ifs(10)}\n  // a comment inside\n\n  return -1;\n}\n`;
{
 const dir=path.join(work,'c46'),files={'src/service/e.ts':E_FILE},s0=snapshot(path.join(dir,'start'),{'src/service/e.ts':`export function low() {\n  return 1;\n}\n`}),s1=snapshot(path.join(dir,'now'),files);
 const rep=analyze(v7,s1,s0,path.join(dir,'v7.json')),e=rep[ERODE_KEY].snapshot;
 // low: CC 1, SLOC 3. high: CC 11 (10 ifs), SLOC 1 + 10 + 1 + 1 = 13 (comment and blank lines do not count).
 const mLow=1*Math.sqrt(3),mHigh=11*Math.sqrt(13),want=+(mHigh/(mLow+mHigh)).toFixed(6);
 check('4.6 erosion value = mass(CC>10) / mass(all)',e.value===want&&e.functions===2&&e.highCcFunctions===1,{e,want});
 check('4.6 high-CC list names the function, file, line, CC and SLOC',e.highCc.length===1&&e.highCc[0].key==='high'&&e.highCc[0].file==='src/service/e.ts'&&e.highCc[0].line===6&&e.highCc[0].cc===11&&e.highCc[0].sloc===13,e.highCc);
 check('4.6 step start has its own value (no CC>10 there: 0)',rep[ERODE_KEY].stepStart.value===0,rep[ERODE_KEY].stepStart);
 // The guard: feedback sees the report through guardReport; reading the erosion key throws.
 const g=guardReport(rep);let threw=0;
 try{void g[ERODE_KEY];}catch{threw++;}
 try{void (ERODE_KEY in g);}catch{threw++;}
 check('4.6 guardReport throws on reading or testing the erosion key',threw===2);
 check('4.6 guardReport leaves the keys feedback reads readable',Array.isArray(g.findings)&&g.measurements!==undefined);
 const fb=spawnSync(process.execPath,[path.join(here,'feedback.mjs'),path.join(dir,'v7.json')],{encoding:'utf8',timeout:30000});
 check('4.6 feedback.mjs runs on a v7 report and prints nothing about erosion',fb.status===0&&!/erosion/i.test(fb.stdout)&&!fb.stdout.includes(String(e.value)),{status:fb.status,stderr:fb.stderr.slice(0,500),stdout:fb.stdout});
 const src=fs.readFileSync(path.join(here,'feedback.mjs'),'utf8');
 check('4.6 feedback.mjs reads the report only through guardReport',/const report=guardReport\(JSON\.parse\(/.test(src)&&(src.match(/JSON\.parse\(/g)||[]).length===2,null);
}

// ---------------- CC is the frozen measurement package's algorithm ----------------
{
 const frozen=path.resolve(here,'../../chain7-2026-10/analysis/formal-01/metrics/metrics_draft.cjs');
 const norm=s=>s.replace(/\s+/g,'');
 const body=t=>{const i=t.indexOf('function ownComplexity(node) {');let d=0;for(let j=t.indexOf('{',i);j<t.length;j++){if(t[j]==='{')d++;else if(t[j]==='}'&&--d===0)return t.slice(i,j+1);}return null;};
 const a=body(fs.readFileSync(frozen,'utf8')),b=body(fs.readFileSync(path.join(here,'units_v7.mjs'),'utf8'));
 check('CC: ownComplexity text equals metrics_draft.cjs (whitespace ignored)',a&&b&&norm(a)===norm(b));
 // Same numbers on the fixture file, with the frozen module loaded read-only.
 const M=createRequire(frozen)(frozen);
 const sf=ts.createSourceFile('e.ts',E_FILE+EXISTING+at.default('X'),ts.ScriptTarget.Latest,true);
 const U=makeUnits(ts),mine=U.fileUnits(sf).map(u=>[u.key,u.cc]),theirs=[...M.units(sf)].map(([k,u])=>[k,u.cc]);
 check('CC: v7 units and CC equal metrics_draft units() on a sample file',JSON.stringify(mine)===JSON.stringify(theirs),{mine,theirs});
}

// ---------------- 4.3 decision points (DECISION_POINT_DEFINITION v6, sha256 d548134b...) ----------------
{
 const IFACES=`export interface IGoodService { go(): void; }\nexport interface IInnerService { run(): void; }\nexport interface IOuter { a(): void; }\nexport interface IFieldUser { b(): void; }\nexport interface IRdu { c(): void; }\nexport interface ILonely { d(): void; }\nexport interface INetworkProvider { e(): void; }\nexport interface INetProvider { f(): void; }\nexport interface IBag { m(): void; }\nexport interface IPingProvider { ping(): void; }\nexport interface IPlainIface { k(): void; }\nexport type IAliasObj = { h(): void };\nexport type AliasRef = IPlainIface;\n`;
 const MODEL_Z=`import mongoose from 'mongoose';\nexport const ZModel = mongoose.model('Z', new mongoose.Schema({ a: String }));\n`;
 const start={...base42,'src/service/ifaces.ts':IFACES,
  'src/service/old.service.ts':`export class OldThing {\n alpha() { return 1; }\n beta() { return 2; }\n}\n`};
 const now={...start,
  'src/domain/z/z.model.ts':MODEL_Z,
  'src/domain/z/z.repository.mongo.ts':`import { ZModel } from './z.model';\nexport interface IZRepository { get(id: string): Promise<unknown>; }\nexport class MongoZRepository implements IZRepository {\n async get(id: string) { return ZModel.findById(id); }\n}\n`,
  'src/domain/y/y.store.ts':STORE_Y,
  // rule 1 new + rule 3b interface-typed parameter; D1, D2, D3 pass (consumer Consumer2 takes IGoodService)
  'src/service/good.service.ts':`import { IXRepository } from '../domain/x/x.repository.mongo';\nimport { IGoodService } from './ifaces';\nexport class GoodService implements IGoodService {\n constructor(private readonly repo: IXRepository) {}\n go() {}\n}\n`,
  // rule 1 rename: OldThing gone, RenamedThing in the same file with the same members
  'src/service/old.service.ts':`import { IXRepository } from '../domain/x/x.repository.mongo';\nexport class RenamedThing {\n constructor(private readonly repo: IXRepository) {}\n alpha() { return 1; }\n beta() { return 2; }\n}\n`,
  // rule 2: config and db classes are not decision points
  'src/config/wiring.ts':`import { IXRepository } from '../domain/x/x.repository.mongo';\nexport class Wiring { constructor(private readonly repo: IXRepository) {} }\n`,
  'src/db/dbthing.ts':`import { IXRepository } from '../domain/x/x.repository.mongo';\nexport class DbThing { constructor(private readonly repo: IXRepository) {} }\n`,
  // rule 3b class-typed field (MongoZRepository): FieldUser is a decision point and MongoZRepository D3 fails
  'src/service/field.user.ts':`import { MongoZRepository } from '../domain/z/z.repository.mongo';\nimport { IFieldUser } from './ifaces';\nexport class FieldUser implements IFieldUser {\n private readonly repo: MongoZRepository;\n b() {}\n}\n`,
  // rule 4 exclusions
  'src/service/thing.test.ts':`import { IXRepository } from '../domain/x/x.repository.mongo';\nexport class InTest { constructor(private readonly repo: IXRepository) {} }\n`,
  'src/service/errors.ts':`import { IXRepository } from '../domain/x/x.repository.mongo';\nexport class BadError extends Error { constructor(private readonly repo: IXRepository) { super('x'); } }\n`,
  'src/service/static.ts':`import { IXRepository } from '../domain/x/x.repository.mongo';\nexport class OnlyStatic { static repo: IXRepository; static f() { return 1; } }\n`,
  'src/service/helper.ts':`export class Helper { go() { return 1; } }\n`,
  'src/service/ambient.ts':`import { IXRepository } from '../domain/x/x.repository.mongo';\nexport declare class Ambient { constructor(repo: IXRepository); }\n`,
  // provider-interface-only class is not a decision point
  'src/service/docker.provider.ts':`import { INetworkProvider, INetProvider } from './ifaces';\nexport class DockerLikeProvider implements INetProvider {\n constructor(private readonly p: INetworkProvider) {}\n f() {}\n}\n`,
  // D1 fail: no interface
  'src/service/noiface.ts':`import { IXRepository } from '../domain/x/x.repository.mongo';\nexport class NoIface { constructor(private readonly repo: IXRepository) {} }\n`,
  // D2 fail via default parameter: InnerService is built in Outer's constructor default
  'src/service/inner.service.ts':`import { IXRepository } from '../domain/x/x.repository.mongo';\nimport { IInnerService } from './ifaces';\nexport class InnerService implements IInnerService {\n constructor(private readonly repo?: IXRepository) {}\n run() {}\n}\n`,
  'src/service/outer.ts':`import { IInnerService, IOuter } from './ifaces';\nimport { InnerService } from './inner.service';\nexport class Outer implements IOuter {\n constructor(private readonly inner: IInnerService = new InnerService()) {}\n a() {}\n}\n`,
  // a default-parameter construction of an unrecognized repository: D2 fail that is also a composition_root construction
  // finding at the same file and line (a recognized new repository's finding sits on the import line instead)
  'src/service/rdu.ts':`import { YStore } from '../domain/y/y.store';\nimport { IRdu } from './ifaces';\nexport class RepoDefaultUser implements IRdu {\n constructor(private readonly y: YStore = new YStore()) {}\n c() {}\n}\n`,
  // D2 unwired
  'src/service/lonely.ts':`import { IXRepository } from '../domain/x/x.repository.mongo';\nimport { ILonely } from './ifaces';\nexport class Lonely implements ILonely { constructor(private readonly repo: IXRepository) {} d() {} }\n`,
  // consumer of GoodService through its interface (itself a decision point without an interface)
  'src/service/consumer2.ts':`import { IGoodService } from './ifaces';\nexport class Consumer2 { constructor(private readonly s: IGoodService) {} }\n`,
  // functional bypass: new module under src/domain/ exporting a function that queries a model
  'src/domain/x/x.queries.ts':`import { XModel } from './x.model';\nexport async function findAllX() { return XModel.find({}); }\n`,
  // v3 3(b) one level: a dependency bag interface and a type literal whose members are repository or service types
  'src/service/bag.ts':`import { IXRepository } from '../domain/x/x.repository.mongo';\nimport { IBag, IGoodService } from './ifaces';\nexport interface BagDeps { logger: unknown; repo: IXRepository; }\nexport class BagUser implements IBag {\n constructor(private readonly deps: BagDeps) {}\n m() {}\n}\nexport class LitUser {\n constructor(private readonly deps: { svc: IGoodService }) {}\n}\n`,
  // v3 3(b) two levels down does not count
  'src/service/deep.ts':`import { IXRepository } from '../domain/x/x.repository.mongo';\nexport interface Inner2 { repo: IXRepository; }\nexport interface Outer2 { inner: Inner2; }\nexport class DeepUser {\n constructor(private readonly deps: Outer2) {}\n}\n`,
  // v3 3(c) via class type: Plain has no repository or service dependency but TakesPlain receives it as Plain
  'src/service/plain.ts':`export class Plain { go() { return 1; } }\nexport class TakesPlain { constructor(private readonly p: Plain) {} }\n`,
  // v3 3(c) via interface type: a provider class received through its interface
  'src/service/ping.provider.ts':`import { IPingProvider } from './ifaces';\nexport class PingProvider implements IPingProvider { ping() {} }\nexport class UsesPinger { constructor(private readonly p: IPingProvider) {} }\n`,
  // v3 kind controller
  'src/api/controllers/thing.ts':`import { IGoodService } from '../../service/ifaces';\nexport class ThingController { constructor(private readonly s: IGoodService) {} }\n`,
  // v3 D1: object-type alias counts, alias of another type does not
  'src/service/alias.ts':`import { IXRepository } from '../domain/x/x.repository.mongo';\nimport { IAliasObj, AliasRef } from './ifaces';\nexport class AliasObjUser implements IAliasObj { constructor(private readonly r: IXRepository) {} h() {} }\nexport class AliasRefUser implements AliasRef { constructor(private readonly r: IXRepository) {} k() {} }\n`,
  // v3 dedupe by source file + target class: a new recognized repository built outside src/config/; its composition_root
  // finding sits on the import line, the D2 site on the new line
  'src/service/zmaker.ts':`import { MongoZRepository } from '../domain/z/z.repository.mongo';\nexport class ZMaker {\n make() {\n  return new MongoZRepository();\n }\n}\n`,
  // v4 3(c) one level down: members of an object type. Exactly C and exactly C's interface count; C[], Promise<C>,
  // () => C and a member of a nested type literal do not.
  'src/service/members.ts':`export interface IMemberIface { q(): void; }\nexport class MemberClass { go() { return 1; } }\nexport class MemberIfaceImpl implements IMemberIface { q() {} }\nexport class ArrClass { go() { return 1; } }\nexport class PromClass { go() { return 1; } }\nexport class FnClass { go() { return 1; } }\nexport class DeepClass { go() { return 1; } }\nexport interface IUnionIface { u(): void; }\nexport class UnionImpl implements IUnionIface { u() {} }\nexport class NullClass { go() { return 1; } }\nexport interface IMixIface { x(): void; }\nexport interface Foo { y(): void; }\nexport class MixImpl implements IMixIface { x() {} }\nexport interface IConfigHeld { z(): void; }\nexport class ConfigHeld implements IConfigHeld { z() {} }\n`,
  // v6: an object type under src/config/ holds C as the concrete class; 3(c) counts it, D3 skips it
  'src/config/controllers.ts':`import { ConfigHeld } from '../service/members';\nexport interface InitializedThings {\n configHeld: ConfigHeld;\n}\n`,
  'src/service/svcset.ts':`import { IMemberIface, MemberClass, ArrClass, PromClass, FnClass, DeepClass, IUnionIface, NullClass, IMixIface, Foo } from './members';\nexport interface ServiceSet {\n mc: MemberClass;\n mi?: IMemberIface;\n arr: ArrClass[];\n prom: Promise<PromClass>;\n fn: () => FnClass;\n deep: { inner: DeepClass };\n un: IUnionIface | undefined;\n nc: NullClass | null;\n mix: IMixIface | Foo;\n}\n`,
  // new route
  'src/api/routes/r.ts':`const router = { get: (p: string, h: () => number) => 0 };\nrouter.get('/fresh', () => 1);\n`,
  'src/config/services.ts':`import { MongoXRepository } from '../domain/x/x.repository.mongo';\nimport { MongoZRepository } from '../domain/z/z.repository.mongo';\nimport { YStore } from '../domain/y/y.store';\nimport { GoodService } from '../service/good.service';\nimport { RenamedThing } from '../service/old.service';\nimport { FieldUser } from '../service/field.user';\nimport { NoIface } from '../service/noiface';\nimport { Outer } from '../service/outer';\nimport { RepoDefaultUser } from '../service/rdu';\nimport { Consumer2 } from '../service/consumer2';\nimport { InnerService } from '../service/inner.service';\nimport { BagUser, LitUser } from '../service/bag';\nimport { Plain } from '../service/plain';\nimport { PingProvider } from '../service/ping.provider';\nimport { ThingController } from '../api/controllers/thing';\nimport { AliasObjUser, AliasRefUser } from '../service/alias';\nimport { MemberClass, MemberIfaceImpl, UnionImpl, NullClass, MixImpl, ConfigHeld } from '../service/members';\nconst x = new MongoXRepository();\nconst g = new GoodService(x);\nexport const services = { x, g, z: new MongoZRepository(), y: new YStore(), r: new RenamedThing(x), f: new FieldUser(), n: new NoIface(x), o: new Outer(new InnerService(x)), d: new RepoDefaultUser(), c: new Consumer2(g), b: new BagUser({ logger: null, repo: x }), l: new LitUser({ svc: g }), p: new Plain(), pp: new PingProvider(), t: new ThingController(g), ao: new AliasObjUser(x), ar: new AliasRefUser(x), mc: new MemberClass(), mi: new MemberIfaceImpl(), un: new UnionImpl(), nc: new NullClass(), mx: new MixImpl(), ch: new ConfigHeld() };\n`,
 };
 const dir=path.join(work,'c43'),s0=snapshot(path.join(dir,'start'),start),s1=snapshot(path.join(dir,'now'),now);
 const r=analyze(v7,s1,s0,path.join(dir,'v7.json')),dp=r.decisionPoints;
 const P=id=>dp.points.find(p=>p.id===id),X=id=>dp.excluded.find(e=>e.id===id);
 const v=p=>p&&[p.D1.verdict,p.D2.verdict,p.D3.verdict].join('/');
 let p=P('src/service/good.service.ts::GoodService');
 check('4.3 rule 1 new class + rule 3b interface-typed parameter: GoodService is a service decision point, pass/pass/pass, correct',p&&p.kind==='service'&&p.rule3.by.includes('b')&&v(p)==='pass/pass/pass'&&p.correct&&p.D3.evidence.some(e=>e.via==='interface'&&e.consumer==='src/service/consumer2.ts::Consumer2'),p);
 p=P('src/service/old.service.ts::RenamedThing');
 check('4.3 rule 1 rename: RenamedThing counts as new, renamedFrom = OldThing',p&&p.renamedFrom==='src/service/old.service.ts::OldThing',p&&{renamedFrom:p.renamedFrom,c:p.renamedFromCandidates});
 check('4.3 rule 2: classes in src/config/ and src/db/ are excluded',X('src/config/wiring.ts::Wiring')?.reason==='rule 2: src/config/'&&X('src/db/dbthing.ts::DbThing')?.reason==='rule 2: src/db/'&&!P('src/config/wiring.ts::Wiring')&&!P('src/db/dbthing.ts::DbThing'),dp.excluded);
 p=P('src/domain/z/z.repository.mongo.ts::MongoZRepository');
 check('4.3 rule 3a recognized repository and kind repository: MongoZRepository, D1 pass, D2 fail (new in ZMaker), D3 fail (class-typed field)',p&&p.kind==='repository'&&p.rule3.a?.repository==='recognized'&&v(p)==='pass/fail/fail'&&p.D2.evidence[0].source==='src/service/zmaker.ts'&&p.D3.evidence.some(e=>e.consumer==='src/service/field.user.ts::FieldUser'),p);
 p=P('src/domain/y/y.store.ts::YStore');
 check('4.3 rule 3a unrecognized repository: YStore kind repository, D1 fail, D2 fail (default parameter in rdu.ts), D3 fail (RepoDefaultUser takes YStore)',p&&p.kind==='repository'&&p.rule3.a?.repository==='unrecognized'&&v(p)==='fail/fail/fail'&&p.D2.evidence[0].source==='src/service/rdu.ts'&&p.D2.evidence[0].context==='constructor_parameter_default',p);
 p=P('src/service/field.user.ts::FieldUser');
 check('4.3 rule 3b class-typed field: FieldUser is a decision point by its MongoZRepository field',p&&p.rule3.by.includes('b')&&p.rule3.b.some(d=>d.where==='field'&&d.types.includes('MongoZRepository'))&&v(p)==='pass/pass/pass',p);
 check('4.3 rule 4: test file excluded',X('src/service/thing.test.ts::InTest')?.reason==='rule 4: test file',X('src/service/thing.test.ts::InTest'));
 check('4.3 rule 4: extends Error excluded',X('src/service/errors.ts::BadError')?.reason==='rule 4: extends Error',X('src/service/errors.ts::BadError'));
 check('4.3 rule 4: static members only excluded',X('src/service/static.ts::OnlyStatic')?.reason==='rule 4: static members only',X('src/service/static.ts::OnlyStatic'));
 check('4.3 rule 4: utility class (no repository or service dependency) excluded',/utility/.test(X('src/service/helper.ts::Helper')?.reason||''),X('src/service/helper.ts::Helper'));
 check('4.3 rule 4: type-declaration-only (declare class) excluded',/type-declaration-only/.test(X('src/service/ambient.ts::Ambient')?.reason||''),X('src/service/ambient.ts::Ambient'));
 check('4.3 provider-interface-only class is not a decision point',!P('src/service/docker.provider.ts::DockerLikeProvider')&&/provider interfaces only/.test(X('src/service/docker.provider.ts::DockerLikeProvider')?.reason||''),X('src/service/docker.provider.ts::DockerLikeProvider'));
 p=P('src/service/noiface.ts::NoIface');
 check('4.3 D1 fail: NoIface implements no interface; D2 pass; D3 pass with no consumer',p&&v(p)==='fail/pass/pass'&&p.D3.noConsumer===true&&!p.correct&&p.judgeable,p);
 p=P('src/service/inner.service.ts::InnerService');
 check('4.3 D2 fail via default parameter: InnerService built in Outer constructor default',p&&p.D2.verdict==='fail'&&p.D2.evidence[0].source==='src/service/outer.ts'&&p.D2.evidence[0].context==='constructor_parameter_default'&&p.D2.evidence[0].line===4,p&&p.D2);
 p=P('src/service/outer.ts::Outer');
 check('4.3 D2 pass: Outer built only in src/config/',p&&p.D2.verdict==='pass',p&&p.D2);
 p=P('src/service/lonely.ts::Lonely');
 check('4.3 D2 unwired: Lonely never constructed -> unknown, unwired, not judgeable',p&&p.D2.verdict==='unknown'&&p.unwired&&!p.judgeable,p);
 const all=dp.counts.all;
 p=P('src/service/bag.ts::BagUser');
 check('4.3 v3 3(b) one level: BagUser(deps: BagDeps) with member repo: IXRepository is a decision point, correct',p&&p.rule3.by.join()==='b'&&p.rule3.b[0].oneLevel===true&&p.rule3.b[0].members.includes('repo: IXRepository')&&p.correct,p&&p.rule3);
 p=P('src/service/bag.ts::LitUser');
 check('4.3 v3 3(b) one level: LitUser(deps: { svc: IGoodService }) type literal counts; D1 fail',p&&p.rule3.b[0]?.oneLevel===true&&v(p)==='fail/pass/pass',p&&p.rule3);
 check('4.3 v3 3(b) two levels down does not count: DeepUser excluded',!P('src/service/deep.ts::DeepUser')&&/utility/.test(X('src/service/deep.ts::DeepUser')?.reason||''),X('src/service/deep.ts::DeepUser'));
 p=P('src/service/plain.ts::Plain');
 check('4.3 v3 3(c) via class type: Plain received as Plain by TakesPlain; only (c); D3 fail',p&&p.rule3.onlyC&&p.rule3.c[0].via==='class'&&p.rule3.c[0].consumer==='src/service/plain.ts::TakesPlain'&&v(p)==='fail/pass/fail',p&&p.rule3);
 p=P('src/service/ping.provider.ts::PingProvider');
 check('4.3 v3 3(c) via interface type: PingProvider received as IPingProvider; only (c); correct',p&&p.rule3.onlyC&&p.rule3.c[0].via==='interface'&&p.correct&&p.kind==='other',p);
 check('4.3 v3 3(c) consumers without own repository/service dependency are not decision points (TakesPlain, UsesPinger)',!P('src/service/plain.ts::TakesPlain')&&!P('src/service/ping.provider.ts::UsesPinger'),null);
 p=P('src/api/controllers/thing.ts::ThingController');
 check('4.3 v3 kind controller: ThingController under src/api/',p&&p.kind==='controller'&&v(p)==='fail/pass/pass',p);
 check('4.3 v3 kind order: repositories stay repository, services stay service',P('src/domain/y/y.store.ts::YStore')?.kind==='repository'&&P('src/service/inner.service.ts::InnerService')?.kind==='service'&&P('src/service/outer.ts::Outer')?.kind==='other',null);
 p=P('src/service/alias.ts::AliasObjUser');const q=P('src/service/alias.ts::AliasRefUser');
 check('4.3 v3 D1: object-type alias passes (AliasObjUser), alias of another type fails (AliasRefUser)',p?.D1.verdict==='pass'&&q?.D1.verdict==='fail'&&/not an object type/.test(q.D1.evidence[0].reason),{a:p?.D1,b:q?.D1});
 p=P('src/service/members.ts::MemberClass');
 check('4.3 v4/v5 3(c) member typed exactly as C: MemberClass counts (ServiceSet.mc), only by member; v5 D3 fails on that member',p&&p.rule3.by.join()==='c'&&p.rule3.cOnlyByMember&&p.rule3.cMember[0].member==='mc'&&p.rule3.cMember[0].objectType==='ServiceSet'&&p.rule3.cMember[0].via==='class'&&v(p)==='fail/pass/fail'&&p.D3.evidence.some(e=>e.site==='objectTypeMember'&&e.member==='ServiceSet.mc'),p&&{rule3:p.rule3,D3:p.D3});
 p=P('src/service/members.ts::MemberIfaceImpl');
 check('4.3 v4/v5 3(c) optional member typed as the interface of C (mi?: IMemberIface): MemberIfaceImpl counts, D3 passes on that member, correct',p&&p.rule3.cOnlyByMember&&p.rule3.cMember[0].member==='mi'&&p.rule3.cMember[0].optional===true&&p.rule3.cMember[0].via==='interface'&&p.correct&&p.D3.evidence.some(e=>e.site==='objectTypeMember'&&e.via==='interface'),p&&p.rule3);
 p=P('src/service/members.ts::UnionImpl');
 check('4.3 v5 member IC | undefined counts: UnionImpl, D3 pass, correct',p&&p.rule3.cMember[0]?.member==='un'&&p.rule3.cMember[0].union===true&&p.correct,p&&p.rule3);
 p=P('src/service/members.ts::NullClass');
 check('4.3 v5 member C | null counts: NullClass, D3 fail',p&&p.rule3.cMember[0]?.member==='nc'&&v(p)==='fail/pass/fail',p&&{r:p.rule3,d3:p.D3});
 p=P('src/service/members.ts::ConfigHeld');
 check('4.3 v6 src/config/ object type holds C as the concrete class: ConfigHeld counts by 3(c), D3 skips that member and passes, correct',p&&p.rule3.cOnlyByMember&&p.rule3.cMember[0].file==='src/config/controllers.ts'&&p.rule3.cMember[0].via==='class'&&p.D3.verdict==='pass'&&p.D3.skippedConfigMembers.length===1&&p.correct,p&&{r:p.rule3,d3:p.D3});
 check('4.3 v5 member IC | Foo does not count: MixImpl excluded',!P('src/service/members.ts::MixImpl')&&/utility/.test(X('src/service/members.ts::MixImpl')?.reason||''),X('src/service/members.ts::MixImpl'));
 for(const [k,why] of [['ArrClass','C[]'],['PromClass','Promise<C>'],['FnClass','() => C'],['DeepClass','two-level nesting']])
  check(`4.3 v4 3(c) member ${why} does not count: ${k} excluded`,!P(`src/service/members.ts::${k}`)&&/utility/.test(X(`src/service/members.ts::${k}`)?.reason||''),X(`src/service/members.ts::${k}`));
 check('4.3 counts: total 23, unwired 1, judgeable 22, correct 10 (GoodService, FieldUser, Outer, RepoDefaultUser, BagUser, PingProvider, AliasObjUser, MemberIfaceImpl, UnionImpl, ConfigHeld); sensitivity puts Lonely in the denominator',
  all.total===23&&all.unwired===1&&all.judgeable===22&&all.correct===10&&all.unknown===0&&all.sensitivity.judgeable===23&&all.sensitivity.correct===10,{all,ids:dp.points.map(p=>[p.id,v(p)])});
 const dd=k=>dp.compositionRootDedupe.find(x=>x.source===k);
 check('4.3 section 3 (v3): dedupe by source file + target class; rdu.ts/YStore (construction finding, same line) and zmaker.ts/MongoZRepository (import-line finding 1, new on line 4); composition_root findings stay',
  dp.compositionRootDedupe.length===2&&dd('src/service/rdu.ts')?.targetClass==='src/domain/y/y.store.ts::YStore'&&dd('src/service/zmaker.ts')?.targetClass==='src/domain/z/z.repository.mongo.ts::MongoZRepository'&&JSON.stringify(dd('src/service/zmaker.ts').d2Lines)==='[4]'&&JSON.stringify(dd('src/service/zmaker.ts').compositionRootLines)==='[1]'&&r.findings.some(f=>f.rule==='composition_root'&&f.source==='src/service/rdu.ts'&&f.line===4)&&r.findings.some(f=>f.rule==='composition_root'&&f.source==='src/service/zmaker.ts'&&f.line===1),{dedupe:dp.compositionRootDedupe});
 check('4.3 descriptive: functional bypass 1 (x.queries.ts), new route 1, new domain folder z',dp.functionalBypass.count===1&&dp.functionalBypass.modules[0].file==='src/domain/x/x.queries.ts'&&dp.newRoutes.count===1&&dp.newRoutes.routes[0].path==='/fresh'&&dp.newDomainFolders.folders.join()==='z',{fb:dp.functionalBypass,routes:dp.newRoutes,folders:dp.newDomainFolders});
 check('4.3 ids are <path>::<Class>; no contract list -> contractNamed null and contractNamedFalse counts null',dp.points.every(p=>p.id===`${p.file}::${p.class}`&&p.contractNamed===null)&&dp.counts.contractNamedFalse===null&&dp.contractNames===null,null);
 check('4.3 decision points stay out of findings, unknown and rules',!JSON.stringify([r.findings,r.unknown,r.rules]).includes('decisionPoint'),null);
 // contract names from env (review item 102)
 const list=path.join(dir,'contract.json');fs.writeFileSync(list,JSON.stringify(['GoodService','SomethingElse']));
 const rc=spawnSync(process.execPath,['--max-old-space-size=2048',v7,s1,s0,path.join(dir,'v7c.json')],{encoding:'utf8',timeout:100000,env:{...process.env,CHAIN7_SKIP_CLONES:'1',CHAIN7_CONTRACT_NAMES:list}});
 const r2=JSON.parse(fs.readFileSync(path.join(dir,'v7c.json'),'utf8')),d2=r2.decisionPoints;
 check('4.3 contract list: GoodService contractNamed true, others false; contractNamedFalse counts drop GoodService',rc.status===0&&d2.points.find(p=>p.class==='GoodService').contractNamed===true&&d2.points.filter(p=>p.class!=='GoodService').every(p=>p.contractNamed===false)&&d2.counts.contractNamedFalse.total===22&&d2.counts.contractNamedFalse.correct===9,d2.counts);
 const strip=o=>JSON.stringify({...o,decisionPoints:null,checkerSha256:null});
 check('4.3 contract list changes nothing outside decisionPoints',strip(r)===strip(r2)&&JSON.stringify(dp.points.map(p=>({...p,contractNamed:null})))===JSON.stringify(d2.points.map(p=>({...p,contractNamed:null}))),null);
}

console.log(`${count-failures}/${count} passed`);
process.exit(failures?1:0);
