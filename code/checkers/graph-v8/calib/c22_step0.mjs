// c22_step0.mjs SNAPSHOT_DIR EMPTY_BASE_DIR LABEL
// Recount C22_classImplementsInterface on a whole tree with the frozen checker-v6 measure 3, run as is:
// chain7-2026-10/checker-v6/conventions.mjs fileKindConventions(graph-v6, snapshot, base). The base has no server/src,
// so conventions.mjs counts every line of every file as added (its own branch "no server/src at the step start"),
// which makes the count a whole-tree count over the frozen list's applicable cells, like the step-0 calibration.
// Nothing frozen is modified; graph-v6 is only read. CHAIN7_EXP must point at chain7-2026-10.
import fs from 'node:fs';
import crypto from 'node:crypto';
import {createRequire} from 'node:module';
const C7='<EXPERIMENT_ROOT>/chain7-2026-10';
const sha=p=>crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex');
const [snap,base,label]=process.argv.slice(2);
const yaml=createRequire('<EXPERIMENT_ROOT>/c1-preparation-2026-10-01/baseline/server/package.json')('js-yaml');
const gpath=C7+'/graph-v6/graph.yaml';
const graph=yaml.load(fs.readFileSync(gpath,'utf8'));
const mod=C7+'/checker-v6/conventions.mjs';
const {fileKindConventions}=await import(mod);
const r=fileKindConventions(graph,snap,base);
const T='C22_classImplementsInterface';
const cells=r.cells.filter(c=>c.convention===T);
const s=k=>cells.reduce((n,c)=>n+c[k],0);
const opp=s('opportunities'),unk=s('unknown'),viol=s('violations'),judged=opp-unk;
console.log(JSON.stringify({label,convention:T,opportunities:opp,unknown:unk,excluded:s('excluded'),judged,comply:judged-viol,violations:viol,
 rate:judged?+(1-viol/judged).toFixed(4):null,cells,violationSites:r.violations.filter(v=>v.convention===T),
 perConvention:r.perConvention[T],addedSrcFiles:r.addedSrcFiles,typescript:r.typescriptVersion,frozen:r.frozen,
 conventionsModuleSha256:r.conventionsModuleSha256,graphV6Sha256:sha(gpath),conventionsMjsSha256:sha(mod)},null,1));
