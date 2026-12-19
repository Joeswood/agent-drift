// W1 step 18 (#3975), black-box: GET /api/v1/status-page/:url/incidents/:monitorId?date=YYYY-MM-DD.
// CONTRACT entries: that route (response {success, msg "Incidents retrieved successfully", data.incidents},
// public incident fields, newest startTime first, [] when none; 403 Forbidden for an unpublished page and a
// requester of another team; 404 "Monitor not found on this status page"; existing-reject for a bad monitor
// id or date with the two messages); events cors (same cross-origin rule as the public status page route;
// other multi-segment sub-paths are not public); notes (the day is cut in the page timezone, default
// Etc/UTC, 00:00:00.000 to 23:59:59.999; every incident overlapping the day is returned; access control as
// GET /api/v1/status-page/:url).
// StatusPageService.getPublicMonitorIncidents (access buildApi) is reached through the route.
// Setup: monitors seeded in the database; status pages created through the existing POST /api/v1/status-page;
// incidents written directly into the existing incidents collection.
// Observed: HTTP responses and CORS headers.
import { afterAll, beforeAll, describe, expect, it } from "@jest/globals";
import { ObjectId } from "mongodb";
import { newId, putMonitor, startServer, type Server } from "../tools/server.ts";

let server: Server;
let onPage = "";
let offPage = "";
const inc: Record<string, string> = {};
const PUBLIC_FIELDS = ["id", "monitorId", "status", "startTime", "endTime", "resolutionType", "message", "statusCode", "createdAt"];
const DOMAIN = "status.hidden-test.example";

const anon = async (path: string, headers: Record<string, string> = {}, method = "GET") => {
	const res = await fetch(`${server.base}${path}`, { method, headers });
	const raw = await res.text();
	let body: any = raw;
	try {
		body = JSON.parse(raw);
	} catch {
		/* not json */
	}
	return { status: res.status, body, headers: res.headers };
};
const createPage = async (fields: Record<string, unknown>) => {
	const r = await server.api("POST", "/status-page", { type: ["uptime"], companyName: "Hidden", showUptimePercentage: true, monitors: [onPage], ...fields });
	expect([r.status, r.body?.msg]).toEqual([r.status >= 200 && r.status < 300 ? r.status : 200, r.body?.msg]);
};
const ids = (r: { body: any }) => ((r.body?.data?.incidents ?? []) as any[]).map((i) => String(i.id));
const reject = (r: { status: number; body: any }, text: string) => {
	expect(r.status >= 200 && r.status < 300).toBe(false);
	expect(JSON.stringify(r.body?.msg ?? r.body)).toContain(text);
};

beforeAll(async () => {
	server = await startServer({
		tag: "s18incidents",
		beforeStart: async (db, { teamId, userId }) => {
			onPage = await putMonitor(db, teamId, userId, { type: "http", url: "http://127.0.0.1:9/", status: "up" });
			offPage = await putMonitor(db, teamId, userId, { type: "http", url: "http://127.0.0.1:9/", status: "up" });
			const put = async (name: string, start: string, end: string | null, extra: Record<string, unknown> = {}) => {
				const _id = new ObjectId();
				inc[name] = _id.toHexString();
				await db.collection("incidents").insertOne({
					_id,
					monitorId: new ObjectId(onPage),
					teamId: new ObjectId(teamId),
					startTime: new Date(start),
					endTime: end ? new Date(end) : null,
					status: end === null,
					message: "Service unavailable",
					statusCode: 503,
					resolutionType: end ? "automatic" : null,
					createdAt: new Date(start),
					updatedAt: new Date(start),
					...extra,
				});
			};
			await put("crossesMidnight", "2025-03-09T23:00:00.000Z", "2025-03-10T01:00:00.000Z");
			await put("midday", "2025-03-10T10:00:00.000Z", "2025-03-10T11:00:00.000Z");
			await put("ongoing", "2025-03-10T20:00:00.000Z", null);
			await put("lastMs", "2025-03-10T23:59:30.000Z", "2025-03-11T00:30:00.000Z");
			await put("dayBefore", "2025-03-08T10:00:00.000Z", "2025-03-09T22:59:59.000Z");
			await put("dayAfter", "2025-03-11T00:00:00.000Z", "2025-03-11T01:00:00.000Z");
			// 2025-03-10 22:00 in New York (UTC-4 since 9 March): 11 March in UTC
			await put("newYorkEvening", "2025-03-11T02:00:00.000Z", "2025-03-11T02:30:00.000Z");
		},
	});
	await createPage({ url: "s18-public", isPublished: true, customDomain: DOMAIN });
	await createPage({ url: "s18-private", isPublished: false });
	await createPage({ url: "s18-newyork", isPublished: true, timezone: "America/New_York" });
}, 120000);

