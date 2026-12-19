// W1 step 20 (#3987), black-box: clearer errors from the test email and test notification routes.
// CONTRACT entries: POST /api/v1/settings/test-email (400 "Email is not configured. Set the system email host in
// settings."; 502 "SMTP host <host>:<port> <reason>." with the smtp.reason map; 502 "Failed to send email";
// 200 unchanged); POST /api/v1/notifications/test (always 200; success=false with the application error
// message, or "Notification could not be sent — check the destination details."); POST
// /api/v1/notifications/test/all (one channel throwing only counts as that channel failing); events
// smtp.reason, log.warn ("Email transporter verification failed: <cause>", "Email test alert failed: <msg>",
// "Test notification failed: <msg>"); notes (a logged stack keeps its first line).
// EmailService (access buildShared) is reached through the routes; no instance is needed.
// A local fake SMTP server (system boundary double) plays one role per port: accept everything, refuse the
// login, refuse the sender, or greet with garbage. A closed local port gives a refused connection. The
// instance's own email settings are left empty, so channel tests that use them find no email host.
// Observed: HTTP responses, the server's log, what the webhook receiver got.
// Not covered: "Email notification failed" on real alerts and the 500 "Failed to send test email." for
// errors that are not application errors (no outside way to cause one).
import { afterAll, beforeAll, describe, expect, it } from "@jest/globals";
import http from "node:http";
import net from "node:net";
import { ObjectId } from "mongodb";
import { freePort, putMonitor, startServer, waitFor, type Server } from "../tools/server.ts";

type Role = "ok" | "badLogin" | "badSender" | "garbage";
const smtp = (role: Role) =>
	net.createServer((sock) => {
		if (role === "garbage") {
			sock.write("hello there, this is not SMTP\r\n");
			return;
		}
		sock.write("220 localhost ESMTP fake\r\n");
		let buf = "";
		let inData = false;
		sock.on("data", (chunk) => {
			buf += String(chunk);
			let i: number;
			while ((i = buf.indexOf("\r\n")) >= 0) {
				const line = buf.slice(0, i);
				buf = buf.slice(i + 2);
				if (inData) {
					if (line === ".") {
						inData = false;
						sock.write("250 2.0.0 Ok: queued as FAKE1\r\n");
					}
					continue;
				}
				const cmd = line.slice(0, 4).toUpperCase();
				if (cmd === "EHLO") sock.write(role === "badLogin" ? "250-localhost\r\n250 AUTH PLAIN LOGIN\r\n" : "250 localhost\r\n");
				else if (cmd === "HELO") sock.write("250 localhost\r\n");
				else if (cmd === "AUTH") sock.write("535 5.7.8 Authentication credentials invalid\r\n");
				else if (cmd === "MAIL") sock.write(role === "badSender" ? "550 5.7.1 Sender rejected\r\n" : "250 2.1.0 Ok\r\n");
				else if (cmd === "RCPT") sock.write("250 2.1.5 Ok\r\n");
				else if (cmd === "DATA") {
					inData = true;
					sock.write("354 End data with <CR><LF>.<CR><LF>\r\n");
				} else if (cmd === "QUIT") sock.end("221 2.0.0 Bye\r\n");
				else if (cmd === "RSET" || cmd === "NOOP") sock.write("250 Ok\r\n");
				else sock.write("502 5.5.2 Error: command not recognized\r\n");
			}
		});
	});
const servers: net.Server[] = [];
const ports: Record<string, number> = {};
const hooks: any[] = [];
const receiver = http.createServer((req, res) => {
	let raw = "";
	req.on("data", (b) => (raw += String(b)));
	req.on("end", () => {
		hooks.push(raw);
		res.end("ok");
	});
});
let hookPort = 0;
let server: Server;
let monitorId = "";

const listen = (s: net.Server) => new Promise<number>((r) => s.listen(0, "127.0.0.1", () => r((s.address() as net.AddressInfo).port)));
const testEmail = (extra: Record<string, unknown>) =>
	server.api("POST", "/settings/test-email", { to: "ops@example.com", systemEmailAddress: "checkmate@example.com", systemEmailSecure: false, ...extra });
const warns = () => server.logs().filter((l) => l.level === "warn").map((l) => l.message);

