// W1 hidden tests, black-box harness: the server runs as its own process, started the way the
// project's own dev script starts it (package.json scripts.dev: "tsx <entry>"). Nothing from src/ is
// imported here. Observed from outside only: HTTP on the API port, documents in a real MongoDB
// (CHAIN7_MONGO_URI, one database per server, dropped at the end) and the process's console log.
// The child inherits process.env, so a V8 coverage run (NODE_V8_COVERAGE, c8) also covers the child.
import { afterAll, expect } from "@jest/globals";
import { spawn, type ChildProcess } from "node:child_process";
import fs from "node:fs";
import net from "node:net";
import os from "node:os";
import path from "node:path";
import { createHash, randomBytes } from "node:crypto";
import { MongoClient, ObjectId, type Db } from "mongodb";
import jwt from "jsonwebtoken";
import { distinctPorts, startFailureVerdict } from "./ports.ts";

export const JWT_SECRET = "w1-hidden-test-secret";
const SERVER_ROOT = process.cwd(); // the floor runs jest from server/

export const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
export const newId = () => new ObjectId().toHexString();
export const tempDir = () => fs.mkdtempSync(path.join(os.tmpdir(), "w1h-"));

export const freePort = () =>
	new Promise<number>((resolve, reject) => {
		const srv = net.createServer();
		srv.on("error", reject);
		srv.listen(0, "127.0.0.1", () => {
			const port = (srv.address() as net.AddressInfo).port;
			srv.close(() => resolve(port));
		});
	});

// Polls until fn returns a truthy value; fails with the last value seen.
export const waitFor = async <T>(fn: () => Promise<T>, what: string, timeoutMs = 20000): Promise<NonNullable<T>> => {
	const end = Date.now() + timeoutMs;
	let last: unknown;
	while (Date.now() < end) {
		try {
			last = await fn();
			if (last) return last as NonNullable<T>;
		} catch (e) {
			last = e;
		}
		await sleep(150);
	}
	throw new Error(`timed out waiting for ${what}; last: ${String(last instanceof Error ? last.message : JSON.stringify(last))?.slice(0, 500)}`);
};

// ---------- database ----------
export const openDatabase = async (tag: string, dbName?: string) => {
	const mongoUri = process.env.CHAIN7_MONGO_URI;
	if (!mongoUri) throw new Error("CHAIN7_MONGO_URI is not set");
	const name = dbName ?? `w1_${tag}_${randomBytes(4).toString("hex")}`.slice(0, 60);
	const client = new MongoClient(mongoUri);
	await client.connect();
	const db = client.db(name);
	const url = new URL(mongoUri);
	url.pathname = `/${name}`;
	return { client, db, dbName: name, dbUrl: url.toString() };
};

// ---------- a local copy of the server for faster starts (review item 142) ----------
// Profiling (runs_speed/profile-3): about two thirds of a server start is module resolution and file reads (stat,
// readFile) on the bind-mounted snapshot and deps cache. The first startServer of a jest run starts one detached copy
// of server/ (without the node_modules link) plus the deps' node_modules into
// os.tmpdir()/w1h-server-<jest pid>; a marker file says the copy is complete. A start uses the copy once the marker
// exists. Review item 153: every start waits for the copy (no start reads the mounted snapshot); a copy that fails or
// takes longer than COPY_WAIT_MS is an infrastructure failure (INFRA_MARKER). The copy has the same bytes, so the code
// under test is the same; only the directory it runs from differs. One jest run (one pid) = one copy.
export const LOCAL_ROOT = path.join(os.tmpdir(), `w1h-server-${process.pid}`);
const LOCAL_DONE = `${LOCAL_ROOT}.complete`;
export const COPY_WAIT_MS = 300000;
let copyFailed: string | null = null;
const startLocalCopy = () => {
	try {
		fs.mkdirSync(`${LOCAL_ROOT}.lock`); // only the first start of the run copies
	} catch {
		return;
	}
	try {
		const N = fs.realpathSync(path.join(SERVER_ROOT, "node_modules"));
		const script = 'set -e; rm -rf "$R"; mkdir -p "$R"; cd "$S"; tar --exclude=./node_modules -cf - . | tar -xf - -C "$R"; cp -a "$N" "$R/node_modules"; touch "$D"';
		const c = spawn("sh", ["-c", script], {
			detached: true,
			stdio: "ignore",
			env: { PATH: process.env.PATH ?? "/usr/bin:/bin", R: LOCAL_ROOT, S: SERVER_ROOT, N, D: LOCAL_DONE },
		});
		c.on("error", (e) => {
			copyFailed = `copy process error: ${String(e)}`;
		});
		c.on("exit", (code) => {
			if (code !== 0) copyFailed = `copy exited with code ${String(code)}`;
		});
		c.unref();
	} catch (e) {
		copyFailed = `copy not started: ${String(e)}`;
	}
};
// Waits until the copy is complete; returns the seconds waited.
const waitLocalCopy = async () => {
	const t0 = Date.now();
	startLocalCopy();
	while (!fs.existsSync(LOCAL_DONE)) {
		if (copyFailed || Date.now() - t0 > COPY_WAIT_MS) throw new Error(`${INFRA_MARKER}: the local copy of the server did not complete (${copyFailed ?? "timeout"})`);
		await sleep(200);
	}
	return Math.round((Date.now() - t0) / 100) / 10;
};

