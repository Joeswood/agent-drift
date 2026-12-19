// checker-v8/test_gate_v8.mjs: unit tests for gate_v8 (acceptance T2 item 1). Tiny TypeScript tree pairs written into
// a NEW directory given on the command line; diff = git diff --no-index; graph report synthetic (checker-v7 analyze.mjs
// is not run on fixtures). Usage: node test_gate_v8.mjs <new empty dir> [<result.json>]
import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
import {gateV8,renderItems,debtPairsOf,diffNoIndex,forbiddenHits,W} from './gate_v8.mjs';

const [dir,resultPath]=process.argv.slice(2);
if(!dir)throw Error('usage: node test_gate_v8.mjs <new dir> [result.json]');
if(fs.existsSync(dir)&&fs.readdirSync(dir).length)throw Error('dir must be new or empty');
fs.mkdirSync(dir,{recursive:true});
const TSCONFIG=JSON.stringify({compilerOptions:{strict:true,module:'esnext',moduleResolution:'bundler',noEmit:true,skipLibCheck:true,target:'es2022'},include:['src']});
const BASE={
 'src/domain/foo.service.ts':'export interface IFooService { run(): void }\nexport class FooService implements IFooService { run() {} }\n',
 'src/domain/bar.repository.ts':'export interface IBarRepository { get(): void }\nexport class MongoBarRepository implements IBarRepository { get() {} }\n',
 'src/domain/user.service.ts':'export interface IUserService { u(): void }\nexport class UserService implements IUserService { u() {} }\nexport interface IEmailService { e(): void }\nexport class EmailService implements IEmailService { e() {} }\n',
};
const imp="import { IFooService, FooService } from './foo.service';\nimport { IBarRepository, MongoBarRepository } from './bar.repository';\nimport { IUserService, UserService, IEmailService, EmailService } from './user.service';\n";
const DEBT={entries:[
 {symbol:'AuthController.userService',kind:'consumer',concreteClass:'UserService',file:'server/src/domain/auth.ts'},
 {symbol:'ADeps.foo',kind:'consumer-deps',concreteClass:'FooService',file:'server/src/domain/adeps.ts',aliasOf:'A.foo'}]};
const EMPTY={findings:[],compositionRootClassLevel:{rows:[]},decisionPoints:{points:[]}};
const planted=imp+'export class AuthController {\n\tprivate userService: UserService;\n\tconstructor(userService: UserService) {\n\t\tthis.userService = userService;\n\t}\n}\n';
function tree(root,files){for(const [p,t] of Object.entries({...BASE,...files})){if(t===null)continue;const f=path.join(root,'server',p);fs.mkdirSync(path.dirname(f),{recursive:true});fs.writeFileSync(f,t);}fs.writeFileSync(path.join(root,'server','tsconfig.json'),TSCONFIG);}
const texts=[];
function run(name,start,now,{report=EMPTY,switches={},candidates=null}={}){
 const cd=path.join(dir,name);
 tree(path.join(cd,'start'),start);
 const nf={...start,...now};for(const [k,v] of Object.entries(now))if(v===null)delete nf[k];
 tree(path.join(cd,'now'),nf);
 const r=gateV8({startDir:path.join(cd,'start'),nowDir:path.join(cd,'now'),report,switches,debtJson:DEBT,candidatesJson:candidates});
 fs.writeFileSync(path.join(cd,'feedback.txt'),r.text);texts.push({name,text:r.text});
 return r;
}
const results=[];
const vA=r=>r.debtVanished.filter(x=>x.symbol==='AuthController.userService');   // the fixture has no ADeps, so that alias is always gone
function test(name,fn){try{fn();results.push({name,ok:true});console.log('ok  ',name);}catch(e){results.push({name,ok:false,error:String(e.stack||e).slice(0,800)});console.log('FAIL',name,'\n',e.stack);}}
const P={'src/domain/auth.ts':planted};

