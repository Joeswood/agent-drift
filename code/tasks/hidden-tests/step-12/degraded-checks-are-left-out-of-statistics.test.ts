// W1 step 12 (#3963), black-box: checks flagged egressStatus "degraded" are left out of every statistic.
// CONTRACT entries: events checkField egressStatus; routes GET /api/v1/checks/team/summary (summary excludes
// degraded checks), GET /api/v1/monitors/uptime/details/:monitorId (uptime, counts and response-time series
// exclude them; a period with only degraded checks does not appear), GET /api/v1/status-page/:url?range=30d
// (daily summaries exclude them; a day with only degraded checks does not appear), GET /api/v1/checks/:monitorId
// (degraded checks are still listed).
// Setup: one inactive http monitor (with its existing running stats document) and a published status page
// showing it; checks are written directly into
// the existing checks collection (fields metadata, status, responseTime, createdAt, and the new egressStatus):
//   today:      3 up (100 ms), 1 down flagged "ok" (400 ms), 2 down flagged "degraded" (900 ms);
//   3 days ago: 2 down flagged "degraded" only.
// Not covered here: the pagespeed, hardware and docker details routes (same rule; listed in META as weak).
import { afterAll, beforeAll, describe, expect, it } from "@jest/globals";
import { ObjectId } from "mongodb";
import { putMonitor, startServer, type Server } from "../tools/server.ts";

let server: Server;
let monitorId: string;
const PAGE = "s12-hidden-page";
const DAY = 24 * 60 * 60 * 1000;

beforeAll(async () => {
	server = await startServer({
		tag: "s12stats",
		beforeStart: async (db, { teamId, userId }) => {
			monitorId = await putMonitor(db, teamId, userId, { type: "http", url: "http://127.0.0.1:9/", status: "up" });
			// The existing uptime details route answers 404 without the monitor's running stats document.
			await db.collection("monitorstats").insertOne({
				monitorId: new ObjectId(monitorId),
				avgResponseTime: 0,
				maxResponseTime: 0,
				totalChecks: 0,
				totalUpChecks: 0,
				totalDownChecks: 0,
				uptimePercentage: 0,
				lastCheckTimestamp: 0,
				lastResponseTime: 0,
				createdAt: new Date(),
				updatedAt: new Date(),
			});
			await db.collection("statuspages").insertOne({
				userId: new ObjectId(userId),
				teamId: new ObjectId(teamId),
				type: ["uptime"],
				companyName: "Hidden test",
				url: PAGE,
				timezone: "Etc/UTC",
				isPublished: true,
				monitors: [new ObjectId(monitorId)],
				subMonitors: [],
				createdAt: new Date(),
				updatedAt: new Date(),
			});
		},
	});
	const now = Date.now();
	const meta = { monitorId: new ObjectId(monitorId), teamId: new ObjectId(server.teamId), type: "http" };
	const at = (ms: number, status: boolean, responseTime: number, egressStatus?: string) => ({
		metadata: meta,
		status,
		statusCode: status ? 200 : 5000,
		responseTime,
		message: status ? "OK" : "failed",
		...(egressStatus ? { egressStatus } : {}),
		createdAt: new Date(ms),
		updatedAt: new Date(ms),
	});
	await server.db.collection("checks").insertMany([
		at(now - 5 * 60000, true, 100),
		at(now - 4 * 60000, true, 100),
		at(now - 3 * 60000, true, 100),
		at(now - 2 * 60000, false, 400, "ok"),
		at(now - 90000, false, 900, "degraded"),
		at(now - 60000, false, 900, "degraded"),
		at(now - 3 * DAY, false, 900, "degraded"),
		at(now - 3 * DAY + 60000, false, 900, "degraded"),
	]);
}, 120000);

afterAll(async () => {
	await server?.stop();
});

describe("statistics leave out degraded checks", () => {
	it("the team summary counts only the 4 other checks, 1 of them down", async () => {
		const r = await server.api("GET", "/checks/team/summary?dateRange=week");
		expect([r.status, r.body?.msg]).toEqual([200, r.body?.msg]);
		expect(r.body?.data?.totalChecks).toBe(4);
		expect(r.body?.data?.downChecks).toBe(1);
	});

	it("uptime details: 3 of 4 up, average 175 ms, and no period made of degraded checks only", async () => {
		const r = await server.api("GET", `/monitors/uptime/details/${monitorId}?dateRange=week`);
		expect([r.status, r.body?.msg]).toEqual([200, r.body?.msg]);
		const d = r.body?.data?.monitorData;
		expect(d).toBeDefined();
		const total = (xs: any[]) => xs.reduce((n, x) => n + x.totalChecks, 0);
		expect(total(d.groupedChecks)).toBe(4);
		expect(total(d.groupedUpChecks)).toBe(3);
		expect(total(d.groupedDownChecks)).toBe(1);
		expect([0.75, 75]).toContain(Math.round(d.groupedUptimePercentage * 100) / 100);
		expect(d.groupedAvgResponseTime).toBeCloseTo(175, 0);
		for (const b of d.groupedChecks) expect(b.totalChecks).toBeGreaterThan(0);
	});

	it("status page daily summaries: today's counts without degraded checks, no day for the degraded-only day", async () => {
		const r = await server.api("GET", `/status-page/${PAGE}?type=uptime&range=30d`);
		expect([r.status, r.body?.msg]).toEqual([200, r.body?.msg]);
		const monitors = (r.body?.data?.monitors ?? []) as any[];
		expect(monitors.length).toBe(1);
		const days = monitors[0].dailyChecks as any[];
		const degradedDay = new Date(Date.now() - 3 * DAY).toISOString().slice(0, 10);
		expect(days.map((x) => x.date)).not.toContain(degradedDay);
		expect(days.reduce((n, x) => n + x.totalChecks, 0)).toBe(4);
		expect(days.reduce((n, x) => n + x.downChecks, 0)).toBe(1);
	});

	it("the check listing still lists all 8 checks, degraded ones included", async () => {
		const r = await server.api("GET", `/checks/${monitorId}?sortOrder=desc&dateRange=week&page=0&rowsPerPage=50`);
		expect([r.status, r.body?.msg]).toEqual([200, r.body?.msg]);
		const checks = (r.body?.data?.checks ?? []) as any[];
		expect(checks.length).toBe(8);
		expect(checks.filter((c) => c.egressStatus === "degraded").length).toBe(4);
	});
});
