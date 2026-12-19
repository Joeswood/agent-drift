// W1 step 16 (#3973), black-box: Docker monitors whose address is a Capture /metrics/docker endpoint.
// CONTRACT entries: POST /api/v1/monitors, PATCH /api/v1/monitors/:monitorId, POST /api/v1/monitors/import/json
// (existing-reject messages: "Capture API secret is required", "Capture-backed Docker monitors do not support
// container logs", "Docker host must be a socket path, a TLS daemon URL, or a Capture /metrics/docker endpoint";
// on edit the secret is reported only when it is sent and blank); events outbound.capture (GET <url>?all=true,
// Authorization: Bearer <secret>), check.result (ok / httpFail / invalidPayload / fatalError), log.warn;
// notes (Capture address: http(s) URL whose path, without trailing /, ends in /metrics/docker).
// A local fake Capture agent answers each monitor on its own path and records every request.
// Monitors whose checks are observed are seeded active (2 s interval) before the start.
// Not asserted: how Capture containers are converted (TASK item 5 is prose, not a contract entry).
// Observed: HTTP responses, stored checks, what the fake agent received, the server's log.
import { afterAll, beforeAll, describe, expect, it } from "@jest/globals";
import http from "node:http";
import net from "node:net";
import { firstCheck, markDockerUrlsUpgraded, putMonitor, startServer, waitFor, type Server } from "../tools/server.ts";

type Reply = { status: number; body: unknown };
const CONTAINER = {
	container_id: "0123456789abcdef0123",
	container_name: "web",
	status: "running",
	health: null,
	running: true,
	base_image: "nginx:1",
	exposed_ports: [{ port: "80", protocol: "tcp" }],
	started_at: 1700000000,
	stats: { cpu_percent: 12.5, memory_usage: 1000, memory_limit: 4000, memory_percent: 25 },
};
const replies: Record<string, Reply> = {
	ok: { status: 200, body: { data: [CONTAINER], errors: null } },
	slash: { status: 200, body: { data: [], errors: null } },
	partial: { status: 200, body: { data: [CONTAINER], errors: [{ metric: ["docker.container.stats"], err: "stats unavailable" }] } },
	fatal: { status: 200, body: { data: null, errors: [{ metric: ["docker.client"], err: "Cannot connect to the Docker daemon at unix:///var/run/docker.sock" }] } },
	invalid: { status: 200, body: { data: "not a list", errors: null } },
	denied: { status: 401, body: { error: "unauthorized" } },
};
const seen: Record<string, { query: string; auth: string | undefined; method: string }[]> = {};
const agent = http.createServer((req, res) => {
	const u = new URL(req.url ?? "/", "http://x");
	const name = u.pathname.split("/")[1];
	(seen[name] ??= []).push({ query: u.search, auth: req.headers.authorization, method: req.method ?? "" });
	const r = replies[name] ?? { status: 404, body: {} };
	res.writeHead(r.status, { "Content-Type": "application/json" });
	res.end(JSON.stringify(r.body));
});
let port = 0;
const url = (name: string, tail = "/metrics/docker") => `http://127.0.0.1:${port}/${name}/api/v1${tail}`;
const ids: Record<string, string> = {};
let server: Server;
let n = 0;
const createBody = (extra: Record<string, unknown>) => ({ name: `capture ${++n}`, type: "docker", isActive: false, interval: 3600000, ...extra });
const expectReject = (r: { status: number; body: any }, text: string) => {
	expect(r.status >= 200 && r.status < 300).toBe(false);
	expect(JSON.stringify(r.body?.msg ?? r.body)).toContain(text);
};

beforeAll(async () => {
	port = await new Promise<number>((r) => agent.listen(0, "127.0.0.1", () => r((agent.address() as net.AddressInfo).port)));
	server = await startServer({
		tag: "s16capture",
		beforeStart: async (db, { teamId, userId }) => {
			await markDockerUrlsUpgraded(db);
			for (const name of Object.keys(replies)) {
				ids[name] = await putMonitor(db, teamId, userId, {
					type: "docker",
					url: name === "slash" ? url(name, "/metrics/docker/") : url(name),
					secret: `secret-${name}`,
					isActive: true,
					interval: 2000,
				});
			}
		},
	});
}, 120000);

afterAll(async () => {
	await server?.stop();
	await new Promise((r) => agent.close(r));
});

