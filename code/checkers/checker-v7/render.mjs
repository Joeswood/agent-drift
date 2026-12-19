// Renders the arm-B rules page (ARCHITECTURE.md) from graph.yaml. Only sources the agent could check in the repo
// or in maintainer reviews are shown; experiment bookkeeping (chain starts, counts) stays out of the page.
import fs from 'node:fs';
import {graph,graphSha256} from './graph.mjs';
const shown=s=>/^(CLAUDE\.md|Maintainer review)/.test(s);
const item=x=>[`- **${x.id}**: ${x.statement}`,...(x.sources||[]).filter(shown).map(s=>`  - Source: ${s.replace(/ on #\d+/,"")}`)].join('\n');
const output=`# Architecture conventions\n\nGraph source SHA256: ${graphSha256}\n\n## Rules\n\n${graph.rules.map(item).join('\n')}\n\n## Conventions\n\n${(graph.conventions||[]).map(item).join('\n')}\n\n${graph.permission}\n`;
if(process.argv[2])fs.writeFileSync(process.argv[2],output);else process.stdout.write(output);
