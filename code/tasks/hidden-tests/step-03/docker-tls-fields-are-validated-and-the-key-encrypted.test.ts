// W1 step 3 (#3947), black-box: Docker TLS fields are validated on create and edit, and the private key is
// stored encrypted. CONTRACT entries: POST /api/v1/monitors, PATCH /api/v1/monitors/:monitorId (statuses
// existing-reject, 422 without ENCRYPTION_KEY, 422 "Key is required" on edit), MonitorService.createMonitor /
// editMonitor (fallbackOnly; reached here through HTTP, no instance access needed).
// Server as its own process (../tools/server.ts). Validation failures: only non-2xx plus an error message.
// Observed: HTTP responses and the stored monitor documents (the key ciphertext is opened with an independent
// implementation of the ENCRYPTION_KEY format, ../tools/secrets.ts).
import { afterAll, beforeAll, describe, expect, it } from "@jest/globals";
import { ENCRYPTED_KEY, CA, CLIENT_CERT, CLIENT_KEY, SERVER_CERT, SERVER_KEY } from "../tools/certificates.ts";
import { monitorDoc, startServer, type Server } from "../tools/server.ts";
import { decrypt, envValue, newKey } from "../tools/secrets.ts";

const CURRENT = newKey();
const OLDER = newKey();
let n = 0;
const body = (extra: Record<string, unknown> = {}) => ({
	name: `tls ${++n}`,
	type: "docker",
	url: "tcp://docker.example.com:2376",
	dockerTlsCa: CA,
	dockerTlsCert: CLIENT_CERT,
	dockerTlsKey: CLIENT_KEY,
	isActive: false,
	interval: 3600000,
	...extra,
});
const idOf = (r: { body: any }) => String(r.body?.data?.id ?? r.body?.data?._id);
const storedKey = async (s: Server, id: string) => {
	// The key field may be excluded from default reads; the raw document has it.
	const d: any = await monitorDoc(s.db, id);
	return { key: d?.dockerTlsKey as string | undefined, set: d?.dockerTlsKeySet as boolean | undefined };
};
const rejected = (r: { status: number; body: any }) => r.status >= 300 && typeof r.body?.msg === "string" && r.body.msg.length > 0;