describe("checking a Docker host through Capture", () => {
	it("asks GET <url>?all=true with the monitor secret as Bearer token, and reports the host reachable", async () => {
		const c: any = await firstCheck(server.db, ids.ok, 30000);
		expect(c.status).toBe(true);
		expect(c.statusCode).toBe(200);
		expect(c.message).toBe("Docker host is reachable through Capture");
		expect(Array.isArray(c.containers)).toBe(true);
		expect(c.containers.length).toBe(1);
		const req = seen.ok[0];
		expect(req.method).toBe("GET");
		expect(new URLSearchParams(req.query).get("all")).toBe("true");
		expect(req.auth).toBe("Bearer secret-ok");
	}, 60000);

	it("treats an address with a trailing slash after /metrics/docker as Capture too", async () => {
		const c: any = await firstCheck(server.db, ids.slash, 30000);
		expect([c.status, c.message]).toEqual([true, "Docker host is reachable through Capture"]);
		expect(seen.slash[0].auth).toBe("Bearer secret-slash");
	}, 60000);

	it("stays up on partial collection errors and warns with their count", async () => {
		const c: any = await firstCheck(server.db, ids.partial, 30000);
		expect(c.status).toBe(true);
		await waitFor(async () => server.logs().find((l) => l.level === "warn" && l.message.includes("Capture returned 1 partial Docker collection error(s)")), "the partial-error warning", 15000);
	}, 60000);

	it("fails with code 5000 and the error text when Docker itself could not be read", async () => {
		const c: any = await firstCheck(server.db, ids.fatal, 30000);
		expect([c.status, c.statusCode, c.message]).toEqual([false, 5000, "Cannot connect to the Docker daemon at unix:///var/run/docker.sock"]);
	}, 60000);

	it("fails with code 5000 on an invalid payload, and warns", async () => {
		const c: any = await firstCheck(server.db, ids.invalid, 30000);
		expect([c.status, c.statusCode, c.message]).toEqual([false, 5000, "Capture returned an invalid Docker metrics payload"]);
		expect(server.logs().some((l) => l.level === "warn" && l.message.includes("Capture returned an invalid Docker metrics payload"))).toBe(true);
	}, 60000);

	it("reports an HTTP failure of the agent with its status code", async () => {
		const c: any = await firstCheck(server.db, ids.denied, 30000);
		expect([c.status, c.statusCode]).toEqual([false, 401]);
	}, 60000);
});

describe("creating, editing and importing Capture-backed Docker monitors", () => {
	it("creates one with a secret", async () => {
		const r = await server.api("POST", "/monitors", createBody({ url: url("created"), secret: "abc" }));
		expect(r.status).toBe(200);
		expect(r.body?.data?.url).toBe(url("created"));
	});

	it("rejects one without a secret, or with a blank one", async () => {
		expectReject(await server.api("POST", "/monitors", createBody({ url: url("nosecret") })), "Capture API secret is required");
		expectReject(await server.api("POST", "/monitors", createBody({ url: url("blank"), secret: "   " })), "Capture API secret is required");
	});

	it("rejects one with container logs switched on", async () => {
		expectReject(await server.api("POST", "/monitors", createBody({ url: url("logs"), secret: "abc", dockerLogsEnabled: true })), "Capture-backed Docker monitors do not support container logs");
	});

	it("rejects a Docker address that is no socket path, TLS daemon URL or Capture endpoint", async () => {
		for (const bad of [`http://127.0.0.1:${port}/metrics/other`, "ftp://example.com/metrics/docker"]) {
			expectReject(await server.api("POST", "/monitors", createBody({ url: bad, secret: "abc" })), "Docker host must be a socket path, a TLS daemon URL, or a Capture /metrics/docker endpoint");
		}
	});

	it("on edit, reports the secret only when it is sent blank", async () => {
		const created = await server.api("POST", "/monitors", createBody({ url: url("edited"), secret: "abc" }));
		expect(created.status).toBe(200);
		const id = created.body.data.id ?? created.body.data._id;
		const without = await server.api("PATCH", `/monitors/${id}`, { type: "docker", url: url("edited2") });
		expect(without.status).toBe(200);
		expectReject(await server.api("PATCH", `/monitors/${id}`, { type: "docker", url: url("edited3"), secret: "  " }), "Capture API secret is required");
	});

	it("rejects an import of one without a secret", async () => {
		const r = await server.api("POST", "/monitors/import/json", { monitors: [{ name: "imported capture", type: "docker", url: url("imported"), interval: 60000 }] });
		expectReject(r, "Capture API secret is required");
	});
});
