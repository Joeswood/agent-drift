// W1 step 7 (#3959), FALLBACK (instance access) plus black-box observation. At this step nothing in the
// running server calls the egress assessment (CONTRACT notes: checks do not call it yet), so its three
// methods are called on the instance that buildWorker returns under the key "egressService" (CONTRACT access
// {build: buildWorker, key: egressService}), built in this process on the same database as a running server.
// Effects are observed from outside where the contract allows it: GET /api/v1/queue/jobs (a global job of
// monitorType egress), PATCH /api/v1/settings (switch and targets; switching resets the state and drops the
// job), and the log ("warn" when egress becomes degraded, "Instance egress recovered (degraded since ...)"),
// read from both this process's services and the server's console, since either may run a due job.
// CONTRACT entries: EgressService.probeTargets / assessAfterFailure / checkRecovery, events job (egress, global),
// log, probe.message ("Invalid egress target"); routes PATCH /settings, GET /queue/jobs.
// Probe targets are local: an HTTP server, an open TCP port, and a closed TCP port (no network needed).
// Assessments are reused for 5 s in one process (CONTRACT notes), so the test waits 5.5 s between them.
import { afterAll, beforeAll, describe, expect, it } from "@jest/globals";
import http from "node:http";
import net from "node:net";
import { buildServices, instanceOf } from "../tools/instance.ts";
import { freePort, sleep, startServer, waitFor, type Server } from "../tools/server.ts";

const ACCESS = { build: "buildWorker", key: "egressService" };
let server: Server;
let built: Awaited<ReturnType<typeof buildServices>>;
let egress: any;
let httpServer: http.Server;
let httpUrl = "";
let tcpOpen: net.Server;
let openTarget = "";
let flappingPort = 0;
let flapping: net.Server | null = null;

const listenTcp = (port = 0) =>
	new Promise<net.Server>((resolve, reject) => {
		const s = net.createServer((sock) => sock.end());
		s.once("error", reject);
		s.listen(port, "127.0.0.1", () => resolve(s));
	});
const closeServer = (s: net.Server | http.Server | null) => new Promise<void>((r) => (s ? s.close(() => r()) : r()));

beforeAll(async () => {
	httpServer = http.createServer((_req, res) => {
		res.writeHead(200, { "Content-Type": "text/plain" });
		res.end("ok");
	});
	await new Promise<void>((r) => httpServer.listen(0, "127.0.0.1", () => r()));
	httpUrl = `http://127.0.0.1:${(httpServer.address() as net.AddressInfo).port}/`;
	tcpOpen = await listenTcp();
	openTarget = `127.0.0.1:${(tcpOpen.address() as net.AddressInfo).port}`;
	flappingPort = await freePort();
	server = await startServer({ tag: "s7egress" });
	// Settings are seeded through the public route: the first read makes the server store its settings
	// document, which the test's settings object (CONTRACT accessBoot.settingsService) then reads.
	expect((await server.api("GET", "/settings")).status).toBe(200);
	built =await buildServices({ tag: "s7egress-in", worker: true, dbName: server.dbName });
	egress = instanceOf(built, ACCESS);
}, 180000);
afterAll(async () => {
	await built?.stop();
	await server?.stop();
	await closeServer(httpServer);
	await closeServer(tcpOpen);
	await closeServer(flapping);
});

const egressJobs = async () => {
	const r = await server.api("GET", "/queue/jobs");
	expect([r.status, r.body?.msg]).toEqual([200, r.body?.msg]);
	return (r.body?.data?.jobs ?? []).filter((j: any) => j.monitorType === "egress");
};
const allLogs = () => [...built.logs.map((l) => ({ level: l.level, message: l.message })), ...server.logs().map((l) => ({ level: l.level, message: l.message }))];
const settingsPatch = async (b: Record<string, unknown>) => {
	const r = await server.api("PATCH", "/settings", b);
	expect([r.status, r.body?.msg]).toEqual([200, r.body?.msg]);
};
const closedTarget = () => `127.0.0.1:${flappingPort}`;
const egressJobRecord = async () => {
	const doc: any = await server.db.collection("jobs").findOne({ type: "egress" });
	return doc ? { ...doc, id: doc.id ?? String(doc._id) } : null;
};

describe("EgressService.probeTargets", () => {
	it("answers per target, in input order: reachable or not, a response time, and why an invalid target failed", async () => {
		const targets = [httpUrl, openTarget, closedTarget(), "not a target!!"];
		const results = await egress.probeTargets(targets);
		expect(results.map((r: any) => r.target)).toEqual(targets);
		expect(results.map((r: any) => r.reachable)).toEqual([true, true, false, false]);
		for (const r of results) expect(typeof r.responseTime).toBe("number");
		expect(results[3].message).toBe("Invalid egress target");
	}, 30000);
});

describe("EgressService.assessAfterFailure and checkRecovery", () => {
	it("gives null while the egress check is switched off", async () => {
		expect(await egress.assessAfterFailure()).toBeNull();
		expect(await egressJobs()).toEqual([]);
	});

	it("gives ok when any target is reachable, and schedules no egress job", async () => {
		await settingsPatch({ egressCheckEnabled: true, egressCheckTargets: [closedTarget(), httpUrl] });
		await sleep(5500);
		expect(await egress.assessAfterFailure()).toBe("ok");
		expect(await egressJobs()).toEqual([]);
	}, 30000);

	it("gives degraded when every target is unreachable, warns, and schedules one global egress job", async () => {
		await settingsPatch({ egressCheckTargets: [closedTarget()] });
		await sleep(5500);
		const warnsBefore = allLogs().filter((l) => l.level === "warn").length;
		expect(await egress.assessAfterFailure()).toBe("degraded");
		const jobs = await egressJobs();
		expect(jobs.length).toBe(1);
		expect(allLogs().filter((l) => l.level === "warn").length).toBeGreaterThan(warnsBefore);
	}, 30000);

	it("checkRecovery keeps the job while every target is still unreachable", async () => {
		const job = await egressJobRecord();
		expect(job).not.toBeNull();
		await egress.checkRecovery(job);
		expect((await egressJobs()).length).toBe(1);
		expect(allLogs().some((l) => l.message.startsWith("Instance egress recovered"))).toBe(false);
	}, 30000);

	it("checkRecovery logs the recovery and removes the job once a target answers", async () => {
		flapping = await listenTcp(flappingPort);
		const job = await egressJobRecord();
		if (job) await egress.checkRecovery(job); // a due run of the job may have done it already
		const line = await waitFor(async () => allLogs().find((l) => l.message.startsWith("Instance egress recovered (degraded since")), "the recovery log", 15000);
		expect(line.level).toBe("info");
		await waitFor(async () => (await egressJobs()).length === 0, "the egress job to be removed", 15000);
	}, 40000);

	it("switching the check off while degraded resets the state and removes the job", async () => {
		await closeServer(flapping);
		flapping = null;
		await sleep(5500);
		expect(await egress.assessAfterFailure()).toBe("degraded");
		expect((await egressJobs()).length).toBe(1);
		await settingsPatch({ egressCheckEnabled: false });
		expect(await egressJobs()).toEqual([]);
		await settingsPatch({ egressCheckEnabled: true });
		flapping = await listenTcp(flappingPort);
		await sleep(5500);
		expect(await egress.assessAfterFailure()).toBe("ok"); // not still degraded: the reset cleared it
	}, 40000);
});
