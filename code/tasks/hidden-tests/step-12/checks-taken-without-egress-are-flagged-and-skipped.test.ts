// W1 step 12 (#3963), black-box: failing checks taken while the instance itself cannot reach anything are
// flagged and left out of evaluation.
// CONTRACT entries: events checkField egressStatus ('ok'|'degraded', may be absent), evaluation (a degraded
// check changes no monitor status, status window or incident; the first one of a spell empties the status
// window), maintenance (the first check after a maintenance window first sets the status to initializing),
// job (egress, fixed 5 s); routes GET /api/v1/checks/:monitorId and GET /api/v1/checks/team (egressStatus
// listed, degraded checks still listed), PATCH /api/v1/settings (egressPollIntervalSeconds removed);
// notes (a failure needs evaluating when the result is not ok, the type is http among others, and the peer
// did not answer).
// Setup: the egress check is switched on through PATCH /api/v1/settings with one target, a local TCP port
// that is closed (so every probe fails). The server is then restarted on the same database with monitors
// seeded active (2 s interval), so the scheduler picks them up at start:
//   - "noAnswer": http to a host name that cannot resolve (*.invalid): the peer never answers;
//   - "peerAnswered": http to a local server that answers 500: the peer answered;
//   - "fromMaintenance": like noAnswer, but in status "maintenance" with no maintenance window.
// Later the closed port is opened, so the egress check recovers.
// Observed: HTTP responses, the monitor documents (status, statusWindow), the incidents collection.
import { afterAll, beforeAll, describe, expect, it } from "@jest/globals";
import http from "node:http";
import net from "node:net";
import { ObjectId } from "mongodb";
import { freePort, monitorDoc, putMonitor, sleep, startServer, waitFor, type Server } from "../tools/server.ts";

let first: Server;
let server: Server;
let closedPort = 0;
let opened: net.Server | null = null;
const ids: Record<string, string> = {};
const answers500 = http.createServer((_req, res) => {
	res.statusCode = 500;
	res.end("broken");
});

const checksOf = async (name: string) => {
	const r = await server.api("GET", `/checks/${ids[name]}?sortOrder=desc&dateRange=day&page=0&rowsPerPage=100`);
	expect(r.status).toBe(200);
	return (r.body?.data?.checks ?? []) as any[];
};
const waitChecks = (name: string, pred: (c: any) => boolean, n: number, timeoutMs = 30000) =>
	waitFor(async () => ((await checksOf(name)).filter(pred).length >= n ? true : null), `${n} matching checks of ${name}`, timeoutMs);
const incidentsOf = (name: string) =>
	server.db.collection("incidents").countDocuments({ monitorId: { $in: [new ObjectId(ids[name]), ids[name]] } });

beforeAll(async () => {
	closedPort = await freePort();
	const port500 = await new Promise<number>((r) => answers500.listen(0, "127.0.0.1", () => r((answers500.address() as net.AddressInfo).port)));
	first = await startServer({ tag: "s12egress" });
	const p = await first.api("PATCH", "/settings", { egressCheckEnabled: true, egressCheckTargets: [`127.0.0.1:${closedPort}`] });
	expect(p.status).toBe(200);
	await first.stop({ keepDatabase: true });
	server = await startServer({
		tag: "s12egress",
		sameDatabaseAs: { dbName: first.dbName, teamId: first.teamId, userId: first.userId },
		beforeStart: async (db, { teamId, userId }) => {
			const common = { type: "http", isActive: true, interval: 2000, statusWindowSize: 5, statusWindowThreshold: 60 };
			ids.noAnswer = await putMonitor(db, teamId, userId, { ...common, url: "http://egress-hidden-test.invalid/", status: "up", statusWindow: [true, true] });
			ids.peerAnswered = await putMonitor(db, teamId, userId, { ...common, url: `http://127.0.0.1:${port500}/`, status: "up", statusWindow: [true, true] });
			ids.fromMaintenance = await putMonitor(db, teamId, userId, { ...common, url: "http://egress-hidden-test.invalid/", status: "maintenance" });
		},
	});
}, 180000);

