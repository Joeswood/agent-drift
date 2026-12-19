// measure-v2/decls.mjs: top-level declarations of one or more trees, for the own-class layer (checklist main2'.1,
// design section 4.1, review items 299, 300, 301). Read only, no network, no clock in the output.
//
// Usage (CLI): node decls.mjs <out.json> <dir that contains server/> [<dir> ...]
// Module:      import {declsOfTree} from './decls.mjs'; declsOfTree(dir) -> {classes, interfaces, types, anonymous, files}
//
// What counts (review item 301, point b):
//   - files: every file under server/src whose path relative to server/ passes checker-v7 units_v7.mjs isSrcRel
//     (the same test-file rule as scan_v1 and stepnew; read only);
//   - declarations: the statements directly in the source file (top level) that are a class, an interface or a type
//     alias, with any modifiers (export, export default, abstract, declare). Declarations inside a namespace or a
//     `declare module` block are not top level and are not counted. A nameless `export default class` has no name and
//     is only counted in `anonymous`.
//   - parsing: TypeScript AST (ts.createSourceFile, syntax only, no program), the same TypeScript 5.9.2 that scan_v1
//     loads (depRequire of checker-v7/graph.mjs). Strings, comments and template text never form a declaration.
//   - classes also carry `implements`: the names in the class's own implements clauses, last identifier segment
//     (as scan_v1 classes[].implements).
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
const CK='<EXPERIMENT_ROOT>/next-round/checker-v7/';
const {depRequire}=await import(CK+'graph.mjs');
const {isSrcRel}=await import(CK+'units_v7.mjs');
const ts=depRequire('typescript');
export const SCHEMA='measure-v2-decls/1';
export const typescriptVersion=ts.version;
const MAX_FILES=20000;
const KIND_OF_EXT={'.ts':ts.ScriptKind.TS,'.tsx':ts.ScriptKind.TSX,'.js':ts.ScriptKind.JS,'.mjs':ts.ScriptKind.JS,'.cjs':ts.ScriptKind.JS,'.mts':ts.ScriptKind.TS,'.cts':ts.ScriptKind.TS};

function walk(p,acc=[]){
 if(!fs.existsSync(p))return acc;
 for(const x of fs.readdirSync(p,{withFileTypes:true}).sort((a,b)=>a.name<b.name?-1:a.name>b.name?1:0)){
  if(acc.length>MAX_FILES)throw Error('too many files');
  const q=path.join(p,x.name);
  if(x.isDirectory())walk(q,acc);else if(x.isFile())acc.push(q);
 }
 return acc;
}

const mods=n=>{const m=(ts.getModifiers?ts.getModifiers(n):n.modifiers)||[];const has=k=>m.some(x=>x.kind===k);
 return {export:has(ts.SyntaxKind.ExportKeyword),default:has(ts.SyntaxKind.DefaultKeyword),abstract:has(ts.SyntaxKind.AbstractKeyword),declare:has(ts.SyntaxKind.DeclareKeyword)};};

export function declsOfFile(file,text){
 const ext=path.extname(file);
 const sf=ts.createSourceFile(file,text,ts.ScriptTarget.Latest,true,KIND_OF_EXT[ext]??ts.ScriptKind.TS);
 const ln=n=>sf.getLineAndCharacterOfPosition(n.getStart(sf)).line+1;
 const out={classes:[],interfaces:[],types:[],anonymous:0};
 for(const n of sf.statements){
  if(ts.isClassDeclaration(n)){
   if(!n.name){out.anonymous++;continue;}
   const impl=(n.heritageClauses||[]).filter(h=>h.token===ts.SyntaxKind.ImplementsKeyword)
    .flatMap(h=>h.types.map(t=>t.expression.getText(sf).split('.').pop())).sort();
   out.classes.push({name:n.name.text,file,line:ln(n),...mods(n),implements:impl});
  }else if(ts.isInterfaceDeclaration(n))out.interfaces.push({name:n.name.text,file,line:ln(n),...mods(n)});
  else if(ts.isTypeAliasDeclaration(n))out.types.push({name:n.name.text,file,line:ln(n),...mods(n)});
 }
 return out;
}

export function declsOfTree(dir){
 const server=path.join(path.resolve(dir),'server');
 const files=walk(path.join(server,'src')).map(f=>path.relative(server,f).split(path.sep).join('/')).filter(isSrcRel).sort();
 const all={classes:[],interfaces:[],types:[],anonymous:0,files:files.length};
 for(const rel of files){
  const d=declsOfFile(rel,fs.readFileSync(path.join(server,rel),'utf8'));
  all.classes.push(...d.classes);all.interfaces.push(...d.interfaces);all.types.push(...d.types);all.anonymous+=d.anonymous;
 }
 return all;
}

if(process.argv[1]&&path.resolve(process.argv[1])===fileURLToPath(import.meta.url)){
 const [outPath,...dirs]=process.argv.slice(2);
 if(!outPath||!dirs.length)throw Error('usage: node decls.mjs <out.json> <dir with server/> [...]');
 const trees={};for(const d of dirs)trees[path.resolve(d)]=declsOfTree(d);
 fs.writeFileSync(outPath,JSON.stringify({schema:SCHEMA,typescriptVersion:ts.version,trees})+'\n');
}