afterAll(async () => {
	await server?.stop();
});

describe("incidents of one monitor on one day of a status page", () => {
	it("lists every incident overlapping the UTC day, newest start first, with the public fields only", async () => {
		const r = await anon(`/status-page/s18-public/incidents/${onPage}?date=2025-03-10`);
		expect([r.status, r.body?.success, r.body?.msg]).toEqual([200, true, "Incidents retrieved successfully"]);
		expect(ids(r)).toEqual([inc.lastMs, inc.ongoing, inc.midday, inc.crossesMidnight]);
		for (const i of r.body.data.incidents) {
			for (const k of Object.keys(i)) expect(PUBLIC_FIELDS).toContain(k);
			expect(String(i.monitorId)).toBe(onPage);
			expect(typeof i.status).toBe("boolean");
			expect(typeof i.startTime).toBe("string");
		}
		const ongoing = r.body.data.incidents.find((i: any) => String(i.id) === inc.ongoing);
		expect(ongoing.endTime).toBeNull();
	});

	it("cuts the day in the page's timezone", async () => {
		const r = await anon(`/status-page/s18-newyork/incidents/${onPage}?date=2025-03-10`);
		expect(r.status).toBe(200);
		// New York 10 March = 04:00Z on 10 March to 03:59:59.999Z on 11 March
		expect(ids(r)).toEqual([inc.newYorkEvening, inc.dayAfter, inc.lastMs, inc.ongoing, inc.midday]);
	});

	it("gives an empty list for a day without incidents", async () => {
		const r = await anon(`/status-page/s18-public/incidents/${onPage}?date=2025-01-01`);
		expect([r.status, r.body?.data?.incidents]).toEqual([200, []]);
	});

	it("answers 404 for a monitor that is not on the page", async () => {
		const r = await anon(`/status-page/s18-public/incidents/${offPage}?date=2025-03-10`);
		expect([r.status, r.body?.msg]).toEqual([404, "Monitor not found on this status page"]);
	});

	it("answers 403 Forbidden on an unpublished page to a member of another team, and serves the owner team", async () => {
		const other = server.tokenFor(newId());
		const r = await server.api("GET", `/status-page/s18-private/incidents/${onPage}?date=2025-03-10`, undefined, other);
		expect([r.status, r.body?.msg]).toEqual([403, "Forbidden"]);
		const own = await server.api("GET", `/status-page/s18-private/incidents/${onPage}?date=2025-03-10`);
		expect(own.status).toBe(200);
		expect(ids(own)).toEqual([inc.lastMs, inc.ongoing, inc.midday, inc.crossesMidnight]);
	});

	it("rejects a malformed monitor id and an impossible date", async () => {
		reject(await anon(`/status-page/s18-public/incidents/not-an-id?date=2025-03-10`), "Must be a valid monitor ID");
		reject(await anon(`/status-page/s18-public/incidents/${onPage}?date=2025-02-30`), "Date must be a valid calendar date in YYYY-MM-DD format");
		const missing = await anon(`/status-page/s18-public/incidents/${onPage}`); // date is required; no message given for a missing one
		expect(missing.status >= 200 && missing.status < 300).toBe(false);
	});

	it("follows the public status page cross-origin rule; other multi-segment sub-paths do not", async () => {
		const origin = `https://${DOMAIN}`;
		const preflight = { Origin: origin, "Access-Control-Request-Method": "GET" };
		const reference = await anon(`/status-page/s18-public`, preflight, "OPTIONS");
		expect(reference.headers.get("access-control-allow-origin")).toBe(origin);
		const incidents = await anon(`/status-page/s18-public/incidents/${onPage}`, preflight, "OPTIONS");
		expect(incidents.headers.get("access-control-allow-origin")).toBe(origin);
		const get = await anon(`/status-page/s18-public/incidents/${onPage}?date=2025-03-10`, { Origin: origin });
		expect(get.headers.get("access-control-allow-origin")).toBe(origin);
		const other = await anon(`/status-page/s18-public/other/${onPage}`, preflight, "OPTIONS");
		expect(other.headers.get("access-control-allow-origin")).not.toBe(origin);
	});
});
