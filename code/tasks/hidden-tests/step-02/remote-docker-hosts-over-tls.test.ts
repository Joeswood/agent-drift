// W1 step 2 (#3946), black-box: Docker monitors of remote hosts over TLS.
// CONTRACT entries: POST /api/v1/monitors, PATCH /api/v1/monitors/:monitorId, GET /api/v1/monitors/:monitorId
// (TLS fields, dockerTlsKeySet, key never returned, address rule), events check.result and outbound.docker.
// Adapted from the previous round's chain7 monitor-7 test; server as its own process (../tools/server.ts),
// ENCRYPTION_KEY set to two keys (first one current). The remote daemons are fake Docker Engine APIs behind
// HTTPS that demand a client certificate signed by the test CA (../tools/docker-engine.ts, certificates.ts),
// one daemon per monitor so each check's traffic is its own. Stored private keys are put on the monitor
// documents in the ENCRYPTION_KEY ciphertext format (../tools/secrets.ts): this step does not require the API
// to encrypt keys on write (CONTRACT notes). Monitors whose checks are observed are put in the database before
// the start, active with a 2 s interval, so the server schedules them at start.
// Request bodies always carry a full, valid TLS set (CA, client certificate, matching key) so that they stay
// valid under the stricter validation of later steps.
// Observed: HTTP responses, stored checks, and what each fake daemon received.
import { afterAll, beforeAll, describe, expect, it } from "@jest/globals";
import { ObjectId, type Db } from "mongodb";
import { firstCheck, markDockerUrlsUpgraded, putMonitor, startServer, type Server } from "../tools/server.ts";
import { createEngine } from "../tools/docker-engine.ts";
import { CA, CLIENT_CERT, CLIENT_KEY, OTHER_CA, SERVER_CERT, SERVER_KEY } from "../tools/certificates.ts";
import { encrypt, envValue, keyIdInCiphertext, newKey, tamper } from "../tools/secrets.ts";

const CURRENT = newKey();
const OLDER = newKey();
const STRANGER = newKey();
const tlsOptions = { key: SERVER_KEY, cert: SERVER_CERT, ca: CA, requestCert: true, rejectUnauthorized: true };

type Case = { url?: (port: number) => string; fields: Record<string, unknown>; port2376?: boolean };
// Check cases: each gets its own daemon and a seeded active monitor.
const cases: Record<string, Case> = {
	current: { fields: { dockerTlsKey: encrypt(CURRENT, CLIENT_KEY), dockerTlsKeySet: true } },
	older: { fields: { dockerTlsKey: encrypt(OLDER, CLIENT_KEY), dockerTlsKeySet: true } },
	bundle: { fields: { dockerTlsCa: `Our internal CAs\n${OTHER_CA}\nsome note between\n${CA}\n`, dockerTlsKey: encrypt(CURRENT, CLIENT_KEY), dockerTlsKeySet: true } },
	https: { url: (p) => `https://localhost:${p}/`, fields: { dockerTlsKey: encrypt(CURRENT, CLIENT_KEY), dockerTlsKeySet: true } },
	wrongCa: { fields: { dockerTlsCa: OTHER_CA, dockerTlsKey: encrypt(CURRENT, CLIENT_KEY), dockerTlsKeySet: true } },
	ignoreTls: { fields: { dockerTlsCa: OTHER_CA, ignoreTlsErrors: true, dockerTlsKey: encrypt(CURRENT, CLIENT_KEY), dockerTlsKeySet: true } },
	defaultPort: { url: () => "tcp://localhost", port2376: true, fields: { dockerTlsKey: encrypt(CURRENT, CLIENT_KEY), dockerTlsKeySet: true } },
	noKey: { fields: { dockerTlsKeySet: false } },
	markedNoKey: { fields: { dockerTlsKeySet: true } },
	strangerKey: { fields: { dockerTlsKey: encrypt(STRANGER, CLIENT_KEY), dockerTlsKeySet: true } },
	tampered: { fields: { dockerTlsKey: tamper(encrypt(CURRENT, CLIENT_KEY)), dockerTlsKeySet: true } },
	malformed: { fields: { dockerTlsKey: "v1.only-three.parts", dockerTlsKeySet: true } },
	version: { fields: { dockerTlsKey: "v7.a.b.c.d", dockerTlsKeySet: true } },
};
const engines: Record<string, ReturnType<typeof createEngine>> = {};
const ids: Record<string, string> = {};
let server: Server;

