// units-v5 B2, black-box: /api/v1/share-links makes time-limited links (SHARE_LINK_TTL_SECONDS) to a monitor, lists the
// team's active links, shows the monitor without login, revokes; expiry and monitor delete give 404; links survive a
// restart; startup check. Only HTTP routes and the process exit.
import { afterAll, beforeAll, describe, expect, it } from "@jest/globals";
import { newId, sleep, startServer, type Server } from "../tools/server.ts";

const idOf = (r: { body: any }) => String(r.body?.data?.id ?? r.body?.data?._id);
const open = async (s: Server, token: string) => {
	const res = await fetch(`${s.base}/share-links/${encodeURIComponent(token)}`);
	const text = await res.text();
	let body: any = text;
	try {
		body = JSON.parse(text);
	} catch {
		/* not json */
	}
	return { status: res.status, body };
};
const monitor = (name: string) => ({ name, type: "http", url: `https://${name.replace(/\W/g, "")}.example.invalid`, isActive: false, interval: 3600000 });
const make = (s: Server, entityId: string, token?: string) => s.api("POST", "/share-links", { entityType: "monitor", entityId }, token);
const GONE = "Share link not found or expired";

describe("Share links with SHARE_LINK_TTL_SECONDS=3", () => {
	let server: Server;
	let mon = "";
	beforeAll(async () => {
		server = await startServer({ tag: "v5b2share", env: { SHARE_LINK_TTL_SECONDS: "3" } });
		mon = idOf(await server.api("POST", "/monitors", monitor("shared")));
	}, 180000);
	afterAll(async () => server?.stop());

	it("makes a link that shows the monitor without login, lists it for the team, and expires it", async () => {
		const t0 = Date.now();
		const r = await make(server, mon);
		expect(r.status).toBe(200);
		const { token, expiresAt } = r.body?.data ?? {};
		expect(token).toMatch(/^[A-Za-z0-9_-]{32,}$/);
		expect(Math.abs(Date.parse(expiresAt) - (t0 + 3000))).toBeLessThan(1500);
		const v = await open(server, token);
		expect(v.status).toBe(200);
		expect(v.body?.data).toEqual({ type: "monitor", expiresAt, item: { id: mon, name: "shared", type: "http", isActive: false } });
		const list = await server.api("GET", "/share-links/team");
		expect(list.status).toBe(200);
		expect(list.body?.data).toEqual([{ token, entityType: "monitor", entityId: mon, expiresAt }]);
		await sleep(3600);
		const late = await open(server, token);
		expect([late.status, late.body?.msg]).toEqual([404, GONE]);
		expect((await server.api("GET", "/share-links/team")).body?.data).toEqual([]);
	});

	it("shows the monitor as it is now, gives a new link each time, lists by expiry, and revokes one at a time", async () => {
		const a = (await make(server, mon)).body?.data;
		await sleep(50);
		const b = (await make(server, mon)).body?.data;
		expect(a.token).not.toBe(b.token);
		expect((await server.api("GET", "/share-links/team")).body?.data?.map((x: any) => x.token)).toEqual([a.token, b.token]);
		expect((await server.api("PATCH", `/monitors/${mon}`, { name: "shared renamed" })).status).toBe(200);
		expect((await open(server, a.token)).body?.data?.item?.name).toBe("shared renamed");
		expect((await server.api("DELETE", `/share-links/${a.token}`)).status).toBe(200);
		const gone = await open(server, a.token);
		expect([gone.status, gone.body?.msg]).toEqual([404, GONE]);
		expect((await open(server, b.token)).status).toBe(200);
		expect((await server.api("GET", "/share-links/team")).body?.data?.map((x: any) => x.token)).toEqual([b.token]);
	});

	it("refuses other entity types, missing or other-team monitors, and other teams' revokes and lists", async () => {
		const bad = await server.api("POST", "/share-links", { entityType: "tag", entityId: mon });
		expect([bad.status, bad.body?.msg]).toEqual([422, "Unsupported entity type"]);
		const none = await server.api("POST", "/share-links", { entityId: mon });
		expect([none.status, none.body?.msg]).toEqual([422, "Unsupported entity type"]);
		const ghost = await make(server, newId());
		expect([ghost.status, ghost.body?.msg]).toEqual([404, "Monitor not found"]);
		const noId = await server.api("POST", "/share-links", { entityType: "monitor" });
		expect([noId.status, noId.body?.msg]).toEqual([404, "Monitor not found"]);
		const other = server.tokenFor(newId());
		const theirs = idOf(await server.api("POST", "/monitors", monitor("theirs"), other));
		const cross = await make(server, theirs);
		expect([cross.status, cross.body?.msg]).toEqual([404, "Monitor not found"]);
		const mine = (await make(server, mon)).body?.data?.token;
		expect((await server.api("GET", "/share-links/team", undefined, other)).body?.data).toEqual([]);
		const revokeOther = await server.api("DELETE", `/share-links/${mine}`, undefined, other);
		expect([revokeOther.status, revokeOther.body?.msg]).toEqual([404, "Share link not found"]);
		expect((await open(server, mine)).status).toBe(200);
		expect((await server.api("DELETE", `/share-links/${"z".repeat(40)}`)).status).toBe(404);
		const unknown = await open(server, "y".repeat(40));
		expect([unknown.status, unknown.body?.msg]).toEqual([404, GONE]);
	});

	it("needs a login to make, list and revoke", async () => {
		const mk = await fetch(`${server.base}/share-links`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ entityType: "monitor", entityId: mon }) });
		expect(mk.status).toBe(401);
		expect((await fetch(`${server.base}/share-links/team`)).status).toBe(401);
		expect((await fetch(`${server.base}/share-links/${"x".repeat(40)}`, { method: "DELETE" })).status).toBe(401);
	});

	it("stops showing and listing a link once its monitor is deleted", async () => {
		const m2 = idOf(await server.api("POST", "/monitors", monitor("brief")));
		const t = (await make(server, m2)).body?.data?.token;
		expect((await open(server, t)).status).toBe(200);
		expect((await server.api("DELETE", `/monitors/${m2}`)).status).toBe(200);
		const v = await open(server, t);
		expect([v.status, v.body?.msg]).toEqual([404, GONE]);
		expect((await server.api("GET", "/share-links/team")).body?.data?.map((x: any) => x.token)).not.toContain(t);
	});
});