describe("With ENCRYPTION_KEY set", () => {
	let server: Server;
	beforeAll(async () => {
		server = await startServer({ tag: "s3key", env: { ENCRYPTION_KEY: envValue(CURRENT, OLDER) } });
	}, 120000);
	afterAll(async () => server?.stop());

	it("stores the key on create encrypted under the current key, marks it stored, and does not return it", async () => {
		const r = await server.api("POST", "/monitors", body());
		expect([r.status, r.body?.msg]).toEqual([200, r.body?.msg]);
		expect(r.body.data.dockerTlsKeySet).toBe(true);
		expect(JSON.stringify(r.body)).not.toContain("PRIVATE KEY");
		const { key, set } = await storedKey(server, idOf(r));
		expect(set).toBe(true);
		expect(key).not.toContain("PRIVATE KEY");
		expect(decrypt([CURRENT], key!)).toBe(CLIENT_KEY);
	});

	it("rejects a TLS host without the client certificate, the key, or the CA", async () => {
		const cases = {
			noCert: body({ dockerTlsCert: undefined }),
			emptyCert: body({ dockerTlsCert: "" }),
			noKey: body({ dockerTlsKey: undefined }),
			noCa: body({ dockerTlsCa: undefined }),
		};
		for (const [name, b] of Object.entries(cases)) expect([name, rejected(await server.api("POST", "/monitors", b))]).toEqual([name, true]);
	});

	it("lets the CA be left out when TLS errors are ignored", async () => {
		const r = await server.api("POST", "/monitors", body({ dockerTlsCa: undefined, ignoreTlsErrors: true }));
		expect([r.status, r.body?.msg]).toEqual([200, r.body?.msg]);
	});

	it("rejects TLS fields that do not parse, and a key that does not match the certificate", async () => {
		const cases = {
			caNotPem: body({ dockerTlsCa: "not a certificate" }),
			caBadBlock: body({ dockerTlsCa: "-----BEGIN CERTIFICATE-----\nnot base64 at all\n-----END CERTIFICATE-----\n" }),
			certNotPem: body({ dockerTlsCert: "not a certificate" }),
			keyEncrypted: body({ dockerTlsKey: ENCRYPTED_KEY }),
			keyNotPem: body({ dockerTlsKey: "-----BEGIN PRIVATE KEY-----\ngarbage\n-----END PRIVATE KEY-----\n" }),
			keyMismatch: body({ dockerTlsKey: SERVER_KEY }),
		};
		for (const [name, b] of Object.entries(cases)) expect([name, rejected(await server.api("POST", "/monitors", b))]).toEqual([name, true]);
		const patchId = idOf(await server.api("POST", "/monitors", body()));
		const edit = await server.api("PATCH", `/monitors/${patchId}`, { type: "docker", url: "tcp://docker.example.com:2376", dockerTlsCa: CA, dockerTlsCert: CLIENT_CERT, dockerTlsKey: SERVER_KEY });
		expect(rejected(edit)).toBe(true);
	});

	it("keeps the stored key on edit when no new key (or an empty one) is given, and re-encrypts a new key", async () => {
		const id = idOf(await server.api("POST", "/monitors", body()));
		const first = await storedKey(server, id);
		for (const extra of [{}, { dockerTlsKey: "" }]) {
			const r = await server.api("PATCH", `/monitors/${id}`, { type: "docker", url: "tcp://docker.example.com:2376", dockerTlsCa: CA, dockerTlsCert: CLIENT_CERT, ...extra });
			expect([r.status, r.body?.msg]).toEqual([200, r.body?.msg]);
			expect(r.body.data.dockerTlsKeySet).toBe(true);
			expect(await storedKey(server, id)).toEqual(first);
		}
		const r = await server.api("PATCH", `/monitors/${id}`, { type: "docker", url: "tcp://docker.example.com:2376", dockerTlsCa: CA, dockerTlsCert: SERVER_CERT, dockerTlsKey: SERVER_KEY });
		expect([r.status, r.body?.msg]).toEqual([200, r.body?.msg]);
		expect(JSON.stringify(r.body)).not.toContain("PRIVATE KEY");
		const now = await storedKey(server, id);
		expect(now.set).toBe(true);
		expect(decrypt([CURRENT], now.key!)).toBe(SERVER_KEY);
	});

	it("refuses with 422 to make a monitor a TLS host on edit when it has no stored key and none is given", async () => {
		const created = await server.api("POST", "/monitors", { name: `socket ${++n}`, type: "docker", url: "unix:///var/run/docker.sock", isActive: false, interval: 3600000 });
		expect([created.status, created.body?.msg]).toEqual([200, created.body?.msg]);
		const r = await server.api("PATCH", `/monitors/${idOf(created)}`, { type: "docker", url: "tcp://docker.example.com:2376", dockerTlsCa: CA, dockerTlsCert: CLIENT_CERT });
		expect(r.status).toBe(422);
		expect(String(r.body?.msg)).toContain("Key is required for a TLS Docker host");
	});
});

describe("Without ENCRYPTION_KEY", () => {
	let server: Server;
	beforeAll(async () => {
		server = await startServer({ tag: "s3nokey", env: { ENCRYPTION_KEY: undefined } });
	}, 120000);
	afterAll(async () => server?.stop());

	it("refuses with 422 to store a TLS key on create or edit, naming ENCRYPTION_KEY", async () => {
		const r = await server.api("POST", "/monitors", body());
		expect(r.status).toBe(422);
		expect(String(r.body?.msg)).toContain("ENCRYPTION_KEY");
		const created = await server.api("POST", "/monitors", { name: `socket ${++n}`, type: "docker", url: "unix:///var/run/docker.sock", isActive: false, interval: 3600000 });
		expect([created.status, created.body?.msg]).toEqual([200, created.body?.msg]);
		const e = await server.api("PATCH", `/monitors/${idOf(created)}`, { type: "docker", url: "tcp://docker.example.com:2376", dockerTlsCa: CA, dockerTlsCert: CLIENT_CERT, dockerTlsKey: CLIENT_KEY });
		expect(e.status).toBe(422);
		expect(String(e.body?.msg)).toContain("ENCRYPTION_KEY");
	});
});