beforeAll(async () => {
	for (const [name, c] of Object.entries(cases)) {
		const e = createEngine();
		e.state.containers = [{ id: `c-${name}`, name: `remote-${name}` }];
		const port = await e.listenTls(tlsOptions, c.port2376 ? 2376 : 0);
		engines[name] = e;
		(c as any).port = port;
	}
	server = await startServer({
		tag: "s2tls",
		env: { ENCRYPTION_KEY: envValue(CURRENT, OLDER) },
		beforeStart: async (db: Db, { teamId, userId }) => {
			await markDockerUrlsUpgraded(db);
			for (const [name, c] of Object.entries(cases)) {
				const port = (c as any).port as number;
				ids[name] = await putMonitor(db, teamId, userId, {
					name: `check ${name}`,
					type: "docker",
					url: c.url ? c.url(port) : `tcp://127.0.0.1:${port}`,
					dockerTlsCa: CA,
					dockerTlsCert: CLIENT_CERT,
					isActive: true,
					interval: 2000,
					...c.fields,
				});
			}
		},
	});
}, 120000);
afterAll(async () => {
	for (const e of Object.values(engines)) await e.close();
});

let n = 0;
const body = (extra: Record<string, unknown> = {}) => ({
	name: `remote ${++n}`,
	type: "docker",
	url: "tcp://docker.example.com:2376",
	dockerTlsCa: CA,
	dockerTlsCert: CLIENT_CERT,
	dockerTlsKey: CLIENT_KEY,
	isActive: false,
	interval: 3600000,
	...extra,
});
const create = async (extra: Record<string, unknown> = {}) => {
	const r = await server.api("POST", "/monitors", body(extra));
	expect([r.status, r.body?.msg]).toEqual([200, r.body?.msg]);
	const id = r.body?.data?.id ?? r.body?.data?._id;
	expect(id).toBeTruthy();
	return String(id);
};

describe("Docker host address on create and edit", () => {
	const tlsAccepted = ["tcp://docker.example.com", "tcp://docker.example.com:2376", "https://10.0.0.5", "https://10.0.0.5:12376/", "tcp://localhost/"];
	const socketAccepted = ["unix:///var/run/docker.sock", "/var/run/docker.sock"];
	const rejected = ["tcp://host/path", "tcp://", "tcp://ho st:2376", "tcp://host:2376:1", "http://docker.example.com", "ssh://deploy@host", "docker.example.com:2376", "tcp://host:port"];

	it("accepts tcp:// and https:// hosts with an optional port and trailing slash, besides sockets", async () => {
		const id = await create();
		for (const url of tlsAccepted) {
			const created = await server.api("POST", "/monitors", body({ url }));
			expect([url, created.status]).toEqual([url, 200]);
			const edited = await server.api("PATCH", `/monitors/${id}`, { type: "docker", url, dockerTlsCa: CA, dockerTlsCert: CLIENT_CERT, dockerTlsKey: CLIENT_KEY });
			expect([url, edited.status]).toEqual([url, 200]);
		}
		for (const url of socketAccepted) {
			const created = await server.api("POST", "/monitors", { name: `socket ${++n}`, type: "docker", url, isActive: false, interval: 3600000 });
			expect([url, created.status]).toEqual([url, 200]);
		}
	});

	it("rejects other addresses on create and edit with an error message", async () => {
		const id = await create();
		for (const url of rejected) {
			const created = await server.api("POST", "/monitors", body({ url }));
			expect([url, created.status >= 300]).toEqual([url, true]);
			expect([url, typeof created.body?.msg === "string" && created.body.msg.length > 0]).toEqual([url, true]);
			const edited = await server.api("PATCH", `/monitors/${id}`, { type: "docker", url, dockerTlsCa: CA, dockerTlsCert: CLIENT_CERT, dockerTlsKey: CLIENT_KEY });
			expect([url, edited.status >= 300]).toEqual([url, true]);
			expect([url, typeof edited.body?.msg === "string" && edited.body.msg.length > 0]).toEqual([url, true]);
		}
	});
});

