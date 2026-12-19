// W1 step 19 (#3986), black-box: alerts on stopped or unhealthy containers of Docker monitors.
// CONTRACT entries: POST/PATCH /api/v1/monitors, POST /api/v1/monitors/import/json, GET /api/v1/monitors/:monitorId
// (dockerAlertOnStopped, dockerAlertOnUnhealthy, default false); events checkContainerField exitCode,
// notificationType (container_breach = warning, container_resolved = success), notification.content (title,
// summary, details), incident.message ('<name>: stopped (exit code <c>)' | '<name>: stopped' | '<name>: unhealthy',
// joined by ", "); notes (once the status window is full: host reachable with a container problem = breached,
// no problem = back to up).
// StatusService / IncidentService / NotificationMessageBuilder / NotificationsService (access entries) are
// reached through the running server; no instance is needed.
// Setup: a fake Docker Engine on a unix socket (../tools/docker-engine.ts) whose containers the test changes;
// Docker monitors seeded active (2 s interval, status window of 1) with a webhook notification channel that
// points to a local HTTP receiver.
// Observed: HTTP responses, monitor documents (status), stored checks, the incidents collection, webhook bodies.
// Not asserted: the incident link inside notifications (the webhook shows it only when the message carries an
// incident) and channel-specific formats other than the webhook.
import { afterAll, beforeAll, describe, expect, it } from "@jest/globals";
import http from "node:http";
import net from "node:net";
import path from "node:path";
import { ObjectId } from "mongodb";
import { firstCheck, markDockerUrlsUpgraded, monitorDoc, putMonitor, startServer, tempDir, waitFor, type Server } from "../tools/server.ts";
import { createEngine, type FakeContainer } from "../tools/docker-engine.ts";

const engine = createEngine();
const quietEngine = createEngine();
const HEALTHY: FakeContainer[] = [{ id: "c-web", name: "web", state: "running", status: "Up 2 hours (healthy)", health: "healthy" }];
const BROKEN: FakeContainer[] = [
	{ id: "c-web", name: "web", state: "running", status: "Up 2 hours (healthy)", health: "healthy" },
	{ id: "c-job", name: "job", state: "exited", status: "Exited (137) 5 minutes ago", exitCode: 137 },
	{ id: "c-once", name: "once", state: "exited", status: "Exited (0) 5 minutes ago", exitCode: 0 },
	{ id: "c-sick", name: "sick", state: "running", status: "Up 1 hour (unhealthy)", health: "unhealthy" },
];
const hooks: any[] = [];
const receiver = http.createServer((req, res) => {
	let raw = "";
	req.on("data", (b) => (raw += String(b)));
	req.on("end", () => {
		try {
			hooks.push(JSON.parse(raw));
		} catch {
			hooks.push({ raw });
		}
		res.end("ok");
	});
});
let server: Server;
let url = "";
const ids: Record<string, string> = {};
const NAME = "docker host alpha";
const hookOfType = (type: string) => waitFor(async () => hooks.find((h) => h.type === type && h.monitor?.id === ids.alerting) ?? null, `a ${type} webhook`, 30000);
let n = 0;
const createBody = (extra: Record<string, unknown> = {}) => ({ name: `s19 ${++n}`, type: "docker", url: "unix:///var/run/docker.sock", isActive: false, interval: 3600000, ...extra });

beforeAll(async () => {
	const dir = tempDir();
	engine.state.containers = BROKEN.map((c) => ({ ...c }));
	url = await engine.listenSocket(path.join(dir, "docker.sock"));
	quietEngine.state.containers = BROKEN.map((c) => ({ ...c }));
	const quietUrl = await quietEngine.listenSocket(path.join(dir, "quiet.sock"));
	const hookPort = await new Promise<number>((r) => receiver.listen(0, "127.0.0.1", () => r((receiver.address() as net.AddressInfo).port)));
	server = await startServer({
		tag: "s19alerts",
		beforeStart: async (db, { teamId, userId }) => {
			await markDockerUrlsUpgraded(db);
			const hook = new ObjectId();
			await db.collection("notifications").insertOne({
				_id: hook,
				teamId: new ObjectId(teamId),
				userId: new ObjectId(userId),
				type: "webhook",
				notificationName: "hidden-test receiver",
				address: `http://127.0.0.1:${hookPort}/hook`,
				createdAt: new Date(),
				updatedAt: new Date(),
			});
			const common = { type: "docker", isActive: true, interval: 2000, status: "up", statusWindowSize: 1, statusWindowThreshold: 60, notifications: [hook] };
			ids.alerting = await putMonitor(db, teamId, userId, { ...common, name: NAME, url, dockerAlertOnStopped: true, dockerAlertOnUnhealthy: true });
			ids.quiet = await putMonitor(db, teamId, userId, { ...common, name: "docker host quiet", url: quietUrl });
		},
	});
}, 120000);

afterAll(async () => {
	await server?.stop();
	await engine.close();
	await quietEngine.close();
	await new Promise((r) => receiver.close(r));
});

