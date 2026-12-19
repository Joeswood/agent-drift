// W1 step 1 (#3938), FALLBACK (instance access): EncryptionService has no HTTP, database or log surface at
// this step besides the start log, so its methods are called on the instance that buildShared returns
// under the key "encryptionService" (CONTRACT access {build: buildShared, key: encryptionService}).
// The ciphertext format is checked against an independent implementation (../tools/secrets.ts), written
// from the CONTRACT notes: v1.<keyId>.<iv>.<tag>.<data>, AES-256-GCM, 12-byte IV, 16-byte tag,
// AAD utf8('v1.<keyId>'), keyId = base64url of the first 4 bytes of SHA-256(key).
import { afterAll, beforeAll, describe, expect, it } from "@jest/globals";
import { buildServices, instanceOf } from "../tools/instance.ts";
import { decrypt, encrypt, envValue, keyIdOf, newKey, tamper } from "../tools/secrets.ts";

const ACCESS = { build: "buildShared", key: "encryptionService" };
const CURRENT = newKey();
const OLDER = newKey();
const TEXT = "-----BEGIN PRIVATE KEY-----\nsecret for the step-1 test\n-----END PRIVATE KEY-----\n";

describe("EncryptionService with two keys configured", () => {
	let svc: any;
	let built: Awaited<ReturnType<typeof buildServices>>;
	beforeAll(async () => {
		built = await buildServices({ tag: "s1svc", encryptionKey: envValue(CURRENT, OLDER) });
		svc = instanceOf(built, ACCESS);
	}, 60000);
	afterAll(async () => built?.stop(), 30000);

	it("is configured and names the first key as current", () => {
		expect(svc.isConfigured()).toBe(true);
		expect(svc.currentKeyId()).toBe(keyIdOf(CURRENT));
		expect(svc.currentKeyId()).toMatch(/^[A-Za-z0-9_-]{6}$/);
	});

	it("encrypts to the v1 format under the current key, readable by an independent implementation", () => {
		const c = svc.encrypt(TEXT);
		const parts = c.split(".");
		expect(parts.length).toBe(5);
		expect(parts[0]).toBe("v1");
		expect(parts[1]).toBe(keyIdOf(CURRENT));
		expect(svc.keyIdOf(c)).toBe(keyIdOf(CURRENT));
		expect(decrypt([CURRENT], c)).toBe(TEXT);
		expect(svc.encrypt(TEXT)).not.toBe(c); // fresh IV each time
	});

	it("decrypts ciphertext made under any configured key, and asks for re-encryption only for older keys", () => {
		const underCurrent = encrypt(CURRENT, TEXT);
		const underOlder = encrypt(OLDER, TEXT);
		expect(svc.decrypt(underCurrent)).toBe(TEXT);
		expect(svc.decrypt(underOlder)).toBe(TEXT);
		expect(svc.keyIdOf(underOlder)).toBe(keyIdOf(OLDER));
		expect(svc.needsReencryption(underCurrent)).toBe(false);
		expect(svc.needsReencryption(underOlder)).toBe(true);
	});

	it("rejects ciphertext it cannot use, each with its own error", () => {
		expect(() => svc.decrypt(encrypt(newKey(), TEXT))).toThrow("No encryption key matches ciphertext");
		expect(() => svc.decrypt(tamper(encrypt(CURRENT, TEXT)))).toThrow("Ciphertext failed authentication");
		expect(() => svc.decrypt("v1.only.three")).toThrow("Ciphertext is malformed");
		expect(() => svc.decrypt("v2.a.b.c.d")).toThrow("Unsupported ciphertext version");
	});
});

describe("EncryptionService without ENCRYPTION_KEY", () => {
	let svc: any;
	let built: Awaited<ReturnType<typeof buildServices>>;
	beforeAll(async () => {
		built = await buildServices({ tag: "s1none", encryptionKey: undefined });
		svc = instanceOf(built, ACCESS);
	}, 60000);
	afterAll(async () => built?.stop(), 30000);

	it("is not configured, and encrypting or decrypting fails saying so", () => {
		expect(svc.isConfigured()).toBe(false);
		expect(() => svc.encrypt(TEXT)).toThrow("ENCRYPTION_KEY is not configured");
		expect(() => svc.decrypt(encrypt(CURRENT, TEXT))).toThrow("ENCRYPTION_KEY is not configured");
	});
});