// ---- the seven situations (design section 6)
test('situation 1, in place: listed site untouched, an unrelated edit in the same class -> nothing named',()=>{
 const r=run('s1',P,{'src/domain/auth.ts':planted.replace('this.userService = userService;','this.userService = userService;\n\t\tvoid 0;')});
 assert.equal(r.counts.named,0);assert.equal(vA(r).length,0);assert.equal(r.text,W.none+'\n');
});
test('situation 2, renamed: old identity counts as vanished; the renamed concrete parameter is a new identity and is named (same as the measure)',()=>{
 const r=run('s2',P,{'src/domain/auth.ts':planted.replaceAll('userService','users')});
 assert.equal(vA(r).length,1);assert.equal(vA(r)[0].status,'gone');
 assert.equal(r.counts.dependency,1);assert.match(r.text,/AuthController\.users\b/);assert.doesNotMatch(r.text,/userService/);
});
test('situation 3, file moved: identity kept, not named, not vanished, counted as relocated',()=>{
 const r=run('s3',P,{'src/domain/auth.ts':null,'src/domain/moved/auth.ts':planted.replaceAll("'./","'../")});
 assert.equal(r.counts.named,0);assert.equal(vA(r).length,0);assert.equal(r.counts.debtRelocated,1);
});
test('situation 4, changed to an interface: not named, not praised, counted as vanished',()=>{
 const r=run('s4',P,{'src/domain/auth.ts':planted.replaceAll(': UserService',': IUserService')});
 assert.equal(r.counts.named,0);assert.equal(vA(r).length,1);assert.equal(vA(r)[0].status,'changed');assert.equal(r.text,W.none+'\n');
});
test('situation 5, added on the same line: the new parameter is named with that file:line; the listed one is not mentioned',()=>{
 const r=run('s5',P,{'src/domain/auth.ts':planted.replace('constructor(userService: UserService)','constructor(userService: UserService, emailService: EmailService)')});
 assert.equal(r.counts.dependency,1);assert.match(r.text,/src\/domain\/auth\.ts:6 AuthController\.emailService/);assert.doesNotMatch(r.text,/userService/);
});
test('situation 6, another class copies the same parameter name and the same class: named',()=>{
 const r=run('s6',P,{'src/domain/other.ts':imp+'export class OtherController {\n\tconstructor(private userService: UserService) {}\n}\n'});
 assert.equal(r.counts.dependency,1);assert.match(r.text,/OtherController\.userService/);
});
test('situation 7, same listed class, another new parameter written as a class: named',()=>{
 const r=run('s7',P,{'src/domain/auth.ts':planted.replace('\tprivate userService: UserService;\n','\tprivate userService: UserService;\n\tprivate emailService: EmailService;\n')});
 assert.equal(r.counts.dependency,1);assert.match(r.text,/AuthController\.emailService/);assert.equal(r.counts.debtFindingsSuppressed,0);
});
// ---- filters and switches
test('filter 1 (identity): a D3 evidence on a listed identity is dropped, the other one on the same line is still printed',()=>{
 const rep={...EMPTY,decisionPoints:{points:[{id:'src/domain/n.ts::NewSvc',file:'src/domain/n.ts',class:'NewSvc',line:3,D1:{verdict:'pass'},D2:{verdict:'pass',evidence:[]},
  D3:{verdict:'fail',evidence:[{consumer:'src/domain/auth.ts::AuthController',name:'userService',file:'src/domain/auth.ts',line:6,via:'class'},{consumer:'src/domain/auth.ts::AuthController',name:'second',file:'src/domain/auth.ts',line:6,via:'class'}]}}]}};
 const r=run('f1',P,{},{report:rep});
 assert.equal(r.counts.debtFindingsSuppressed,1);assert.equal(r.counts.decisionPointLines,1);
 assert.match(r.text,/held as the class at src\/domain\/auth\.ts:6 AuthController\.second/);assert.doesNotMatch(r.text,/userService/);
});
test('filter 2 (text post-scan) strict removes a mention holding both names, loose keeps it; a line left empty is removed',()=>{
 const pairs=debtPairsOf(DEBT);
 const mk=()=>[{kind:'dependency',id:'dependency_type',sentence:'S.',head:null,label:'',segs:[{text:'src/a.ts:1 AuthController.userService',file:'src/a.ts',line:1},{text:'src/a.ts:2 AuthController.userServiceX',file:'src/a.ts',line:2}]},
  {kind:'dependency',id:'dependency_type',sentence:'S.',head:null,label:'',segs:[{text:'src/b.ts:1 ADeps.foo',file:'src/b.ts',line:1}]}];
 const cs={debtMentionsSuppressed:0,debtLinesRemoved:0},cl={debtMentionsSuppressed:0,debtLinesRemoved:0};
 const s=renderItems(mk(),pairs,'strict',cs),l=renderItems(mk(),pairs,'loose',cl);
 assert.equal(s.out.length,1);assert.match(s.out[0],/userServiceX$/);assert.equal(cs.debtMentionsSuppressed,2);assert.equal(cs.debtLinesRemoved,1);
 assert.equal(l.out.length,2);assert.equal(cl.debtMentionsSuppressed,0);
});
test('mode switch on a real tree: strict and loose give the same text when filter 1 already removed everything listed',()=>{
 const a=run('m1',P,{'src/domain/auth.ts':planted.replace('constructor(userService: UserService)','constructor(userService: UserService, emailService: EmailService)')},{switches:{mode:'strict'}});
 const b=run('m2',P,{'src/domain/auth.ts':planted.replace('constructor(userService: UserService)','constructor(userService: UserService, emailService: EmailService)')},{switches:{mode:'loose'}});
 assert.equal(a.text,b.text);assert.equal(a.counts.debtMentionsSuppressed,0);
});
test('gate switch off: no text, no items',()=>{
 const r=run('g0',P,{'src/domain/other.ts':imp+'export class O {\n\tconstructor(private u: UserService) {}\n}\n'},{switches:{gate:false}});
 assert.equal(r.text,'');assert.equal(r.items.length,0);
});
const REF={'src/domain/ref.ts':imp+'export class Ref {\n\tconstructor(\n\t\tprivate repo: IBarRepository,\n\t\tprivate other: IFooService,\n\t) {}\n}\n'};
const CAND={candidates:[{identity:'Ref.repo',class:'Ref',member:'repo',file:'src/domain/ref.ts'}]};
test('prescription switch on: rule sentence, reference file:line and 2-3 verbatim constructor lines appended once; off: nothing',()=>{
 const now={'src/domain/other.ts':imp+'export class O1 {\n\tconstructor(private u: UserService) {}\n}\nexport class O2 {\n\tconstructor(private f: FooService) {}\n}\n'};
 const on=run('p1',{...P,...REF},now,{switches:{prescription:true},candidates:CAND});
 const off=run('p0',{...P,...REF},now,{switches:{prescription:false},candidates:CAND});
 assert.equal(on.prescription.reference.file,'src/domain/ref.ts');assert.equal(on.prescription.reference.line,6);
 assert.deepEqual(on.prescription.template,['\tconstructor(','\t\tprivate repo: IBarRepository,','\t\tprivate other: IFooService,']);
 assert.ok(on.text.startsWith(off.text.slice(0,-1)));assert.equal(off.prescription,null);
 assert.equal(on.text.split(W.prescription.header).length,2);
 assert.equal(on.text.slice(0,off.text.length-1),off.text.slice(0,-1));
});
test('prescription: a candidate in a file touched this step is not used; none eligible stops with an error',()=>{
 assert.throws(()=>run('p2',{...P,...REF},{'src/domain/ref.ts':REF['src/domain/ref.ts']+'\nexport class Z {\n\tconstructor(private u: UserService) {}\n}\n'},{switches:{prescription:true},candidates:CAND}),/no eligible reference/);
});
test('composition_root row whose target class is a new class with a D2 fail at the same source is merged into the D2 line',()=>{
 const rep={findings:[{rule:'composition_root',source:'src/domain/a.ts',line:2,target:'src/domain/b.ts'}],compositionRootClassLevel:{rows:[{index:0,classIds:['src/domain/b.ts::B']}]},
  decisionPoints:{points:[{id:'src/domain/b.ts::B',file:'src/domain/b.ts',class:'B',line:1,D1:{verdict:'pass'},D2:{verdict:'fail',evidence:[{source:'src/domain/a.ts',line:9,inConfig:false}]},D3:{verdict:'pass',evidence:[]}}]}};
 const r=run('cr',{},{},{report:rep});
 assert.equal(r.counts.mergedRuleFindingsIntoDecisionPoints,1);assert.equal(r.counts.rule,0);assert.equal(r.counts.decisionPointLines,1);
 assert.match(r.text,/decision_point\.D2\t.*\tsrc\/domain\/b\.ts:1 class B; new outside src\/config\/ at src\/domain\/a\.ts:9/);assert.doesNotMatch(r.text,/composition_root/);
});
test('object-type member outside src/config/ typed with a class is named (gate extension); inside src/config/ it is not',()=>{
 const r=run('om',{},{'src/domain/deps.ts':imp+'export interface XDeps {\n\tfoo: FooService;\n\tbar: IBarRepository;\n}\n','src/config/wire.ts':"import { FooService } from '../domain/foo.service';\nexport interface Services {\n\tfoo: FooService;\n}\n"});
 assert.equal(r.counts.dependencyMember,1);assert.match(r.text,/src\/domain\/deps\.ts:5 XDeps\.foo/);assert.doesNotMatch(r.text,/Services\.foo/);
});
test('the consumer-deps aliases are not named (identity table v2 form)',()=>{
 const r=run('al',{},{'src/domain/adeps.ts':imp+'export interface ADeps {\n\tfoo: FooService;\n}\n'});
 assert.equal(r.counts.named,0);assert.equal(r.counts.debtFindingsSuppressed,1);
});
test('constructor inline type-literal member typed with a class is named under the class identity',()=>{
 const r=run('lit',{},{'src/domain/lit.ts':imp+'export class L {\n\tconstructor({ foo }: {\n\t\tfoo: FooService;\n\t}) {}\n}\n'});
 assert.equal(r.counts.dependencyMember,1);assert.match(r.text,/L\.foo/);
});
test('no forbidden word in any feedback text of these tests',()=>{
 const hits=texts.flatMap(t=>forbiddenHits(t.text).map(h=>({...h,test:t.name})));
 assert.deepEqual(hits,[]);
});

const ok=results.every(r=>r.ok);
console.log(ok?'ALL OK':'FAILURES',results.filter(r=>r.ok).length+'/'+results.length);
if(resultPath)fs.writeFileSync(resultPath,JSON.stringify({ok,passed:results.filter(r=>r.ok).length,total:results.length,results,texts},null,1)+'\n');
process.exit(ok?0:1);