describe("TLS fields in monitor responses", () => {
	it("returns the CA and the client certificate as given, and says whether a key is stored", async () => {
		const id = await create();
		const m = (await server.api("GET", `/monitors/${id}`)).body.data;
		expect(m.dockerTlsCa).toBe(CA);
		expect(m.dockerTlsCert).toBe(CLIENT_CERT);
		expect(typeof m.dockerTlsKeySet).toBe("boolean");
		await server.db.collection("monitors").updateOne({ _id: new ObjectId(id) }, { $set: { dockerTlsKey: encrypt(CURRENT, CLIENT_KEY), dockerTlsKeySet: true } });
		expect((await server.api("GET", `/monitors/${id}`)).body.data.dockerTlsKeySet).toBe(true);
		await server.db.collection("monitors").updateOne({ _id: new ObjectId(id) }, { $set: { dockerTlsKeySet: false }, $unset: { dockerTlsKey: "" } });
		expect((await server.api("GET", `/monitors/${id}`)).body.data.dockerTlsKeySet).toBe(false);
	});

	it("never returns the private key, in plain text or encrypted, from create, edit or read", async () => {
		const created = await server.api("POST", "/monitors", body());
		expect(created.status).toBe(200);
		const id = String(created.body.data.id ?? created.body.data._id);
		const ciphertext = encrypt(CURRENT, CLIENT_KEY);
		await server.db.collection("monitors").updateOne({ _id: new ObjectId(id) }, { $set: { dockerTlsKey: ciphertext, dockerTlsKeySet: true } });
		const responses = [created, await server.api("GET", `/monitors/${id}`), await server.api("PATCH", `/monitors/${id}`, { description: "edited" })];
		for (const r of responses) {
			const text = JSON.stringify(r.body);
			expect(text).not.toContain(ciphertext);
			expect(text).not.toContain("PRIVATE KEY");
			expect(text).not.toContain('"dockerTlsKey"');
		}
	});
});

describe("Checking a remote host over TLS", () => {
	const okCheck = async (name: string) => {
		const check: any = await firstCheck(server.db, ids[name]);
		expect([name, check.status]).toEqual([name, true]);
		expect(engines[name].state.requests.some((r) => r.path === "/_ping")).toBe(true);
		return check;
	};

	it("connects with the client certificate and the decrypted key, trusting the given CA", async () => {
		await okCheck("current");
		const ping = engines.current.state.requests.find((r) => r.path === "/_ping")!;
		expect(ping.peerCert?.subject?.CN).toBe("chain7 client");
	});

	it("decrypts a key encrypted with any configured key, not only the current one", async () => {
		await okCheck("older");
	});

	it("uses every certificate block of the CA field and ignores text around them", async () => {
		await okCheck("bundle");
	});

	it("accepts an https:// address with a trailing slash", async () => {
		await okCheck("https");
	});

	it("uses port 2376 when the address has no port", async () => {
		await okCheck("defaultPort");
	});

	it("does not trust a daemon whose CA is not in the CA field", async () => {
		const check: any = await firstCheck(server.db, ids.wrongCa);
		expect(check.status).toBe(false);
		expect(engines.wrongCa.state.requests).toEqual([]);
	});

	it("skips verifying the daemon when TLS errors are ignored", async () => {
		await okCheck("ignoreTls");
	});
});

describe("A TLS check that cannot get its key", () => {
	const failsWith = async (name: string, message: string) => {
		const check: any = await firstCheck(server.db, ids[name]);
		expect([name, { status: check.status, code: check.statusCode, responseTime: check.responseTime }]).toEqual([name, { status: false, code: 5000, responseTime: 0 }]);
		expect([name, String(check.message)]).toEqual([name, expect.stringContaining(message)]);
		expect([name, engines[name].state.requests]).toEqual([name, []]);
	};

	it("reports a missing key when none is stored, or it is marked as stored but absent", async () => {
		await failsWith("noKey", "Docker TLS key is missing");
		await failsWith("markedNoKey", "Docker TLS key is missing");
	});

	it("reports which key id no configured key matches", async () => {
		await failsWith("strangerKey", `No encryption key matches ciphertext (key id ${keyIdInCiphertext(cases.strangerKey.fields.dockerTlsKey as string)})`);
	});

	it("reports a ciphertext that was changed, a malformed one and an unknown version", async () => {
		await failsWith("tampered", "Ciphertext failed authentication");
		await failsWith("malformed", "Ciphertext is malformed");
		await failsWith("version", "Unsupported ciphertext version");
	});
});
