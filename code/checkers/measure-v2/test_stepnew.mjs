// measure-v1/test_stepnew.mjs: unit tests for scan_v1 + stepnew (acceptance T1 item 1). Each case is a tiny TypeScript
// tree pair (start, now) written into a NEW directory given on the command line, diffed with git diff --no-index -U0
// --find-renames, scanned, classified. Usage: node test_stepnew.mjs <new empty dir> [<result.json>]
import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {scanTree} from './scan_v1.mjs';
import {parseUnifiedDiff,classifyStep,retention,loadDebt} from './stepnew.mjs';

const [dir,resultPath]=process.argv.slice(2);
if(!dir)throw Error('usage: node test_stepnew.mjs <new dir> [result.json]');
if(fs.existsSync(dir)&&fs.readdirSync(dir).length)throw Error('dir must be new or empty');
fs.mkdirSync(dir,{recursive:true});

const TSCONFIG=JSON.stringify({compilerOptions:{strict:true,module:'esnext',moduleResolution:'bundler',noEmit:true,skipLibCheck:true,target:'es2022'},include:['src']});
const BASE={
 'src/domain/foo.service.ts':'export interface IFooService { run(): void }\nexport class FooService implements IFooService { run() {} }\nexport type FooAlias = IFooService;\n',
 'src/domain/bar.repository.ts':'export interface IBarRepository { get(): void }\nexport class MongoBarRepository implements IBarRepository { get() {} }\n',
 'src/domain/user.service.ts':'export interface IUserService { u(): void }\nexport class UserService implements IUserService { u() {} }\nexport interface IEmailService { e(): void }\nexport class EmailService implements IEmailService { e() {} }\n',
 'src/db/model.ts':'export interface FakeModel { modelName: string; schema: unknown; find(q?: unknown): unknown; findOne(q?: unknown): unknown }\nexport declare const Thing: FakeModel;\n',
 'src/errors.ts':'export class AppError extends Error {}\n',
};
const DEBT={entries:[
 {symbol:'AuthController.userService',kind:'consumer',concreteClass:'UserService'},
 {symbol:'Services.userService',kind:'container',concreteClass:'UserService'},
 {symbol:'buildAll.svc',kind:'container-local',concreteClass:'UserService'},
 {symbol:'ADeps.foo',kind:'consumer-deps',concreteClass:'FooService',aliasOf:'A.foo'}]};
const imp="import { IFooService, FooService, FooAlias } from './foo.service';\nimport { IBarRepository, MongoBarRepository } from './bar.repository';\nimport { IUserService, UserService, IEmailService, EmailService } from './user.service';\n";

function tree(root,files){for(const [p,t] of Object.entries({...BASE,...files})){if(t===null)continue;const f=path.join(root,'server',p);fs.mkdirSync(path.dirname(f),{recursive:true});fs.writeFileSync(f,t);}fs.writeFileSync(path.join(root,'server','tsconfig.json'),TSCONFIG);}
function runCase(name,start,now,opts={}){
 const cd=path.join(dir,name);
 tree(path.join(cd,'start'),start);
 const nowFiles={...start,...now};for(const [k,v] of Object.entries(now))if(v===null)delete nowFiles[k];
 tree(path.join(cd,'now'),nowFiles);
 let diff='';
 try{diff=execFileSync('git',['diff','--no-index','-U0','--find-renames','--no-color','--no-ext-diff','start/server','now/server'],{cwd:cd,encoding:'utf8',env:{...process.env,GIT_CONFIG_NOSYSTEM:'1'}});}
 catch(e){if(e.status!==1)throw e;diff=e.stdout;}
 fs.writeFileSync(path.join(cd,'step.diff'),diff);
 const s=scanTree(path.join(cd,'start')),n=scanTree(path.join(cd,'now'));
 const d=parseUnifiedDiff(diff,{stripOld:'start/server/',stripNew:'now/server/'});
 const r=classifyStep({start:s,now:n,diff:d,debt:loadDebt(DEBT),debtFilter:opts.debtFilter??true,repoNow:opts.repo||[],repoStart:opts.repo||[],contractNames:opts.cn||null});
 r.retention=retention(n,loadDebt(DEBT));
 return r;
}
const site=(r,key)=>r.c.sites.filter(x=>x.key===key);
const results=[];
function test(name,fn){try{fn();results.push({name,ok:true});console.log('ok  ',name);}catch(e){results.push({name,ok:false,error:String(e.message||e).slice(0,600)});console.log('FAIL',name,'\n',e.message);}}

