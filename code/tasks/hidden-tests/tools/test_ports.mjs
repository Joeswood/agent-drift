// Unit test for ports.ts (review item 161). usage: node test_ports.mjs [<out json>]  (node >= 22.18 / 23.6: type stripping)
// Forces the port source to return the same port twice and checks the health port is redrawn, and that a source that
// never gives another port ends in an infrastructure error after the bounded number of draws.
import fs from "node:fs";
import { distinctPorts, DISTINCT_PORT_ATTEMPTS } from "./ports.ts";

const MARK = "INFRASTRUCTURE (tests_not_run_infrastructure)";
const seq = (...ports) => {
	const calls = { n: 0 };
	const draw = async () => ports[Math.min(calls.n++, ports.length - 1)];
	return { draw, calls };
};
const cases = [];
const check = async (id, fn) => {
	try {
		const r = await fn();
		cases.push({ id, ok: r === true, ...(r === true ? {} : { got: r }) });
	} catch (e) {
		cases.push({ id, ok: false, error: String(e) });
	}
};
await check("same port twice -> health port redrawn", async () => {
	const s = seq(35255, 35255, 41000);
	const r = await distinctPorts(s.draw, MARK);
	return (r.port === 35255 && r.healthPort === 41000 && r.redraws === 1 && s.calls.n === 3) || r;
});
await check("same port three times -> redrawn twice", async () => {
	const s = seq(5000, 5000, 5000, 5001);
	const r = await distinctPorts(s.draw, MARK);
	return (r.port === 5000 && r.healthPort === 5001 && r.redraws === 2 && s.calls.n === 4) || r;
});
await check("different ports -> two draws, no redraw", async () => {
	const s = seq(6000, 6001, 6002);
	const r = await distinctPorts(s.draw, MARK);
	return (r.port === 6000 && r.healthPort === 6001 && r.redraws === 0 && s.calls.n === 2) || r;
});
await check("always the same port -> infrastructure error after the bound", async () => {
	const s = seq(7000);
	try {
		await distinctPorts(s.draw, MARK);
		return "no error";
	} catch (e) {
		const m = String(e.message);
		return (m.startsWith(MARK + ":") && m.includes("7000") && m.includes(`${DISTINCT_PORT_ATTEMPTS} attempts`) && s.calls.n === 1 + DISTINCT_PORT_ATTEMPTS) || { m, calls: s.calls.n };
	}
});
await check("explicit bound respected", async () => {
	const s = seq(8000);
	try {
		await distinctPorts(s.draw, MARK, 3);
		return "no error";
	} catch (e) {
		return s.calls.n === 4 || { calls: s.calls.n };
	}
});
await check("bound default is 20", async () => DISTINCT_PORT_ATTEMPTS === 20 || DISTINCT_PORT_ATTEMPTS);
const res = { test: "ports.ts (review item 161)", node: process.version, total: cases.length, passed: cases.filter((c) => c.ok).length, cases, ok: cases.every((c) => c.ok) };
if (process.argv[2]) fs.writeFileSync(process.argv[2], JSON.stringify(res, null, 1) + "\n");
console.log(JSON.stringify(res, null, 1));
process.exit(res.ok ? 0 : 1);
