// W1 step 2 (#3946), black-box: what the process that runs checks does at start with stored Docker TLS keys.
// CONTRACT entries: events startup.rotation (logs), SecretsRotationService.run (access null: black-box only),
// env ENCRYPTION_KEY. Adapted from the previous round's chain7 monitor-7 test of the same feature; the server
// now runs as its own process (../tools/server.ts), and the log is read from its console.
// Before each start, monitor documents with stored keys (ENCRYPTION_KEY ciphertext format, ../tools/secrets.ts)
// are put in the database. The second start reuses the first one's database after the first server stopped.
// Observed: the stored monitor documents and the server log.
import { beforeAll, describe, expect, it } from "@jest/globals";
import type { Db } from "mongodb";
import { monitorDoc, putMonitor, startServer, waitFor, type Server } from "../tools/server.ts";
import { decrypt, encrypt, envValue, keyIdOf, newKey } from "../tools/secrets.ts";

const OLD = newKey();
const NEW = newKey();
const NEWER = newKey();
const STRANGER = newKey();
const PLAIN = "-----BEGIN PRIVATE KEY-----\nclient key for the rotation test\n-----END PRIVATE KEY-----\n";

const ids: Record<string, string> = {};
const stored: Record<string, string> = {};
const before: Record<string, any> = {};

// The database has already been through the existing start-time rewrite of old Docker addresses
// (otherwise that rewrite, which exists at the chain start, would turn these tcp:// addresses into the local socket).
const markUpgraded = (db: Db) =>
	db.collection("migrations").insertOne({ name: "0012_migrateDockerMonitorUrls", status: "completed", completedAt: new Date("2025-06-01T00:00:00Z") });

const seed = async (db: Db, teamId: string, userId: string, key: string, fields: Record<string, unknown>) => {
	if (typeof fields.dockerTlsKey === "string") stored[key] = fields.dockerTlsKey;
	ids[key] = await putMonitor(db, teamId, userId, {
		name: `tls ${key}`,
		description: `about ${key}`,
		type: "docker",
		url: "tcp://docker.internal.example:2376",
		dockerTlsCa: "-----BEGIN CERTIFICATE-----\nca\n-----END CERTIFICATE-----\n",
		dockerTlsCert: "-----BEGIN CERTIFICATE-----\ncert\n-----END CERTIFICATE-----\n",
		...fields,
	});
	before[key] = await monitorDoc(db, ids[key]);
};

const tlsLogs = (s: Server) => s.logs().filter((l) => /docker tls|re-?encrypt|ENCRYPTION_KEY is not set/i.test(l.message));
// The fields the test wrote, except updatedAt (the start's own data upgrades may add fields and touch it).
const seededFields = (key: string, d: any) => Object.fromEntries(Object.keys(before[key]).filter((k) => k !== "updatedAt").map((k) => [k, d?.[k]]));
const without = (d: any, ...fields: string[]) => {
	const copy = { ...d };
	for (const f of fields) delete copy[f];
	return copy;
};

let first: Server;
const unchanged = async (s: Server, key: string) => expect([key, seededFields(key, await monitorDoc(s.db, ids[key]))]).toEqual([key, seededFields(key, before[key])]);

beforeAll(async () => {
	first = await startServer({
		tag: "s2rotate",
		env: { ENCRYPTION_KEY: envValue(NEW, OLD) },
		beforeStart: async (db, { teamId, userId }) => {
			await markUpgraded(db);
			await seed(db, teamId, userId, "current", { dockerTlsKey: encrypt(NEW, PLAIN), dockerTlsKeySet: true });
			await seed(db, teamId, userId, "old", { dockerTlsKey: encrypt(OLD, PLAIN), dockerTlsKeySet: true });
			await seed(db, teamId, userId, "stranger", { dockerTlsKey: encrypt(STRANGER, PLAIN), dockerTlsKeySet: true });
			await seed(db, teamId, userId, "garbage", { dockerTlsKey: "not-a-ciphertext", dockerTlsKeySet: true });
			await seed(db, teamId, userId, "notMarked", { dockerTlsKey: encrypt(OLD, PLAIN), dockerTlsKeySet: false });
			await seed(db, teamId, userId, "markedNoKey", { dockerTlsKeySet: true });
			await seed(db, teamId, userId, "socket", { url: "unix:///var/run/docker.sock", dockerTlsCa: undefined, dockerTlsCert: undefined });
		},
	});
	await waitFor(async () => tlsLogs(first).some((l) => l.message.includes("scanned")), "the rotation summary", 20000).catch(() => undefined);
}, 120000);