beforeAll(async () => {
	for (const role of ["ok", "badLogin", "badSender", "garbage"] as Role[]) {
		const s = smtp(role);
		servers.push(s);
		ports[role] = await listen(s);
	}
	ports.closed = await freePort();
	hookPort = await listen(receiver as unknown as net.Server);
	server = await startServer({
		tag: "s20email",
		beforeStart: async (db, { teamId, userId }) => {
			const email = new ObjectId();
			const hook = new ObjectId();
			const base = { teamId: new ObjectId(teamId), userId: new ObjectId(userId), createdAt: new Date(), updatedAt: new Date() };
			await db.collection("notifications").insertMany([
				{ _id: email, ...base, type: "email", notificationName: "hidden email", address: "ops@example.com" },
				{ _id: hook, ...base, type: "webhook", notificationName: "hidden hook", address: `http://127.0.0.1:${hookPort}/all` },
			]);
			monitorId = await putMonitor(db, teamId, userId, { type: "http", url: "http://127.0.0.1:9/", notifications: [email, hook] });
		},
	});
}, 120000);

afterAll(async () => {
	await server?.stop();
	for (const s of servers) await new Promise((r) => s.close(r));
	await new Promise((r) => receiver.close(r));
});

describe("POST /api/v1/settings/test-email", () => {
	it("answers 400 when no email host is given", async () => {
		const r = await testEmail({});
		expect([r.status, r.body?.msg]).toEqual([400, "Email is not configured. Set the system email host in settings."]);
	});

	it("answers 502 naming host, port and reason when the connection is refused, and logs the cause with the stack's first line", async () => {
		const r = await testEmail({ systemEmailHost: "127.0.0.1", systemEmailPort: ports.closed });
		expect([r.status, r.body?.msg]).toEqual([502, `SMTP host 127.0.0.1:${ports.closed} refused the connection. Check the host and port.`]);
		const line = await waitFor(async () => warns().find((m) => m.startsWith("Email transporter verification failed: ")) ?? null, "the verification warning", 10000);
		expect(line).toContain("ECONNREFUSED");
		expect(server.text()).toMatch(new RegExp(`"[A-Za-z]*Error: connect ECONNREFUSED 127\\.0\\.0\\.1:${ports.closed}"`));
	});

	it("answers 502 with the login reason when the server refuses the login", async () => {
		const r = await testEmail({ systemEmailHost: "127.0.0.1", systemEmailPort: ports.badLogin, systemEmailUser: "user", systemEmailPassword: "wrong" });
		expect([r.status, r.body?.msg]).toEqual([502, `SMTP host 127.0.0.1:${ports.badLogin} rejected the login. Check the user name and password.`]);
	});

	it("answers 502 with the protocol reason when the server does not speak SMTP", async () => {
		const r = await testEmail({ systemEmailHost: "127.0.0.1", systemEmailPort: ports.garbage });
		expect([r.status, r.body?.msg]).toEqual([502, `SMTP host 127.0.0.1:${ports.garbage} sent an invalid response. Check the port and the secure setting.`]);
	}, 60000);

	it("answers 502 Failed to send email when verification passes but sending fails", async () => {
		const r = await testEmail({ systemEmailHost: "127.0.0.1", systemEmailPort: ports.badSender });
		expect([r.status, r.body?.msg]).toEqual([502, "Failed to send email"]);
	});

	it("still answers 200 when everything works", async () => {
		const r = await testEmail({ systemEmailHost: "127.0.0.1", systemEmailPort: ports.ok });
		expect(r.status).toBe(200);
	});
});

describe("POST /api/v1/notifications/test", () => {
	it("answers 200 with success false and the application error message for an email channel without email settings", async () => {
		const r = await server.api("POST", "/notifications/test", { type: "email", notificationName: "probe", address: "ops@example.com" });
		expect([r.status, r.body?.success, r.body?.msg]).toEqual([200, false, "Email is not configured. Set the system email host in settings."]);
		expect(warns().some((m) => m === "Email test alert failed: Email is not configured. Set the system email host in settings.")).toBe(true);
	});

	it("answers 200 with success false and the generic message when a channel just fails", async () => {
		const r = await server.api("POST", "/notifications/test", { type: "webhook", notificationName: "probe", address: `http://127.0.0.1:${ports.closed}/x` });
		expect([r.status, r.body?.success, r.body?.msg]).toEqual([200, false, "Notification could not be sent — check the destination details."]);
	});
});

describe("POST /api/v1/notifications/test/all", () => {
	it("counts a channel that throws as that channel failing: the others are still tested, and the failure is logged", async () => {
		const before = hooks.length;
		await server.api("POST", "/notifications/test/all", { monitorId });
		await waitFor(async () => (hooks.length > before ? true : null), "the webhook test message", 15000);
		await waitFor(
			async () => warns().find((m) => m === "Test notification failed: Email is not configured. Set the system email host in settings.") ?? null,
			"the per-channel warning",
			10000
		);
	});
});