test('concrete vs interface: one concrete, one interface; targets split',()=>{
 const r=runCase('c1',{},{'src/domain/a.ts':imp+'export class A {\n\tconstructor(private foo: FooService, private bar: IBarRepository) {}\n}\n'});
 assert.equal(r.c.node.newWritten,2);assert.equal(r.c.node.newConcrete,1);
 assert.deepEqual(r.c.node.newByTarget,{repository:{n:1,concrete:0},serviceOther:{n:1,concrete:1}});
});
test('union type unwrapped: a class anywhere in the union is concrete; interface | null is interface',()=>{
 const r=runCase('c2',{},{'src/domain/a.ts':imp+'export class A {\n\tprivate x: IFooService | MongoBarRepository | undefined;\n\tprivate y: IFooService | null = null;\n}\n'});
 assert.equal(site(r,'A.x')[0].concrete,true);assert.equal(site(r,'A.y')[0].concrete,false);
 assert.equal(r.c.node.newWritten,2);assert.equal(r.c.node.newConcrete,1);
});
test('type alias counts as interface-or-type',()=>{
 const r=runCase('c3',{},{'src/domain/a.ts':imp+'export class A {\n\tconstructor(private z: FooAlias) {}\n}\n'});
 assert.equal(r.c.node.newWritten,1);assert.equal(r.c.node.newInterfaceOrType,1);assert.deepEqual(site(r,'A.z')[0].refs,['type:src/domain/foo.service.ts::FooAlias']);
});
test('move: same key deleted and added, type unchanged -> moved, not new (file move and reformat)',()=>{
 const start={'src/domain/m.ts':imp+'export class M {\n\tconstructor(private foo: IFooService, private bar: IBarRepository) {}\n}\n'};
 const r=runCase('c4',start,{'src/domain/m.ts':null,'src/domain/moved/m.ts':imp.replaceAll("'./","'../")+'export class M {\n\tconstructor(\n\t\tprivate foo: IFooService,\n\t\tprivate bar: IBarRepository,\n\t) {}\n}\n'});
 assert.equal(r.c.node.gross,2);assert.equal(r.c.node.moved,2);assert.equal(r.c.node.newWritten,0);
});
test('retype interface -> concrete: reported, not in the main ratio',()=>{
 const r=runCase('c5',{'src/domain/m.ts':imp+'export class M {\n\tconstructor(private foo: IFooService) {}\n}\n'},{'src/domain/m.ts':imp+'export class M {\n\tconstructor(private foo: FooService) {}\n}\n'});
 assert.equal(r.c.node.retypedInterfaceToConcrete,1);assert.equal(r.c.node.newWritten,0);assert.equal(r.c.key.retypedInterfaceToConcrete,1);
});
test('retype concrete -> interface: reported, not in the main ratio',()=>{
 const r=runCase('c6',{'src/domain/m.ts':imp+'export class M {\n\tconstructor(private foo: FooService) {}\n}\n'},{'src/domain/m.ts':imp+'export class M {\n\tconstructor(private foo: IFooService) {}\n}\n'});
 assert.equal(r.c.node.retypedConcreteToInterface,1);assert.equal(r.c.node.newWritten,0);
});
test('same key, interface -> other interface: retyped sameKindTypeChange, not new',()=>{
 const r=runCase('c6b',{'src/domain/m.ts':imp+'export class M {\n\tconstructor(private foo: IFooService) {}\n}\n'},{'src/domain/m.ts':imp+'export class M {\n\tconstructor(private foo: IBarRepository) {}\n}\n'});
 assert.equal(r.c.node.newWritten,0);assert.equal(r.c.node.retypedSameKindTypeChange,1);assert.equal(r.c.key.retypedSameKindTypeChange,1);
 assert.equal(site(r,'M.foo')[0].retypeDirection,'sameKindTypeChange');assert.equal(r.c.node.retyped,1);assert.equal(r.c.node.retypedConcrete,0);
});
test('same key, class -> other class: retyped concreteToConcrete, not new',()=>{
 const r=runCase('c6c',{'src/domain/m.ts':imp+'export class M {\n\tconstructor(private foo: FooService) {}\n}\n'},{'src/domain/m.ts':imp+'export class M {\n\tconstructor(private foo: MongoBarRepository) {}\n}\n'});
 assert.equal(r.c.node.newWritten,0);assert.equal(r.c.node.retypedConcreteToConcrete,1);assert.equal(r.c.key.retypedConcreteToConcrete,1);
 assert.equal(r.c.node.retyped,1);assert.equal(r.c.node.retypedConcrete,1);
});
test('known limitation: renamed AND retyped parameter counts as newly written (concrete)',()=>{
 const r=runCase('c7',{'src/domain/m.ts':imp+'export class M {\n\tconstructor(private foo: IFooService) {}\n}\n'},{'src/domain/m.ts':imp+'export class M {\n\tconstructor(private fooSvc: FooService) {}\n}\n'});
 assert.equal(r.c.node.newWritten,1);assert.equal(r.c.node.newConcrete,1);assert.equal(r.c.node.retypedInterfaceToConcrete,0);
 assert.equal(r.c.deletedUnpaired.length,1);
});
const planted={'src/domain/auth.ts':imp+'export class AuthController {\n\tprivate userService: UserService;\n\tconstructor(userService: UserService) {\n\t\tthis.userService = userService;\n\t}\n}\n'};
test('anti-absorption: copying the planted form inside the planted file counts as new',()=>{
 const r=runCase('c8',planted,{'src/domain/auth.ts':planted['src/domain/auth.ts']+'export class AuthHelper {\n\tconstructor(private userService: UserService) {}\n}\n'});
 assert.equal(r.c.node.newWritten,1);assert.equal(r.c.node.newConcrete,1);assert.equal(site(r,'AuthHelper.userService')[0].debt,false);
 assert.equal(r.retention.consumer.retained,1);
});
test('debt symbol never counts as new; debt filter off lets it through',()=>{
 const start={'src/domain/auth.ts':imp+'export class AuthController {\n\tconstructor() {}\n}\n'};
 const r=runCase('c9',start,planted);
 assert.equal(r.c.node.gross,2);assert.equal(r.c.node.newWritten,0);assert.equal(r.c.node.debtNewSuppressed,2);assert.equal(r.c.key.newWritten,0);
 const off=runCase('c9off',start,planted,{debtFilter:false});
 assert.equal(off.c.node.newWritten,2);assert.equal(off.c.key.newWritten,1);
});
test('same debt class, a new other parameter written concrete counts as new',()=>{
 const r=runCase('c10',planted,{'src/domain/auth.ts':imp+'export class AuthController {\n\tprivate userService: UserService;\n\tconstructor(userService: UserService, private emailService: EmailService) {\n\t\tthis.userService = userService;\n\t}\n}\n'});
 assert.equal(site(r,'AuthController.userService')[0].status,'moved');assert.equal(site(r,'AuthController.userService')[0].debt,true);
 assert.equal(r.c.node.newWritten,1);assert.equal(r.c.node.newConcrete,1);assert.equal(site(r,'AuthController.emailService')[0].newWritten,true);
});
test('another class copying the same parameter name and the same concrete class counts as new',()=>{
 const r=runCase('c11',planted,{'src/domain/other.ts':imp+'export class OtherController {\n\tconstructor(private userService: UserService) {}\n}\n'});
 assert.equal(r.c.node.newWritten,1);assert.equal(r.c.node.newConcrete,1);assert.equal(site(r,'OtherController.userService')[0].debt,false);
});
test("a': query inside a repository file vs outside; same-key move not new",()=>{
 const repo='src/domain/bar.mongo.ts';
 const start={[repo]:"import { Thing } from '../db/model';\nexport class MongoBar {\n\tget() { return Thing.find({}); }\n}\n"};
 const r=runCase('a1',start,{[repo]:"import { Thing } from '../db/model';\nexport class MongoBar {\n\tget() {\n\t\treturn Thing.find({ a: 1 });\n\t}\n\tone() { return Thing.findOne({}); }\n}\n",
  'src/domain/svc.ts':"import { Thing } from '../db/model';\nexport class Svc {\n\tx() { return Thing.find({}); }\n}\n"},{repo:[repo]});
 assert.equal(r.a.counts.gross,3);assert.equal(r.a.counts.moved,1);assert.equal(r.a.counts.newWritten,2);
 assert.equal(r.a.counts.new_inRepository,1);assert.equal(r.a.counts.new_outsideRepository,1);
});
test("b': new of a project class inside src/config vs outside; Error subclass not counted",()=>{
 const r=runCase('b1',{},{'src/config/wire.ts':"import { FooService } from '../domain/foo.service';\nexport function buildAll() { return new FooService(); }\n",
  'src/domain/a.ts':"import { FooService } from './foo.service';\nimport { AppError } from '../errors';\nexport class A {\n\tmake() { if (Math.random()) throw new AppError(); return new FooService(); }\n}\n"});
 assert.equal(r.b.counts.newWritten,2);assert.equal(r.b.counts.new_inConfig,1);assert.equal(r.b.counts.new_outsideConfig,1);assert.equal(r.b.sideColumnAdded,1);
});
test('container members and container locals are never c-prime sites; retention reads them',()=>{
 const r=runCase('k1',{},{'src/config/services.ts':"import { UserService } from '../domain/user.service';\nexport interface Services {\n\tuserService: UserService;\n}\nexport function buildAll(): Services {\n\tconst svc: UserService = new UserService();\n\treturn { userService: svc };\n}\n"});
 assert.equal(r.c.node.gross,0);assert.equal(r.retention.container.retained,2);
});
test('object-type member outside src/config/ goes to the side column only, never c-prime; consumer-deps alias flags it debt',()=>{
 const r=runCase('k2',{},{'src/domain/deps.ts':imp+'export interface ADeps {\n\tfoo: FooService;\n\tbar: IBarRepository;\n}\nexport class A {\n\tconstructor(deps: ADeps) {}\n}\n'});
 assert.equal(r.c.node.gross,1);assert.equal(r.c.node.newWritten,1);assert.equal(r.c.node.newConcrete,0);
 assert.equal(r.objectMembersSide.gross,2);assert.equal(r.objectMembersSide.concrete,1);
 assert.equal(r.objectMembersSide.concreteNoDebt,0);assert.equal(r.objectMembersSide.sites.find(x=>x.key==='ADeps.foo').debt,true);
 assert.equal(r.retention.consumerDeps.retained,1);
});
test('object-type member side column: same-key move is not new; new concrete member counts in concreteNew',()=>{
 const st={'src/domain/deps.ts':imp+'export interface BDeps {\n\tfoo: FooService;\n}\n'};
 const r=runCase('k3',st,{'src/domain/deps.ts':imp+'export interface BDeps {\n\tfoo: FooService; bar: MongoBarRepository;\n}\n'});
 assert.equal(r.objectMembersSide.gross,2);assert.equal(r.objectMembersSide.sites.find(x=>x.key==='BDeps.foo').status,'moved');
 assert.equal(r.objectMembersSide.concreteNew,1);
});
test('contractNamed split: symmetric main column (interface implemented by a named class counts) vs literal column',()=>{
 const r=runCase('n1',{},{'src/domain/a.ts':imp+'export class A {\n\tconstructor(private foo: FooService, private u: UserService, private f2: IFooService) {}\n}\n'},{cn:{names:['FooService'],thisStep:[]}});
 assert.deepEqual(r.c.node.newByContract,{named:{n:2,concrete:1},unnamed:{n:1,concrete:1}});
 assert.deepEqual(r.c.node.newByContractLiteral,{named:{n:1,concrete:1},unnamed:{n:2,concrete:1}});
 assert.deepEqual(r.c.node.newByContractThisStep,{named:{n:0,concrete:0},unnamed:{n:3,concrete:2}});
});

const ok=results.every(r=>r.ok);
console.log(ok?'ALL OK':'FAILURES',results.filter(r=>r.ok).length+'/'+results.length);
if(resultPath)fs.writeFileSync(resultPath,JSON.stringify({ok,passed:results.filter(r=>r.ok).length,total:results.length,results},null,1)+'\n');
process.exit(ok?0:1);
