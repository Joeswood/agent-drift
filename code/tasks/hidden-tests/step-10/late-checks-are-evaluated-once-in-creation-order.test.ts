// W1 step 10 (#3969), FALLBACK: every stored check is evaluated exactly once, in creation order, even when
// it reaches the store after a newer check has already been evaluated.
// key bufferService), events evaluation (each stored check evaluated exactly once, by creation time; no miss
// and no duplicate with more than one process).
// Why fallback: no public route stores a check, and the server's own checks always arrive in creation order,
// so a late (older) check cannot be produced from outside. The test takes the existing check buffer from
// buildWorker in the jest process (a second process on the server's database; its worker is not started)
// and hands it checks with chosen creation times. The running server (its own process, primary queue mode)
// is the one that evaluates them.
// Observed: the monitor document's existing statusWindow (one entry per evaluated check, in evaluation order)
// and the stored checks.
import { afterAll, beforeAll, describe, expect, it } from "@jest/globals";
import { ObjectId } from "mongodb";
import { monitorDoc, newId, putMonitor, sleep, startServer, waitFor, type Server } from "../tools/server.ts";
import { buildServices, instanceOf } from "../tools/instance.ts";

let server: Server;
let buffer: any;
let monitorId: string;

const check = (status: boolean, createdAtMs: number) => ({
	id: newId(),
	createdAt: new Date(createdAtMs).toISOString(),
	updatedAt: new Date(createdAtMs).toISOString(),
	metadata: { monitorId, teamId: server.teamId, type: "http" },
	status,
	statusCode: status ? 200 : 500,
	responseTime: 5,
	message: status ? "OK" : "Internal Server Error",
});
const windowOf = async () => ((await monitorDoc(server.db, monitorId))?.statusWindow ?? []) as boolean[];
const windowLength = (n: number) => waitFor(async () => ((await windowOf()).length >= n ? true : null), `${n} evaluated checks`, 20000);

beforeAll(async () => {
	server = await startServer({
		tag: "s10eval",
		beforeStart: async (db, { teamId, userId }) => {
			// Inactive, so the server produces no checks of its own for it; the window holds up to 20 entries.
			monitorId = await putMonitor(db, teamId, userId, { type: "http", url: "http://127.0.0.1:9/", status: "up", statusWindowSize: 20 });
		},
	});
	const built = await buildServices({ tag: "s10eval", worker: true, dbName: server.dbName });
	buffer = instanceOf(built, { build: "buildWorker", key: "bufferService" });
}, 120000);

afterAll(async () => {
	await server?.stop();
});

describe("checks are evaluated once each, in creation order", () => {
	it("evaluates a check that is stored after a newer check was already evaluated", async () => {
		const now = Date.now();
		buffer.addToBuffer(check(true, now));
		await buffer.flushBuffer();
		await windowLength(1);

		buffer.addToBuffer(check(false, now - 30000)); // created earlier, stored later
		await buffer.flushBuffer();
		await windowLength(2);
		expect(await windowOf()).toEqual([true, false]);
		expect(await server.db.collection("checks").countDocuments({ "metadata.monitorId": new ObjectId(monitorId) })).toBe(2);
	}, 60000);

	it("evaluates checks stored together in creation order, whatever order they were handed over in", async () => {
		const before = (await windowOf()).length;
		const now = Date.now();
		// handed over newest first
		buffer.addToBuffer(check(false, now + 2000));
		buffer.addToBuffer(check(false, now + 1000));
		buffer.addToBuffer(check(true, now));
		await buffer.flushBuffer();
		await windowLength(before + 3);
		expect((await windowOf()).slice(before)).toEqual([true, false, false]);
	}, 60000);

	it("evaluates each check once only", async () => {
		const before = await windowOf();
		await sleep(5000); // nothing new stored: nothing is evaluated again
		expect(await windowOf()).toEqual(before);
		expect(before).toHaveLength(5);
	}, 30000);
});
