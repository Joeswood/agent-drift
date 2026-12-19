// W1 step 7 (#3959), black-box: the egress self-check settings.
// CONTRACT entries: GET /api/v1/settings and PATCH /api/v1/settings (egressCheckEnabled, egressCheckTargets,
// egressPollIntervalSeconds, egressNotifications), DELETE /api/v1/notifications/:id (drops the id from
// egressNotifications). Server as its own process (../tools/server.ts). Validation failures: only non-2xx plus
// an error message. The notification used by the delete case is put straight into the database (creating one
// is not part of this step's contract).
// Observed: HTTP responses.
import { afterAll, beforeAll, describe, expect, it } from "@jest/globals";
import { ObjectId } from "mongodb";
import { startServer, type Server } from "../tools/server.ts";

let server: Server;
beforeAll(async () => {
	server = await startServer({ tag: "s7settings" });
}, 120000);
afterAll(async () => server?.stop());

const settings = async () => {
	const r = await server.api("GET", "/settings");
	expect([r.status, r.body?.msg]).toEqual([200, r.body?.msg]);
	return r.body.data.settings;
};
const patch = (b: Record<string, unknown>) => server.api("PATCH", "/settings", b);
const rejected = (r: { status: number; body: any }) => r.status >= 300 && typeof r.body?.msg === "string" && r.body.msg.length > 0;

describe("Egress settings", () => {
	it("default to off, the two public resolvers as targets, and no notifications", async () => {
		const s = await settings();
		expect(s.egressCheckEnabled).toBe(false);
		expect(s.egressCheckTargets).toEqual(["1.1.1.1", "8.8.8.8"]);
		expect(s.egressNotifications).toEqual([]);
	});

	it("default the poll interval to 30 seconds", async () => {
		expect((await settings()).egressPollIntervalSeconds).toBe(30);
	});

	it("save and return every accepted target form, the switch and notification ids", async () => {
		const targets = ["https://example.com/health", "http://10.0.0.1:8080/", "example.com:443", "[2001:db8::1]:53", "example.com", "10.0.0.2", "2001:db8::2", "[2001:db8::3]", "localhost", "127.0.0.1:9"];
		const ids = [new ObjectId().toHexString(), new ObjectId().toHexString()];
		const r = await patch({ egressCheckEnabled: true, egressCheckTargets: targets, egressNotifications: ids });
		expect([r.status, r.body?.msg]).toEqual([200, r.body?.msg]);
		expect(r.body.data.settings.egressCheckEnabled).toBe(true);
		expect(r.body.data.settings.egressCheckTargets).toEqual(targets);
		expect(r.body.data.settings.egressNotifications).toEqual(ids);
		const s = await settings();
		expect([s.egressCheckEnabled, s.egressCheckTargets, s.egressNotifications]).toEqual([true, targets, ids]);
		const off = await patch({ egressCheckEnabled: false });
		expect(off.status).toBe(200);
		expect((await settings()).egressCheckEnabled).toBe(false);
	});

	it("reject targets that are not a host, IP, host:port or http(s) URL, more than 10 targets, and bad notification ids", async () => {
		const cases: Record<string, Record<string, unknown>> = {
			notAHost: { egressCheckTargets: ["not a host!"] },
			ftp: { egressCheckTargets: ["ftp://example.com"] },
			portTooBig: { egressCheckTargets: ["example.com:70000"] },
			badBracket: { egressCheckTargets: ["[not-ipv6]:80"] },
			empty: { egressCheckTargets: ["   "] },
			tooLong: { egressCheckTargets: [`${"a".repeat(250)}.com`] },
			eleven: { egressCheckTargets: Array.from({ length: 11 }, (_, i) => `10.0.0.${i + 1}`) },
			badId: { egressNotifications: ["xyz"] },
			shortId: { egressNotifications: ["abc123"] },
		};
		for (const [name, b] of Object.entries(cases)) expect([name, rejected(await patch(b))]).toEqual([name, true]);
	});

	it("accept a poll interval from 5 to 600 whole seconds and reject others", async () => {
		for (const v of [5, 600]) {
			const r = await patch({ egressPollIntervalSeconds: v });
			expect([v, r.status]).toEqual([v, 200]);
			expect((await settings()).egressPollIntervalSeconds).toBe(v);
		}
		for (const v of [4, 601, 5.5]) expect([v, rejected(await patch({ egressPollIntervalSeconds: v }))]).toEqual([v, true]);
	});
});

describe("Deleting a notification", () => {
	it("drops its id from the egress notifications", async () => {
		const gone = new ObjectId();
		const kept = new ObjectId().toHexString();
		await server.db.collection("notifications").insertOne({
			_id: gone,
			userId: new ObjectId(server.userId),
			teamId: new ObjectId(server.teamId),
			type: "webhook",
			notificationName: "egress hook",
			address: "http://127.0.0.1:9/hook",
			createdAt: new Date(),
			updatedAt: new Date(),
		});
		const set = await patch({ egressNotifications: [gone.toHexString(), kept] });
		expect([set.status, set.body?.msg]).toEqual([200, set.body?.msg]);
		const del = await server.api("DELETE", `/notifications/${gone.toHexString()}`);
		expect([del.status, del.body?.msg]).toEqual([200, del.body?.msg]);
		expect((await settings()).egressNotifications).toEqual([kept]);
	});
});
