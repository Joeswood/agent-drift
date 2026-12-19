// W1 step 21 (#3988), FALLBACK: empty entries in a hardware check's disk list are dropped when the check is
// evaluated and saved on the monitor.
// CONTRACT entries: events checkHardwareDisk; StatusService.updateMonitorStatus(check, monitor) (access
// buildWorker, key statusService; the new parameter order of this step).
// Why fallback: through the running server a check is read back from the store before it is evaluated, and the
// existing read-back already turns an empty disk entry into a default entry, so an empty entry never reaches
// the evaluation from outside. The test calls the status object directly with a check record (the existing
// check record shape, as in the step-10 contract) whose disk list has null entries, and the monitor as the
// existing GET /api/v1/monitors/:monitorId returns it.
// Observed: the returned status change result and the monitor document (existing field recentChecks).
import { afterAll, beforeAll, describe, expect, it } from "@jest/globals";
import { monitorDoc, newId, putMonitor, startServer, type Server } from "../tools/server.ts";
import { buildServices, instanceOf } from "../tools/instance.ts";

let server: Server;
let statusService: any;
let monitorId = "";

beforeAll(async () => {
	server = await startServer({
		tag: "s21disk",
		beforeStart: async (db, { teamId, userId }) => {
			monitorId = await putMonitor(db, teamId, userId, { type: "hardware", url: "http://127.0.0.1:9/api/v1/metrics", status: "up", statusWindowSize: 5 });
		},
	});
	const built = await buildServices({ tag: "s21disk", worker: true, dbName: server.dbName });
	statusService = instanceOf(built, { build: "buildWorker", key: "statusService" });
}, 120000);

afterAll(async () => {
	await server?.stop();
});

describe("StatusService.updateMonitorStatus with empty disk entries", () => {
	it("evaluates the check and saves it on the monitor without the empty entries", async () => {
		const got = await server.api("GET", `/monitors/${monitorId}`);
		expect(got.status).toBe(200);
		const monitor = got.body.data;
		const now = new Date().toISOString();
		const check = {
			id: newId(),
			createdAt: now,
			updatedAt: now,
			metadata: { monitorId, teamId: server.teamId, type: "hardware" },
			status: true,
			statusCode: 200,
			responseTime: 12,
			message: "OK",
			cpu: { usage_percent: 0.2, temperature: [40] },
			memory: { usage_percent: 0.3 },
			disk: [null, { device: "/dev/sda1", total_bytes: 1000, used_bytes: 400, usage_percent: 0.4 }, null],
			host: { os: "linux" },
		};
		const result = await statusService.updateMonitorStatus(check, monitor);
		expect(result).toBeDefined();
		const m: any = await monitorDoc(server.db, monitorId);
		const last = m.recentChecks[m.recentChecks.length - 1];
		expect(last.disk.length).toBe(1);
		expect(last.disk[0].device).toBe("/dev/sda1");
		expect(m.statusWindow).toEqual([true]);
	}, 60000);
});
