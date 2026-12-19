// W1 hidden tests, FALLBACK harness: an instance of a service, taken from the collection that one of the
// assembly functions returns, by the key named in the step's CONTRACT.json `access`. Used only where the
// black-box path (HTTP, database, process log) cannot reach a contract method.
// Imports from src/ are limited to the whitelist (checklist 3.1c): the files that define buildShared,
// buildApi and buildWorker at step 0 (src/config/services.shared.ts, services.api.ts, services.worker.ts)
// and createApp (src/app.ts). Everything else the assembly functions need is built here:
//   - logger: an in-memory object with the methods of the step-0 logger interface;
//   - settings object: the full interface of CONTRACT accessBoot.settingsService (see makeSettingsService);
//   - envSettings: the fields of CONTRACT accessBoot.envSettings;
//   - encryption keys: both ways CONTRACT accessBoot.encryptionKeys names: the decoded keys as the
//     encryptionKeys argument ([] when unset) and ENCRYPTION_KEY in process.env.
// Database: the test container's MongoDB (CHAIN7_MONGO_URI), a database of its own unless one is given.
import { afterAll, jest } from "@jest/globals";
import type { Db } from "mongodb";
import { JWT_SECRET, openDatabase, sleep } from "./server.ts";

// isomorphic-dompurify loads jsdom, which require()s an ES module; Jest's ESM mode cannot do that on
// Node < 24.9. Not a system boundary; stand-in strips tags, as the app's sanitizer is configured to.
jest.unstable_mockModule("isomorphic-dompurify", () => ({ default: { sanitize: (input: string) => String(input).replace(/<[^>]*>/g, "") } }));

export type CapturedLog = { level: string; message: string; details?: unknown };

const makeLogger = () => {
	const entries: CapturedLog[] = [];
	const put = (level: string) => (c: any) => entries.push({ level, message: String(c?.message ?? ""), details: c?.details });
	const logger: any = {
		info: put("info"),
		warn: put("warn"),
		error: put("error"),
		debug: put("debug"),
		cacheLog: () => undefined,
		getLogs: () => entries.map((e) => ({ level: e.level, message: e.message })),
		buildLogEntry: (level: string, c: any) => ({ level, ...c, timestamp: new Date().toISOString() }),
		setLogLevel: () => undefined,
	};
	return { logger, entries };
};

// The settings object the test gives buildShared (review items 133 (b) and 136): it has every method of the
// step's full settings interface listed in CONTRACT accessBoot.settingsService (the union over steps 0-22:
// getSettings, areStatusPageThemesEnabled, getDBSettings, getCachedDBSettings, updateDbSettings,
// removeEgressNotification), plus setRepository, which buildShared calls since step 0 and which is ignored.
// Methods the hidden tests need read the app-settings document in the database itself, the same one
// GET/PATCH /api/v1/settings show (existing collection "appsettings", the document with singleton: true);
// tests seed it through that public route or by writing the document. Methods no test needs throw
// "not implemented" (a failure then names the method). No repository method is used.
// Used today: getSettings (read at construction since step 0), getDBSettings (egress, proxy resolution),
// getCachedDBSettings (the same readers from step 9). Anything else on the object fails loudly too.
const HIDDEN_FIELDS = { _id: 0, __v: 0, createdAt: 0, updatedAt: 0, singleton: 0 } as const;
const notImplemented = (name: string) => () => {
	throw new Error(`not implemented: settings object method ${name} (hidden-test stand-in)`);
};
const makeSettingsService = (envSettings: Record<string, unknown>, db: Db) => {
	const read = async () => ((await db.collection("appsettings").findOne({ singleton: true }, { projection: HIDDEN_FIELDS })) ?? {}) as Record<string, unknown>;
	const target: any = {
		setRepository: () => undefined,
		getSettings: () => envSettings,
		getDBSettings: read,
		getCachedDBSettings: read,
		areStatusPageThemesEnabled: notImplemented("areStatusPageThemesEnabled"),
		updateDbSettings: notImplemented("updateDbSettings"),
		removeEgressNotification: notImplemented("removeEgressNotification"),
	};
	return new Proxy(target, {
		get: (t, p) => (p in t || typeof p === "symbol" || p === "then" ? t[p] : notImplemented(String(p))),
	});
};

const stops: (() => Promise<void>)[] = [];
afterAll(async () => {
	for (const s of stops.splice(0)) await s();
}, 60000);

export const encryptionKeysFrom = (envValue: string | undefined) =>
	(envValue ?? "")
		.split(",")
		.map((s) => s.trim())
		.filter((s) => s.length > 0)
		.map((s) => Buffer.from(s, "base64"));

// Builds the shared services (and, if asked, the worker services) in this process.
export const buildServices = async ({
	tag,
	encryptionKey,
	worker = false,
	dbName,
}: {
	tag: string;
	encryptionKey?: string; // ENCRYPTION_KEY value; undefined = not set
	worker?: boolean;
	dbName?: string; // share the database of a running server
}) => {
	const { client, db, dbUrl } = await openDatabase(tag, dbName);
	if (encryptionKey === undefined) delete process.env.ENCRYPTION_KEY;
	else process.env.ENCRYPTION_KEY = encryptionKey;
	const envSettings: Record<string, unknown> = {
		jwtSecret: JWT_SECRET,
		jwtTTL: "1d",
		nodeEnv: "development",
		logLevel: "info",
		clientHost: "http://localhost:5173",
		dbConnectionString: dbUrl,
		dbType: "mongodb",
		queueMode: "primary",
		queuePrimaryProcesses: true,
		statusPageThemesEnabled: true,
		clientConfig: {},
	};
	const { logger, entries } = makeLogger();
	const settingsService = makeSettingsService(envSettings, db);
	const { buildShared } = await import("@/config/services.shared.js");
	const shared: any = await (buildShared as any)({ logger, envSettings, settingsService, encryptionKeys: encryptionKeysFrom(encryptionKey) });
	let workerServices: any = null;
	if (worker) {
		const { buildWorker } = await import("@/config/services.worker.js");
		workerServices = await (buildWorker as any)(shared, envSettings);
	}
	let stopped = false;
	const stop = async () => {
		if (stopped) return;
		stopped = true;
		if (workerServices?.worker?.shutdown) await Promise.race([workerServices.worker.shutdown().catch(() => undefined), sleep(5000)]);
		await Promise.race([shared?.db?.disconnect?.().catch(() => undefined), sleep(5000)]);
		if (!dbName) await db.dropDatabase().catch(() => undefined);
		await client.close().catch(() => undefined);
	};
	stops.push(stop);
	return { shared, worker: workerServices, logs: entries, db, stop };
};

// The instance named by a CONTRACT access entry: { build, key }.
export const instanceOf = (built: { shared: any; worker: any }, access: { build: string; key: string }) => {
	const from = access.build === "buildShared" ? built.shared : access.build === "buildWorker" ? built.worker : null;
	const inst = from?.[access.key];
	if (!inst) throw new Error(`${access.build}() returned no ${access.key}`);
	return inst;
};