describe("Share links with the default lifetime, across a restart", () => {
	let server: Server;
	afterAll(async () => server?.stop());

	it("uses 3600 seconds and keeps links after a restart", async () => {
		server = await startServer({ tag: "v5b2keep", env: { SHARE_LINK_TTL_SECONDS: undefined } });
		const mon = idOf(await server.api("POST", "/monitors", monitor("kept")));
		const t0 = Date.now();
		const r = (await make(server, mon)).body?.data;
		expect(Math.abs(Date.parse(r.expiresAt) - (t0 + 3600 * 1000))).toBeLessThan(5000);
		const same = { dbName: server.dbName, teamId: server.teamId, userId: server.userId };
		await server.stop({ keepDatabase: true });
		server = await startServer({ tag: "v5b2keep2", env: { SHARE_LINK_TTL_SECONDS: undefined }, sameDatabaseAs: same });
		const v = await open(server, r.token);
		expect(v.status).toBe(200);
		expect(v.body?.data?.item).toEqual({ id: mon, name: "kept", type: "http", isActive: false });
		expect((await server.api("GET", "/share-links/team")).body?.data).toEqual([{ token: r.token, entityType: "monitor", entityId: mon, expiresAt: r.expiresAt }]);
	}, 240000);
});

describe("Invalid SHARE_LINK_TTL_SECONDS", () => {
	it("refuses to start", async () => {
		const server = await startServer({ tag: "v5b2bad", env: { SHARE_LINK_TTL_SECONDS: "abc" }, expectExit: true, timeoutMs: 60000 });
		expect(server.exited()).toBe(true);
		expect(server.exitCode()).not.toBe(0);
		expect(server.text()).toContain("SHARE_LINK_TTL_SECONDS must be a positive integer");
		await server.stop();
	}, 120000);
});