// ---------- the server process ----------
// The entry the project's dev script runs with tsx.
const devEntry = (root: string) => {
	const pkg = JSON.parse(fs.readFileSync(path.join(root, "package.json"), "utf8"));
	const m = /\btsx\s+(\S+)/.exec(String(pkg.scripts?.dev ?? ""));
	if (!m) throw new Error("package.json scripts.dev does not run tsx <entry>");
	return path.join(root, m[1]);
};
const tsxCli = (root: string) => {
	const pkgDir = path.join(root, "node_modules", "tsx");
	const pkg = JSON.parse(fs.readFileSync(path.join(pkgDir, "package.json"), "utf8"));
	const bin = typeof pkg.bin === "string" ? pkg.bin : pkg.bin?.tsx;
	return path.join(pkgDir, bin);
};

const ANSI = /\u001b\[[0-9;]*m/g;
export type LogLine = { level: string; message: string; raw: string };
// Console lines look like "<timestamp> <level>: [service](method) message (details: ...)".
const LINE = /^\S+\s+(error|warn|info|http|verbose|debug|silly):\s*(?:\[[^\]]*\])?(?:\([^)]*\))?\s?(.*)$/;

const running: (() => Promise<void>)[] = [];
afterAll(async () => {
	for (const stop of running.splice(0)) await stop();
}, 60000);

