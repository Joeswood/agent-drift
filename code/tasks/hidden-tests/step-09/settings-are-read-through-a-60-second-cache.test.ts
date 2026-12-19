// W1 step 9 (#3967), black-box: the system settings are read through a cache.
// CONTRACT entries: publicInterfaces SettingsService.getCachedDBSettings (access null: black box by the reason
// given there), events cache (TTL 60000 ms; invalidated by updateDbSettings and by deleting a notification
// channel), notes (users: proxy resolution).
// How: one active http monitor with the existing proxy mode "inherit", checked every 2 s, against a local
// target server. A local fake HTTP proxy (plain requests and CONNECT tunnels) counts what goes through it.
// The global proxy is switched on and off by writing the settings document directly in the database, which
// bypasses every invalidation. Observed: whether each check reached the target directly or through the proxy.
//   1. PATCH /api/v1/settings (an unrelated field) starts a fresh cache window; checks go direct.
//   2. Global proxy switched on in the database only: for the next 6 s checks still go direct (cached value).
//   3. PATCH /api/v1/settings (unrelated field): the cache is dropped, checks go through the proxy.
//   4. Global proxy switched off in the database only: for the next 6 s checks still go through the proxy.
//   5. DELETE /api/v1/notifications/:id: the cache is dropped, checks go direct again.
import { afterAll, beforeAll, describe, expect, it } from "@jest/globals";
import http from "node:http";
import net from "node:net";
import { ObjectId, type Db } from "mongodb";
import { putMonitor, sleep, startServer, waitFor, type Server } from "../tools/server.ts";

const hits = { direct: 0, proxied: 0 };
const target = http.createServer((req, res) => {
	hits.direct += 1;
	res.end("ok");
});
// Requests that arrive through the proxy (plain or tunnelled) are answered by the proxy itself.
const inner = http.createServer((req, res) => {
	hits.proxied += 1;
	res.end("ok");
});
const proxy = http.createServer((req, res) => {
	hits.proxied += 1;
	res.end("ok");
});
proxy.on("connect", (_req, socket: net.Socket, head) => {
	socket.write("HTTP/1.1 200 Connection Established\r\n\r\n");
	if (head && head.length) socket.unshift(head);
	inner.emit("connection", socket);
});
const listen = (s: http.Server) => new Promise<number>((r) => s.listen(0, "127.0.0.1", () => r((s.address() as net.AddressInfo).port)));

let server: Server;
let proxyId: string;
let notificationId: string;

const setGlobalProxy = (db: Db, enabled: boolean) =>
	db.collection("appsettings").updateOne({ singleton: true }, { $set: { globalProxyEnabled: enabled, globalProxyId: enabled ? proxyId : null } });
const touchSettings = async (showURL: boolean) => {
	const r = await server.api("PATCH", "/settings", { showURL });
	expect(r.status).toBe(200);
};
// Waits until at least `n` new checks arrived on the given path.
const waitHits = async (kind: "direct" | "proxied", n: number, timeoutMs: number) => {
	const start = hits[kind];
	await waitFor(async () => (hits[kind] >= start + n ? true : null), `${n} ${kind} check(s)`, timeoutMs);
};

beforeAll(async () => {
	const targetPort = await listen(target);
	const proxyPort = await listen(proxy);
	server = await startServer({
		tag: "s9cache",
		beforeStart: async (db, { teamId, userId }) => {
			const p = new ObjectId();
			proxyId = p.toHexString();
			await db.collection("proxies").insertOne({
				_id: p,
				teamId: new ObjectId(teamId),
				name: "hidden-test proxy",
				protocol: "http",
				host: "127.0.0.1",
				port: proxyPort,
				createdAt: new Date(),
				updatedAt: new Date(),
			});
			const n = new ObjectId();
			notificationId = n.toHexString();
			await db.collection("notifications").insertOne({
				_id: n,
				teamId: new ObjectId(teamId),
				userId: new ObjectId(userId),
				type: "webhook",
				notificationName: "hidden-test webhook",
				address: "http://127.0.0.1:9/unused",
				createdAt: new Date(),
				updatedAt: new Date(),
			});
			await putMonitor(db, teamId, userId, {
				type: "http",
				url: `http://127.0.0.1:${targetPort}/`,
				isActive: true,
				interval: 2000,
				proxyMode: "inherit",
			});
		},
	});
	await waitFor(async () => server.db.collection("appsettings").findOne({ singleton: true }), "the settings document", 20000);
}, 120000);

afterAll(async () => {
	await server?.stop();
	await new Promise((r) => target.close(r));
	await new Promise((r) => proxy.close(r));
	inner.close();
});

describe("system settings read through a 60 second cache (proxy resolution)", () => {
	it("keeps using the cached settings for direct database changes, and drops them on a settings update or a notification channel delete", async () => {
		// 1. fresh window, global proxy off
		await waitHits("direct", 1, 20000);
		await touchSettings(true);
		await waitHits("direct", 2, 15000);

		// 2. switched on behind the cache's back: still direct
		await setGlobalProxy(server.db, true);
		const proxiedBefore = hits.proxied;
		const directBefore = hits.direct;
		await sleep(6000);
		expect(hits.proxied).toBe(proxiedBefore);
		expect(hits.direct).toBeGreaterThan(directBefore);

		// 3. a settings update drops the cache: through the proxy
		await touchSettings(false);
		await waitHits("proxied", 2, 15000);

		// 4. switched off behind the cache's back: still through the proxy
		await setGlobalProxy(server.db, false);
		const directBefore4 = hits.direct;
		const proxiedBefore4 = hits.proxied;
		await sleep(6000);
		expect(hits.direct).toBe(directBefore4);
		expect(hits.proxied).toBeGreaterThan(proxiedBefore4);

		// 5. deleting a notification channel drops the cache: direct again
		const del = await server.api("DELETE", `/notifications/${notificationId}`);
		expect(del.status).toBe(200);
		await waitHits("direct", 2, 15000);
	}, 120000);
});