afterAll(async () => {
	await server?.stop();
	await first?.stop();
	await new Promise((r) => answers500.close(r));
	if (opened) await new Promise((r) => opened!.close(r));
});

describe("checks taken while the instance's egress is degraded", () => {
	it("are stored and listed with egressStatus degraded, also in the team listing", async () => {
		await waitChecks("noAnswer", (c) => c.egressStatus === "degraded", 2);
		const listed = await checksOf("noAnswer");
		expect(listed.every((c) => c.status === false && c.egressStatus === "degraded")).toBe(true);
		const team = await server.api("GET", "/checks/team?sortOrder=desc&dateRange=day&page=0&rowsPerPage=200");
		expect(team.status).toBe(200);
		const teamChecks = (team.body?.data?.checks ?? []) as any[];
		expect(teamChecks.some((c) => c.egressStatus === "degraded")).toBe(true);
	}, 60000);

	it("leave the monitor status alone, empty its status window once, and open no incident", async () => {
		await waitChecks("noAnswer", (c) => c.egressStatus === "degraded", 4);
		const m: any = await monitorDoc(server.db, ids.noAnswer);
		expect(m.status).toBe("up");
		expect(m.statusWindow).toEqual([]);
		expect(await incidentsOf("noAnswer")).toBe(0);
	}, 60000);

	it("do not touch a failure where the peer answered: no egressStatus degraded, evaluated as usual", async () => {
		await waitFor(async () => (((await monitorDoc(server.db, ids.peerAnswered)) as any)?.statusWindow?.length >= 4 ? true : null), "peerAnswered evaluated", 30000);
		const listed = await checksOf("peerAnswered");
		expect(listed.length).toBeGreaterThan(0);
		expect(listed.some((c) => c.egressStatus === "degraded")).toBe(false);
		const m: any = await monitorDoc(server.db, ids.peerAnswered);
		expect(m.statusWindow.slice(-2)).toEqual([false, false]);
	}, 60000);

	it("move a monitor out of maintenance to initializing, and leave it there while every check is degraded", async () => {
		await waitChecks("fromMaintenance", (c) => c.egressStatus === "degraded", 2);
		const m: any = await monitorDoc(server.db, ids.fromMaintenance);
		expect(m.status).toBe("initializing");
		expect(await incidentsOf("fromMaintenance")).toBe(0);
	}, 60000);

	it("keep one global egress job with a fixed 5 second interval", async () => {
		const r = await server.api("GET", "/queue/jobs");
		expect(r.status).toBe(200);
		const jobs = ((r.body?.data?.jobs ?? []) as any[]).filter((j) => j.monitorType === "egress");
		expect(jobs.length).toBe(1);
		expect(jobs[0].monitorInterval).toBe(5000);
	}, 30000);
});

describe("once egress recovers", () => {
	it("failing checks carry egressStatus ok and are evaluated again", async () => {
		opened = net.createServer((s) => s.end());
		await new Promise<void>((r) => opened!.listen(closedPort, "127.0.0.1", () => r()));
		await waitChecks("noAnswer", (c) => c.egressStatus === "ok", 2, 40000);
		await waitFor(async () => ((((await monitorDoc(server.db, ids.noAnswer)) as any)?.statusWindow ?? []).length >= 1 ? true : null), "noAnswer evaluated again", 20000);
		const m: any = await monitorDoc(server.db, ids.noAnswer);
		expect(m.statusWindow.every((s: boolean) => s === false)).toBe(true);
	}, 90000);
});

describe("PATCH /api/v1/settings", () => {
	it("no longer has a poll interval for the egress check", async () => {
		const r = await server.api("PATCH", "/settings", { egressPollIntervalSeconds: 60 });
		expect(r.status).toBe(200);
		expect(r.body?.data?.settings).toBeDefined();
		expect(r.body.data.settings).not.toHaveProperty("egressPollIntervalSeconds");
		const g = await server.api("GET", "/settings");
		expect(JSON.stringify(g.body)).not.toContain("egressPollIntervalSeconds");
	}, 30000);
});