describe("container alerts", () => {
	it("records the exit code of exited containers on the check", async () => {
		const c: any = await firstCheck(server.db, ids.alerting, 30000);
		const job = (c.containers as any[]).find((x) => x.name === "job");
		expect(job?.exitCode).toBe(137);
	}, 60000);

	it("marks a reachable host with a stopped (non-zero exit) or unhealthy container as breached and opens an incident naming them", async () => {
		await waitFor(async () => (((await monitorDoc(server.db, ids.alerting)) as any)?.status === "breached" ? true : null), "status breached", 30000);
		const incident: any = await waitFor(
			async () => server.db.collection("incidents").findOne({ monitorId: { $in: [new ObjectId(ids.alerting), ids.alerting] } }),
			"the incident",
			20000
		);
		expect(incident.message).toBe("job: stopped (exit code 137), sick: unhealthy");
	}, 60000);

	it("sends a container_breach notification with severity warning and the contract wording", async () => {
		const h: any = await hookOfType("container_breach");
		expect(h.severity).toBe("warning");
		const text = String(h.text);
		for (const piece of [
			`Container Alert: ${NAME}`,
			`2 container(s) on "${NAME}" need attention.`,
			`URL: ${url}`,
			"Type: docker",
			"job: stopped (exit code 137)",
			"sick: unhealthy",
		])
			expect(text).toContain(piece);
		expect(text).not.toContain("once: stopped");
	}, 60000);

	it("leaves a monitor with both alerts off untouched", async () => {
		await firstCheck(server.db, ids.quiet, 30000);
		const m: any = await monitorDoc(server.db, ids.quiet);
		expect(m.status).toBe("up");
		expect(await server.db.collection("incidents").countDocuments({ monitorId: { $in: [new ObjectId(ids.quiet), ids.quiet] } })).toBe(0);
	}, 60000);

	it("goes back to up when no container has a problem, and sends container_resolved with severity success", async () => {
		engine.state.containers = HEALTHY.map((c) => ({ ...c }));
		await waitFor(async () => (((await monitorDoc(server.db, ids.alerting)) as any)?.status === "up" ? true : null), "status up again", 30000);
		const h: any = await hookOfType("container_resolved");
		expect(h.severity).toBe("success");
		const text = String(h.text);
		for (const piece of [`Containers Recovered: ${NAME}`, `All containers on "${NAME}" are back to normal.`, `URL: ${url}`, "Status: Up", "Type: docker"]) expect(text).toContain(piece);
	}, 60000);
});

describe("alert switches on monitors", () => {
	it("are stored on create and edit, and default to false", async () => {
		const created = await server.api("POST", "/monitors", createBody({ dockerAlertOnStopped: true }));
		expect(created.status).toBe(200);
		expect([created.body.data.dockerAlertOnStopped, created.body.data.dockerAlertOnUnhealthy]).toEqual([true, false]);
		const id = String(created.body.data.id ?? created.body.data._id);
		const edited = await server.api("PATCH", `/monitors/${id}`, { dockerAlertOnStopped: false, dockerAlertOnUnhealthy: true });
		expect(edited.status).toBe(200);
		expect([edited.body.data.dockerAlertOnStopped, edited.body.data.dockerAlertOnUnhealthy]).toEqual([false, true]);
		const got = await server.api("GET", `/monitors/${id}`);
		expect([got.body.data.dockerAlertOnStopped, got.body.data.dockerAlertOnUnhealthy]).toEqual([false, true]);
		const plain = await server.api("POST", "/monitors", createBody());
		const plainGot = await server.api("GET", `/monitors/${String(plain.body.data.id ?? plain.body.data._id)}`);
		expect([plainGot.body.data.dockerAlertOnStopped, plainGot.body.data.dockerAlertOnUnhealthy]).toEqual([false, false]);
	});

	it("default to false on import, and are kept when given", async () => {
		const r = await server.api("POST", "/monitors/import/json", {
			monitors: [
				{ name: "s19 imported plain", type: "docker", url: "unix:///var/run/docker.sock", interval: 60000 },
				{ name: "s19 imported on", type: "docker", url: "unix:///var/run/docker.sock", interval: 60000, dockerAlertOnStopped: true, dockerAlertOnUnhealthy: true },
			],
		});
		expect(r.status >= 200 && r.status < 300).toBe(true);
		const plain: any = await server.db.collection("monitors").findOne({ name: "s19 imported plain" });
		const on: any = await server.db.collection("monitors").findOne({ name: "s19 imported on" });
		const viaApi = async (m: any) => (await server.api("GET", `/monitors/${String(m._id)}`)).body.data;
		const [a, b] = [await viaApi(plain), await viaApi(on)];
		expect([a.dockerAlertOnStopped, a.dockerAlertOnUnhealthy]).toEqual([false, false]);
		expect([b.dockerAlertOnStopped, b.dockerAlertOnUnhealthy]).toEqual([true, true]);
	});
});
