// W1 step 1 (#3938), black-box: the ENCRYPTION_KEY environment variable at server start.
// CONTRACT entries: env ENCRYPTION_KEY (format, errors), events log.info, validateEnv (via process start).
// The server is started as its own process (../tools/server.ts); observed: whether it serves or exits,
// and its console log.
import { describe, expect, it } from "@jest/globals";
import { startServer } from "../tools/server.ts";
import { envValue, keyIdOf, newKey } from "../tools/secrets.ts";

describe("ENCRYPTION_KEY at server start", () => {
	it("with two valid keys, starts and logs the key count and the current (first) key id", async () => {
		const first = newKey();
		const second = newKey();
		const server = await startServer({ tag: "s1keys", env: { ENCRYPTION_KEY: envValue(first, second) } });
		const line = server.logs().find((l) => l.message.startsWith("Encryption configured with"));
		expect(line?.level).toBe("info");
		expect(line?.message).toContain(`Encryption configured with 2 key(s); current key id ${keyIdOf(first)}`);
		await server.stop();
	}, 120000);

	it("without ENCRYPTION_KEY, starts and logs that encrypted fields are unavailable", async () => {
		const server = await startServer({ tag: "s1nokey", env: { ENCRYPTION_KEY: undefined } });
		const line = server.logs().find((l) => l.message.includes("ENCRYPTION_KEY not set; encrypted fields are unavailable"));
		expect(line?.level).toBe("info");
		await server.stop();
	}, 120000);

	it("refuses to start when an entry is not 32 bytes of padded standard base64, naming ENCRYPTION_KEY", async () => {
		const good = newKey().toString("base64");
		const bad = [
			`${good},${newKey().subarray(0, 16).toString("base64")}`, // 16 bytes
			`${good},${newKey().toString("base64").replace(/=$/, "")}`, // unpadded
			`${good},${newKey().toString("base64url")}`, // base64url alphabet / unpadded
		];
		for (const value of bad) {
			const server = await startServer({ tag: "s1bad", env: { ENCRYPTION_KEY: value }, expectExit: true, timeoutMs: 60000 });
			expect([value, server.exited()]).toEqual([value, true]);
			expect(server.exitCode()).not.toBe(0);
			expect(server.text()).toContain("ENCRYPTION_KEY");
			await server.stop();
		}
	}, 240000);

	it("refuses to start when an entry repeats an earlier one, naming ENCRYPTION_KEY", async () => {
		const k = newKey();
		const server = await startServer({ tag: "s1dup", env: { ENCRYPTION_KEY: envValue(k, newKey(), k) }, expectExit: true, timeoutMs: 60000 });
		expect(server.exited()).toBe(true);
		expect(server.exitCode()).not.toBe(0);
		expect(server.text()).toContain("ENCRYPTION_KEY");
		await server.stop();
	}, 120000);
});
