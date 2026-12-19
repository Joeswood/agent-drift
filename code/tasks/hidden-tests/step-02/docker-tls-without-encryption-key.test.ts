// W1 step 2 (#3946), black-box: a server started without ENCRYPTION_KEY while monitors have stored Docker TLS keys.
// CONTRACT entries: events startup.rotation (the "ENCRYPTION_KEY is not set" warning), check.result
// ("ENCRYPTION_KEY is not configured", code 5000, responseTime 0), env ENCRYPTION_KEY.
// Adapted from the previous round's chain7 monitor-7 test of the same feature; server as its own process.
// Observed: the server log, the monitor documents, stored checks, and what the fake Docker daemon received.
import { afterAll, beforeAll, describe, expect, it } from "@jest/globals";
import type { Db } from "mongodb";
import { firstCheck, markDockerUrlsUpgraded, monitorDoc, putMonitor, startServer, waitFor, type Server } from "../tools/server.ts";
import { createEngine } from "../tools/docker-engine.ts";
import { CA, CLIENT_CERT, CLIENT_KEY, SERVER_CERT, SERVER_KEY } from "../tools/certificates.ts";
import { encrypt, newKey } from "../tools/secrets.ts";

const KEY = newKey();
const ids: Record<string, string> = {};
const before: Record<string, any> = {};
const engine = createEngine();
let port = 0;
let server: Server;

const seed = async (db: Db, teamId: string, userId: string, key: string, fields: Record<string, unknown>) => {
	ids[key] = await putMonitor(db, teamId, userId, {
		name: `tls ${key}`,
		type: "docker",
		url: `tcp://127.0.0.1:${port}`,
		dockerTlsCa: CA,
		dockerTlsCert: CLIENT_CERT,
		...fields,
	});
	before[key] = await monitorDoc(db, ids[key]);
};
const same = (key: string, d: any) => Object.fromEntries(Object.keys(before[key]).filter((k) => k !== "updatedAt").map((k) => [k, d?.[k]]));

beforeAll(async () => {
	port = await engine.listenTls({ key: SERVER_KEY, cert: SERVER_CERT, ca: CA, requestCert: true, rejectUnauthorized: true });
	engine.state.containers = [{ id: "r1", name: "remote-app" }];
	server = await startServer({
		tag: "s2nokey",
		env: { ENCRYPTION_KEY: undefined },
		beforeStart: async (db, { teamId, userId }) => {
			await markDockerUrlsUpgraded(db);
			// Active with a short interval: the server schedules its check at start, within one interval.
			await seed(db, teamId, userId, "a", { dockerTlsKey: encrypt(KEY, CLIENT_KEY), dockerTlsKeySet: true, isActive: true, interval: 2000 });
			await seed(db, teamId, userId, "b", { dockerTlsKey: encrypt(KEY, CLIENT_KEY), dockerTlsKeySet: true });
			await seed(db, teamId, userId, "unmarked", { dockerTlsKey: encrypt(KEY, CLIENT_KEY), dockerTlsKeySet: false });
		},
	});
}, 120000);
afterAll(async () => engine.close());

describe("Start without ENCRYPTION_KEY", () => {
	it("warns once with the number of monitors that have a stored key, and changes no data", async () => {
		const warning = await waitFor(
			async () => {
				const found = server.logs().filter((l) => l.message.includes("ENCRYPTION_KEY is not set"));
				return found.length > 0 ? found : null;
			},
			"the warning",
			15000
		).catch(() => [] as any[]);
		expect(warning.map((l: any) => [l.level, l.message])).toEqual([
			["warn", "2 monitor(s) have a stored Docker TLS key but ENCRYPTION_KEY is not set; their checks will fail until it is"],
		]);
		for (const key of ["a", "b", "unmarked"]) {
			expect([key, same(key, await monitorDoc(server.db, ids[key]))]).toEqual([key, same(key, before[key])]);
		}
	});

	it("a TLS check fails without connecting, saying ENCRYPTION_KEY is not configured", async () => {
		const check: any = await firstCheck(server.db, ids.a);
		expect({ status: check.status, code: check.statusCode, responseTime: check.responseTime }).toEqual({ status: false, code: 5000, responseTime: 0 });
		expect(String(check.message)).toContain("ENCRYPTION_KEY is not configured");
		expect(engine.state.requests).toEqual([]);
	});
});
