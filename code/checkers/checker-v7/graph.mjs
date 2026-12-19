// Shared loader: the rules page, the checker and the feedback all read the same graph.yaml.
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import {fileURLToPath} from 'node:url';
import {createRequire} from 'node:module';
export const depRoot=process.env.CHAIN7_DEPS_ROOT||'<EXPERIMENT_ROOT>/c1-preparation-2026-10-01/baseline/server';
export const depRequire=createRequire(path.join(depRoot,'package.json'));
export const graphPath=process.env.CHAIN7_GRAPH?path.resolve(process.env.CHAIN7_GRAPH):fileURLToPath(new URL('../graph-v7/graph.yaml',import.meta.url));
export const graphBytes=fs.readFileSync(graphPath);
export const graph=depRequire('js-yaml').load(graphBytes.toString());
export const graphSha256=crypto.createHash('sha256').update(graphBytes).digest('hex');