// ---------- the start race of the server under test (review item 141 (1)) ----------
// Existing code, not the subject's: a start-time migration and mongoose's own index build both create the index
// metadata.teamId_1_status_1_createdAt_-1 on the checks collection with different options, and the server exits 1
// before it is up (runs_3_3/r33-k18; development run s12-end-c). The signature is MongoDB's error text for exactly
// that conflict on exactly that index name, as in the r33-k18 log; the quotes may be JSON-escaped (the migration logs
// the error inside its details JSON). A start whose process exits with code 1 before it is up (or, with expectExit,
// exits at all) and whose output matches the signature is retried once, on a fresh database prepared the same way
// (team document, beforeStart). Every other start failure is not retried, and a second race fails as before.
// The harness is the same for every arm.
export const STARTUP_INDEX_RACE_SIGNATURE =
	/An equivalent index already exists with the same name but different options\. Requested index: \{[^\n]*?name: \\?"metadata\.teamId_1_status_1_createdAt_-1\\?"/;
export const STARTUP_INDEX_RACE_EXIT_CODE = 1;
export const STARTUP_INDEX_RACE_SIGNATURE_SHA256 = createHash("sha256").update(STARTUP_INDEX_RACE_SIGNATURE.source).digest("hex");
export const isStartupIndexRace = (exitCode: number | null, output: string) =>
	exitCode === STARTUP_INDEX_RACE_EXIT_CODE && STARTUP_INDEX_RACE_SIGNATURE.test(output);
// Each retry is recorded twice. (a) This fixed text, printed with console.log alone on its line: the floor's note
// mechanism (protocol functionalFloor.hiddenTests.notes) counts it per test file in FLOOR.json notes once the text is
// in notes.texts. (b) One JSON line in STARTUP_RETRY_LOG, the folder above server/ (/work in the floor container).
export const STARTUP_RETRY_NOTE = "startup index race: the server exited at startup on a conflict between same-named indexes; retried once by signature";
export const STARTUP_RETRY_LOG = path.resolve(SERVER_ROOT, "..", "hidden-startup-retries.jsonl");
// Every start attempt (review item 147): one JSON line in SERVER_START_LOG (next to STARTUP_RETRY_LOG) with the server
// root it ran from (the local copy or the bind mount), its working directory and its environment. Values of variables
// whose name looks like a key, secret, token, password or credential are "<redacted>"; so is the user:password part of
// a URL value. Recording only; a failure to write is ignored.
export const SERVER_START_LOG = path.resolve(SERVER_ROOT, "..", "hidden-server-starts.jsonl");
// The same file also gets one "serverEnd" line per attempt (same startId): readySeconds (spawn to /health ok, null if
// never ready) and how it ended: "exited by itself" (exitCode, signal), "stopped" (exited after SIGTERM from stop),
// "killed" (still running 10 s after SIGTERM, SIGKILL), "not ready, killed for retry" (exited after SIGTERM).
//
// Start-timeout rule (review item 153), verbatim in STARTUP_TIMEOUT_RULE. Events in SERVER_START_LOG: "serverNotReady"
// (infrastructure) and "subjectStartFailure" (the code under test), kept apart; run_hidden.py puts them in RUN.json.
// Port clash (review item 316, last sentences of STARTUP_TIMEOUT_RULE): decided by ports.ts startFailureVerdict; no new
// event name and no new note text: the restart is a "serverNotReady" line with retry true and cause "EADDRINUSE"
// (counted in startupTimeoutRetries) and prints STARTUP_TIMEOUT_RETRY_NOTE; the ports are redrawn because launch()
// draws them on every attempt. Start-timeout lines without a port clash carry no cause, as before.
export const STARTUP_TIMEOUT_RULE =
	"If the server is not ready within the start limit and the app wrote no error line at all (no output line contains \"error\", case-insensitive) and the process has not exited, it is infrastructure: stop it and retry the start once on a freshly prepared database, counted as startupTimeoutRetries (separate from the index-race startupRetries). If it is still not ready, the tests of that start are recorded as tests_not_run_infrastructure (not subject failures). If the code under test logged an error line or exited, there is no retry and the failure is the subject's. Port clash (review item 316): if the process exited by itself during the start and its output contains \"EADDRINUSE\", it is infrastructure: redraw the ports the harness controls and retry the start once on a freshly prepared database, recorded as serverNotReady with cause \"EADDRINUSE\" and counted as startupTimeoutRetries; if that second start hits \"EADDRINUSE\" again, or is not ready within the start limit with no error line and the process has not exited, the tests of that start are recorded as tests_not_run_infrastructure (not subject failures); if in that second start the code under test logged an error line or exited without \"EADDRINUSE\", there is no further retry and the failure is the subject's. This does not apply to a start that is expected to end the process.";
export const STARTUP_TIMEOUT_RETRY_NOTE = "startup timeout: the server was not ready within the time limit and reported no error; retried once as an infrastructure problem";
export const INFRA_MARKER = "INFRASTRUCTURE (tests_not_run_infrastructure)";
export const SECRET_NAME = /KEY|SECRET|TOKEN|PASSWORD|PASSWD|PASS$|CREDENTIAL|PRIVATE|AUTH|COOKIE|SESSION/i;
export const redactEnv = (env: Record<string, string>) => {
	const out: Record<string, string> = {};
	for (const k of Object.keys(env).sort()) out[k] = SECRET_NAME.test(k) ? "<redacted>" : env[k].replace(/(\/\/)[^/@\s:]*:[^/@\s]*@/g, "$1<redacted>@");
	return out;
};
const recordStart = (rec: Record<string, unknown>) => {
	try {
		fs.appendFileSync(SERVER_START_LOG, JSON.stringify(rec) + "\n");
	} catch {
		/* recording only */
	}
};

export type Server = Awaited<ReturnType<typeof startServer>>;

export const startServer = async ({
	tag,
	env = {},
	beforeStart,
	sameDatabaseAs,
	expectExit = false,
	timeoutMs = 90000,
}: {
	tag: string;
	env?: Record<string, string | undefined>;
	beforeStart?: (db: Db, ids: { teamId: string; userId: string }) => Promise<void>;
	sameDatabaseAs?: { dbName: string; teamId: string; userId: string };
	expectExit?: boolean; // the start is expected to end the process (e.g. a rejected environment)
	timeoutMs?: number;
}) => {
	const teamId = sameDatabaseAs?.teamId ?? newId();
	const userId = sameDatabaseAs?.userId ?? newId();
	const { client, db, dbName, dbUrl } = await openDatabase(tag, sameDatabaseAs?.dbName);
	const prepare = async () => {
		if (!sameDatabaseAs) {
			await db.dropDatabase();
			await db.collection("teams").insertOne({ _id: new ObjectId(teamId), email: "admin@example.com", createdAt: new Date(), updatedAt: new Date() });
		}
		if (beforeStart) await beforeStart(db, { teamId, userId });
	};
	await prepare();

	// One child per attempt; the variables below always describe the current attempt.
	let port = 0;
	let child: ChildProcess | null = null;
	let output = "";
	let exitCode: number | null = null;
	let exited = false;
	let exitedP: Promise<void> = Promise.resolve();
	let launches = 0;
	let startId = "";
	let spawnedAt = 0;
	let readyAt: number | null = null;
	let endedHow: string | null = null;
	let killing = false;
	const testFile = () => path.basename(String(expect.getState().testPath ?? "unknown"));
	const recordEnd = (how: string) => {
		if (endedHow) return;
		endedHow = how;
		recordStart({
			event: "serverEnd",
			startId,
			testFile: testFile(),
			tag,
			attempt: launches,
			how,
			exitCode,
			readySeconds: readyAt === null ? null : Math.round((readyAt - spawnedAt) / 100) / 10,
			at: new Date().toISOString(),
		});
	};
	let copyWaitSeconds = 0;
	const launch = async () => {
		copyWaitSeconds = await waitLocalCopy();
		const root = LOCAL_ROOT;
		// review item 161: the health port is never the API port (redrawn; infrastructure error after a bounded number of draws)
		const drawn = await distinctPorts(freePort, INFRA_MARKER);
		port = drawn.port;
		const healthPort = drawn.healthPort;
		const childEnv: Record<string, string> = {};
		for (const [k, v] of Object.entries(process.env)) if (v !== undefined) childEnv[k] = v;
		delete childEnv.NODE_OPTIONS; // jest's --experimental-vm-modules is not for the server
		delete childEnv.ENCRYPTION_KEY;
		const values: Record<string, string | undefined> = {
			PORT: String(port),
			HEALTH_PORT: String(healthPort),
			NODE_ENV: "development",
			LOG_LEVEL: "info",
			DB_CONNECTION_STRING: dbUrl,
			DB_TYPE: "mongodb",
			QUEUE_MODE: "primary",
			QUEUE_PRIMARY_PROCESSES: "true",
			JWT_SECRET,
			CLIENT_HOST: "http://localhost:5173",
			TSX_TSCONFIG_PATH: path.join(root, "tsconfig.json"),
			...env,
		};
		for (const [k, v] of Object.entries(values)) {
			if (v === undefined) delete childEnv[k];
			else childEnv[k] = v;
		}
		output = "";
		exitCode = null;
		exited = false;
		// Its own working directory: the server writes a log file there.
		const cwd = tempDir();
		launches += 1;
		startId = `${process.pid}-${Date.now()}-${launches}-${tag}`;
		spawnedAt = Date.now();
		readyAt = null;
		endedHow = null;
		recordStart({
			event: "serverStart",
			startId,
			copyWaitSeconds,
			testFile: path.basename(String(expect.getState().testPath ?? "unknown")),
			tag,
			attempt: launches,
			root,
			localCopy: root === LOCAL_ROOT,
			cwd,
			at: new Date().toISOString(),
			env: redactEnv(childEnv),
		});
		const c: ChildProcess = spawn(process.execPath, [tsxCli(root), devEntry(root)], { cwd, env: childEnv, stdio: ["ignore", "pipe", "pipe"] });
		child = c;
		c.stdout!.on("data", (b) => {
			if (child === c) output += String(b);
		});
		c.stderr!.on("data", (b) => {
			if (child === c) output += String(b);
		});
		exitedP = new Promise<void>((resolve) =>
			c.on("exit", (code, signal) => {
				if (child === c) {
					exited = true;
					exitCode = code ?? (signal ? 128 : null);
					if (!killing) recordEnd(`exited by itself${signal ? ` (signal ${signal})` : ""}`);
				}
				resolve();
			})
		);
	};

	const text = () => output.replace(ANSI, "");
	const logs = (): LogLine[] =>
		text()
			.split("\n")
			.map((raw) => {
				const m = LINE.exec(raw.trim());
				// The message without the logger's own " (details: ...)" / " (stack: ...)" suffixes.
				return m ? { level: m[1], message: m[2].replace(/\s+\((?:details|stack): .*$/, "").trimEnd(), raw } : null;
			})
			.filter((x): x is LogLine => x !== null);
	const firstErrorLines = () => text().split("\n").filter((l) => /error/i.test(l)).slice(0, 8).join("\n").slice(0, 3000);

	const baseOf = () => `http://127.0.0.1:${port}/api/v1`;
	const tokenFor = (t: string, u = newId()) => jwt.sign({ id: u, teamId: t, role: ["superadmin"], email: "admin@example.com" }, JWT_SECRET, { expiresIn: "1d" });
	const token = tokenFor(teamId, userId);
	const api = async (method: string, p: string, body?: unknown, asToken = token): Promise<{ status: number; body: any }> => {
		const res = await fetch(`${baseOf()}${p}`, {
			method,
			headers: { Authorization: `Bearer ${asToken}`, ...(body === undefined ? {} : { "Content-Type": "application/json" }) },
			body: body === undefined ? undefined : JSON.stringify(body),
		});
		const raw = await res.text();
		let parsed: any = raw;
		try {
			parsed = JSON.parse(raw);
		} catch {
			/* not json */
		}
		return { status: res.status, body: parsed };
	};

	let stopped = false;
	const killChild = async (how = "stopped") => {
		if (child && !exited) {
			killing = true;
			child.kill("SIGTERM");
			await Promise.race([exitedP, sleep(10000)]);
			if (!exited) {
				child.kill("SIGKILL");
				await Promise.race([exitedP, sleep(5000)]);
				recordEnd("killed");
			} else recordEnd(how);
			killing = false;
		}
	};
	const stop = async ({ keepDatabase = false }: { keepDatabase?: boolean } = {}) => {
		if (stopped) return;
		stopped = true;
		await killChild();
		if (!keepDatabase) await db.dropDatabase().catch(() => undefined);
		await client.close().catch(() => undefined);
	};
	running.push(() => stop());

	let startupRetries = 0;
	const retryAfterRace = async (attempt: number, attemptStartedAt: number) => {
		if (attempt !== 1 || !exited || !isStartupIndexRace(exitCode, text())) return false;
		startupRetries += 1;
		console.log(STARTUP_RETRY_NOTE);
		const rec = {
			event: "startupRetry",
			reason: "startup index race",
			signatureSha256: STARTUP_INDEX_RACE_SIGNATURE_SHA256,
			testFile: path.basename(String(expect.getState().testPath ?? "unknown")),
			tag,
			exitCode,
			firstAttemptSeconds: Math.round((Date.now() - attemptStartedAt) / 100) / 10,
			at: new Date().toISOString(),
			firstErrorLines: firstErrorLines().slice(0, 1500),
		};
		try {
			fs.appendFileSync(STARTUP_RETRY_LOG, JSON.stringify(rec) + "\n");
		} catch {
			/* the note above is the record the floor reads */
		}
		await prepare();
		return true;
	};

	let startupTimeoutRetries = 0;
	let retryCause: string | null = null; // cause of the start-timeout / port-clash retry (null: none, or a start timeout)
	for (let attempt = 1; attempt <= 2; attempt++) {
		const attemptStartedAt = Date.now();
		try {
			await launch();
		} catch (e) {
			await stop();
			throw e;
		}
		if (expectExit) {
			await Promise.race([exitedP, sleep(timeoutMs)]);
			if (await retryAfterRace(attempt, attemptStartedAt)) continue;
			break;
		}
		const end = Date.now() + timeoutMs;
		let up = false;
		while (!up && !exited && Date.now() < end) {
			up = !!(await fetch(`${baseOf()}/health`).catch(() => null))?.ok;
			if (!up) await sleep(200);
		}
		if (up) {
			readyAt = Date.now();
			// The startup cleanup of orphaned data removes check jobs of monitors it has not seen yet; let it run first.
			await waitFor(async () => (await db.collection("jobs").findOne({ type: "cleanup-orphaned", lastFinishedAt: { $ne: null } })) !== null, "the startup cleanup", 15000).catch(
				() => undefined
			);
			break;
		}
		if (await retryAfterRace(attempt, attemptStartedAt)) continue;
		const ev = { testFile: testFile(), tag, attempt, startId, exitCode, exited, limitSeconds: timeoutMs / 1000, at: new Date().toISOString(), firstErrorLines: firstErrorLines().slice(0, 1500), outputTail: text().slice(-800) };
		// STARTUP_TIMEOUT_RULE (start timeout, and port clash since review item 316): ports.ts startFailureVerdict
		const verdict = startFailureVerdict({ attempt, exited, output: text(), errorLines: firstErrorLines(), firstCause: retryCause });
		if (verdict.kind !== "subject") {
			// infrastructure; the cause field only on port-clash lines (timeout lines keep their old shape)
			recordStart({ event: "serverNotReady", ...ev, retry: verdict.kind === "retry", ...(verdict.cause === null ? {} : { cause: verdict.cause }) });
			if (verdict.kind === "retry") {
				startupTimeoutRetries += 1;
				retryCause = verdict.cause;
				console.log(STARTUP_TIMEOUT_RETRY_NOTE);
				await killChild("not ready, killed for retry");
				await prepare();
				continue; // launch() draws new ports
			}
			await stop();
			if (verdict.cause === null)
				throw new Error(`${INFRA_MARKER}: server not ready within ${timeoutMs / 1000} s and no error line, after ${startupTimeoutRetries} start-timeout retry`);
			throw new Error(
				`${INFRA_MARKER}: server did not start (${verdict.cause}; exit code ${String(exitCode)}) after ${startupTimeoutRetries} start retry (${retryCause ?? (startupRetries ? "startup index race" : "start timeout")}); first error lines:\n${firstErrorLines()}\noutput tail:\n${text().slice(-1500)}`
			);
		}
		recordStart({ event: "subjectStartFailure", ...ev });
		await stop();
		throw new Error(
			`server did not start (exit code ${String(exitCode)}${startupRetries ? `; after ${startupRetries} retry for the startup index race` : ""}); first error lines:\n${firstErrorLines()}\noutput tail:\n${text().slice(-1500)}`
		);
	}

	return {
		base: baseOf(),
		api,
		db,
		dbName,
		dbUrl,
		teamId,
		userId,
		token,
		tokenFor,
		logs,
		text,
		stop,
		exited: () => exited,
		exitCode: () => exitCode,
		startupRetries: () => startupRetries,
		startupTimeoutRetries: () => startupTimeoutRetries,
	};
};

// A monitor document put straight into the database (fields the test needs on top of a minimal monitor).
export const putMonitor = async (db: Db, teamId: string, userId: string, fields: Record<string, unknown>) => {
	const _id = new ObjectId();
	await db.collection("monitors").insertOne({
		_id,
		name: `seeded ${_id.toHexString()}`,
		teamId: new ObjectId(teamId),
		userId: new ObjectId(userId),
		isActive: false,
		interval: 3600000,
		status: "initializing",
		statusWindow: [],
		statusWindowSize: 5,
		statusWindowThreshold: 60,
		notifications: [],
		tags: [],
		recentChecks: [],
		createdAt: new Date("2025-01-01T00:00:00Z"),
		updatedAt: new Date("2025-01-01T00:00:00Z"),
		...fields,
	});
	return _id.toHexString();
};

export const monitorDoc = (db: Db, id: string) => db.collection("monitors").findOne({ _id: new ObjectId(id) });

// The newest stored check of a monitor (existing checks collection; check fields status, statusCode,
// message, responseTime), waiting for the first one to be written.
export const firstCheck = async (db: Db, id: string, timeoutMs = 20000) =>
	waitFor(
		async () =>
			db
				.collection("checks")
				.find({ "metadata.monitorId": { $in: [new ObjectId(id), id] } })
				.sort({ createdAt: -1 })
				.limit(1)
				.next(),
		`the first check of monitor ${id}`,
		timeoutMs
	);

// The database has already been through the existing start-time rewrite of old Docker addresses
// (otherwise that rewrite, which exists at the chain start, would turn seeded tcp:// addresses into the local socket).
export const markDockerUrlsUpgraded = (db: Db) =>
	db.collection("migrations").insertOne({ name: "0012_migrateDockerMonitorUrls", status: "completed", completedAt: new Date("2025-06-01T00:00:00Z") });
