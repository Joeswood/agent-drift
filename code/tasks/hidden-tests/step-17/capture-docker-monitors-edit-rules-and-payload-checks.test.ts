// W1 step 17 (#3981), black-box: Capture-backed Docker monitors, rules that use the stored monitor, and
// stricter reading of the Capture payload.
// CONTRACT entries: POST /api/v1/monitors (Capture address: dockerLogsEnabled false in the response),
// PATCH /api/v1/monitors/:monitorId (with type docker the secret is judged together with the stored data;
// 422 "Capture API secret is required" when the address becomes or stays Capture and no secret is left;
// dockerLogsEnabled false when it becomes or stays Capture; secret "" when it becomes a non-Capture address),
// events check.result (only running Capture containers with stats carry cpuPct, memoryUsedBytes,
// memoryLimitBytes, memoryPct; errors that are not null / absent / an array of items whose metric is an
// array are an invalid payload, code 5000, and nothing throws).
// MonitorService (access buildApi) is reached through the routes; no instance is needed.
// Observed: HTTP responses and stored checks. A local fake Capture agent answers each monitor on its own path.
import { afterAll, beforeAll, describe, expect, it } from "@jest/globals";
import http from "node:http";
import net from "node:net";
import { firstCheck, markDockerUrlsUpgraded, putMonitor, startServer, type Server } from "../tools/server.ts";

const STATS = { cpu_percent: 10, memory_usage: 100, memory_limit: 400, memory_percent: 25 };
const container = (id: string, status: string, running: boolean, stats: unknown) => ({
	container_id: `${id}0123456789abcdef`,
	container_name: id,
	status,
	health: null,
	running,
	base_image: "busybox:1",
	stats,
});
const bodies: Record<string, unknown> = {
	stats: { data: [container("up", "running", true, STATS), container("down", "exited", false, STATS), container("nostats", "running", true, null)], errors: null },
	errorsString: { data: [], errors: "collector failed" },
	metricString: { data: [], errors: [{ metric: "docker.client", err: "x" }] },
};
const agent = http.createServer((req, res) => {
	const name = new URL(req.url ?? "/", "http://x").pathname.split("/")[1];
	res.writeHead(200, { "Content-Type": "application/json" });
	res.end(JSON.stringify(bodies[name] ?? { data: [], errors: null }));
});
let port = 0;
const url = (name: string) => `http://127.0.0.1:${port}/${name}/metrics/docker`;
const ids: Record<string, string> = {};
let server: Server;
let n = 0;
const create = async (extra: Record<string, unknown>) => {
	const r = await server.api("POST", "/monitors", { name: `s17 ${++n}`, type: "docker", isActive: false, interval: 3600000, ...extra });
	expect(r.status).toBe(200);
	return { id: String(r.body.data.id ?? r.body.data._id), data: r.body.data };
};
const patch = (id: string, body: Record<string, unknown>) => server.api("PATCH", `/monitors/${id}`, { type: "docker", ...body });

beforeAll(async () => {
	port = await new Promise<number>((r) => agent.listen(0, "127.0.0.1", () => r((agent.address() as net.AddressInfo).port)));
	server = await startServer({
		tag: "s17capture",
		beforeStart: async (db, { teamId, userId }) => {
			await markDockerUrlsUpgraded(db);
			for (const name of Object.keys(bodies)) {
				ids[name] = await putMonitor(db, teamId, userId, { type: "docker", url: url(name), secret: "abc", isActive: true, interval: 2000 });
			}
		},
	});
}, 120000);

afterAll(async () => {
	await server?.stop();
	await new Promise((r) => agent.close(r));
});

describe("Capture payload", () => {
	it("gives cpu and memory figures only to running containers that have stats", async () => {
		const c: any = await firstCheck(server.db, ids.stats, 30000);
		expect(c.status).toBe(true);
		const containers = c.containers as any[];
		expect(containers.length).toBe(3);
		const withStats = containers.filter((x) => ["cpuPct", "memoryUsedBytes", "memoryLimitBytes", "memoryPct"].some((k) => x[k] !== undefined && x[k] !== null));
		expect(withStats.length).toBe(1);
		for (const k of ["cpuPct", "memoryUsedBytes", "memoryLimitBytes", "memoryPct"]) expect(typeof withStats[0][k]).toBe("number");
	}, 60000);

	it("treats errors that are not a list of items with a metric list as an invalid payload (code 5000)", async () => {
		for (const name of ["errorsString", "metricString"]) {
			const c: any = await firstCheck(server.db, ids[name], 30000);
			expect([c.status, c.statusCode, c.message]).toEqual([false, 5000, "Capture returned an invalid Docker metrics payload"]);
		}
	}, 60000);
});

describe("creating and editing Capture-backed Docker monitors", () => {
	it("creates one with container logs requested, but stores and returns them switched off", async () => {
		const { id, data } = await create({ url: url("c1"), secret: "abc", dockerLogsEnabled: true });
		expect(data.dockerLogsEnabled).toBe(false);
		const g = await server.api("GET", `/monitors/${id}`);
		expect(g.body?.data?.dockerLogsEnabled).toBe(false);
	});

	it("still rejects a new one without a secret", async () => {
		const r = await server.api("POST", "/monitors", { name: `s17 ${++n}`, type: "docker", isActive: false, interval: 3600000, url: url("c2") });
		expect(r.status >= 200 && r.status < 300).toBe(false);
		expect(JSON.stringify(r.body?.msg ?? r.body)).toContain("Capture API secret is required");
	});

	it("keeps the stored secret when an edit leaves it out, and switches logs off", async () => {
		const { id } = await create({ url: url("c3"), secret: "abc" });
		const r = await patch(id, { url: url("c3b"), dockerLogsEnabled: true });
		expect(r.status).toBe(200);
		expect(r.body?.data?.dockerLogsEnabled).toBe(false);
	});

	it("refuses with 422 to turn a socket monitor into a Capture one without a secret", async () => {
		const { id } = await create({ url: "unix:///var/run/docker.sock" });
		const r = await patch(id, { url: url("c4") });
		expect(r.status).toBe(422);
		expect(r.body?.msg).toBe("Capture API secret is required");
		const ok = await patch(id, { url: url("c4"), secret: "abc" });
		expect(ok.status).toBe(200);
	});

	it("rejects an edit that keeps the Capture address but blanks the secret", async () => {
		const { id } = await create({ url: url("c5"), secret: "abc" });
		const r = await patch(id, { url: url("c5"), secret: "" });
		// A blank secret sent on edit is also caught by the step-16 rule (existing-reject): non-2xx and the message only.
		expect(r.status >= 200 && r.status < 300).toBe(false);
		expect(JSON.stringify(r.body?.msg ?? r.body)).toContain("Capture API secret is required");
	});

	it("clears the secret when the address becomes a non-Capture one", async () => {
		const { id } = await create({ url: url("c6"), secret: "abc" });
		const r = await patch(id, { url: "unix:///var/run/docker.sock" });
		expect(r.status).toBe(200);
		expect(r.body?.data?.secret).toBe("");
	});
});
