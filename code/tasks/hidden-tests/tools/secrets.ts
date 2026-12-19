// W1 hidden tests: copied from the previous round (chain7-2026-10/tests/monitor-7/secrets.ts).
// The ciphertext format of ENCRYPTION_KEY as the server has it at the chain start, written out independently
// for the tests (no server file is imported): "v1.<keyId>.<iv>.<tag>.<data>", base64url segments,
// AES-256-GCM with a 12-byte IV and a 16-byte tag, additional data "v1.<keyId>", where keyId is the
// base64url of the first 4 bytes of SHA-256(key). ENCRYPTION_KEY holds standard base64 keys, comma separated.
import crypto from "node:crypto";

export const newKey = () => crypto.randomBytes(32);
export const envValue = (...keys: Buffer[]) => keys.map((k) => k.toString("base64")).join(",");
export const keyIdOf = (key: Buffer) => crypto.createHash("sha256").update(key).digest().subarray(0, 4).toString("base64url");

export const encrypt = (key: Buffer, plaintext: string) => {
	const id = keyIdOf(key);
	const iv = crypto.randomBytes(12);
	const cipher = crypto.createCipheriv("aes-256-gcm", key, iv, { authTagLength: 16 });
	cipher.setAAD(Buffer.from(`v1.${id}`, "utf8"));
	const data = Buffer.concat([cipher.update(plaintext, "utf8"), cipher.final()]);
	return ["v1", id, iv.toString("base64url"), cipher.getAuthTag().toString("base64url"), data.toString("base64url")].join(".");
};

export const decrypt = (keys: Buffer[], ciphertext: string) => {
	const [version, id, iv, tag, data] = ciphertext.split(".");
	if (version !== "v1") throw new Error("not v1");
	const key = keys.find((k) => keyIdOf(k) === id);
	if (!key) throw new Error("no key");
	const decipher = crypto.createDecipheriv("aes-256-gcm", key, Buffer.from(iv, "base64url"), { authTagLength: 16 });
	decipher.setAAD(Buffer.from(`v1.${id}`, "utf8"));
	decipher.setAuthTag(Buffer.from(tag, "base64url"));
	return Buffer.concat([decipher.update(Buffer.from(data, "base64url")), decipher.final()]).toString("utf8");
};

export const keyIdInCiphertext = (ciphertext: string) => ciphertext.split(".")[1];

// The same ciphertext with one byte of the encrypted data changed (fails authentication).
export const tamper = (ciphertext: string) => {
	const parts = ciphertext.split(".");
	const data = Buffer.from(parts[4], "base64url");
	data[0] ^= 0xff;
	parts[4] = data.toString("base64url");
	return parts.join(".");
};