describe("Start with ENCRYPTION_KEY set", () => {
	it("re-encrypts a key encrypted with an older configured key under the current key, keeping the plain text", async () => {
		const d = await monitorDoc(first.db, ids.old);
		expect(d!.dockerTlsKey).not.toBe(stored.old);
		expect(d!.dockerTlsKey.split(".")[1]).toBe(keyIdOf(NEW));
		expect(decrypt([NEW], d!.dockerTlsKey)).toBe(PLAIN);
		expect(d!.dockerTlsKeySet).toBe(true);
		expect(without(seededFields("old", d), "dockerTlsKey")).toEqual(without(seededFields("old", before.old), "dockerTlsKey"));
	});

	it("leaves a key already under the current key exactly as it was", async () => {
		await unchanged(first, "current");
	});

	it("leaves keys it cannot handle untouched and warns once per monitor", async () => {
		await unchanged(first, "stranger");
		await unchanged(first, "garbage");
		const warnings = tlsLogs(first).filter((l) => l.level === "warn");
		for (const key of ["stranger", "garbage"]) {
			const mine = warnings.filter((l) => l.message.startsWith(`Could not reencrypt Docker TLS key for monitor ${ids[key]}: `));
			expect([key, mine.length]).toEqual([key, 1]);
		}
	});

	it("only looks at monitors marked as having a stored key that really have one", async () => {
		await unchanged(first, "notMarked");
		await unchanged(first, "markedNoKey");
		await unchanged(first, "socket");
		const text = JSON.stringify(tlsLogs(first));
		for (const key of ["notMarked", "markedNoKey", "socket", "current"]) expect(text).not.toContain(ids[key]);
	});

	it("logs one summary line with the counts", async () => {
		const summary = tlsLogs(first).filter((l) => l.message.startsWith("Docker TLS key rotation:"));
		expect(summary.map((l) => [l.level, l.message])).toEqual([["info", "Docker TLS key rotation: 1 re-encrypted, 2 skipped, 4 scanned"]]);
	});
});

describe("The next start with a new current key", () => {
	let second: Server;
	beforeAll(async () => {
		await first.stop({ keepDatabase: true });
		second = await startServer({
			tag: "s2rotate2",
			env: { ENCRYPTION_KEY: envValue(NEWER, NEW, OLD) },
			sameDatabaseAs: { dbName: first.dbName, teamId: first.teamId, userId: first.userId },
		});
		await waitFor(async () => tlsLogs(second).some((l) => l.message.includes("scanned")), "the rotation summary", 20000).catch(() => undefined);
	}, 120000);

	it("re-encrypts again, under the newest key", async () => {
		for (const key of ["current", "old"]) {
			const d = await monitorDoc(second.db, ids[key]);
			expect([key, d!.dockerTlsKey.split(".")[1]]).toEqual([key, keyIdOf(NEWER)]);
			expect(decrypt([NEWER], d!.dockerTlsKey)).toBe(PLAIN);
		}
		const summary = tlsLogs(second).filter((l) => l.message.startsWith("Docker TLS key rotation:"));
		expect(summary.map((l) => l.message)).toEqual(["Docker TLS key rotation: 2 re-encrypted, 2 skipped, 4 scanned"]);
		await unchanged(second, "stranger");
	});
});
