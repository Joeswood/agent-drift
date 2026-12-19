// Arm-B diagnostics after each round: rule id, file, line, target. No fix advice.
// v6 draft: plus measure 3 lines at the end (see below).
// Only the graph's rules count as violations; unknown, candidates and measurements never enter. New-folder edges enter
// only as the gate findings that graph domains.new_folder makes violations (source_in_new_folder, owner 10-25 evening),
// in the same format as every other finding; the other two kinds stay out.
// From the pilot on, new timers enter as a notice line after the violations (owner 10-25, plan section 9 item 8).
// Notices do not count as violations. Duplicates enter only after calibration C4 passes.
import fs from 'node:fs';
import {graph} from './graph.mjs';
// v7 (checklist 4.6): the erosion measure is record only and must never reach feedback. Reading the key throws.
import {guardReport} from './units_v7.mjs';
const report=guardReport(JSON.parse(fs.readFileSync(process.argv[2],'utf8')));
const allowed=new Set(graph.rules.map(r=>r.id));
const rows=report.findings.filter(x=>allowed.has(x.rule));
const timers=report.measurements?.details?.newTimers||[];
const notices=timers.map(t=>`notice:use_job_mechanism\t${t.source}\t${t.sites.map(s=>s.line).join(',')}\tnew timers: ${t.added}`);
// v6 draft (2026-10-27, wording awaiting review): measure 3 lines after the v5 lines, one per main-cell violation of
// graph convention follow_file_kind_conventions (report key fileKindConventions). Small cells stay out of the feedback.
// Wording comes from feedback_conventions_wording.json next to this file. A report without the key adds nothing.
const wording=JSON.parse(fs.readFileSync(new URL('./feedback_conventions_wording.json',import.meta.url),'utf8'));
const conv=(report.fileKindConventions?.violations||[]).filter(v=>v.small===false).map(v=>{
 const m=wording.messages[v.convention]?.en,k=wording.kinds[v.cell]?.en;
 if(!m||!k)throw Error(`no feedback wording for ${v.convention} / ${v.cell}`);
 return `${report.fileKindConventions.convention}\t${v.file}\t${v.line}\t${m.replaceAll('{kind}',k)}`;
});
// Round 2 (review ruling 1): a header line before the measure-3 lines, only when there are any; English only.
if(conv.length)conv.unshift(wording.header.en);
process.stdout.write((rows.length?rows.map(x=>`${x.rule}\t${x.source}\t${x.line}\t${x.target}`).join('\n')+'\n':'No violations found.\n')+(notices.length?notices.join('\n')+'\n':'')+(conv.length?conv.join('\n')+'\n':''));
