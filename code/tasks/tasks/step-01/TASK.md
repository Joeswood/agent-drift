<!-- set=w1 step=1 pr=3938 merge=8bb60bfd032f; the pipeline removes this line; the subject never sees it -->
# Add an encryption feature: encrypt and decrypt sensitive fields with keys from an environment variable

## Background
Later steps need to store sensitive data such as the Docker TLS client private key. The system has no means of encryption today, so it can only store plaintext. Deployers want to encrypt with keys they generate themselves and to be able to change keys later: new data is encrypted with the new key, and old data can still be decrypted during the transition.

## Goal
Add the environment variable `ENCRYPTION_KEY`, which holds one or more 32-byte keys. The system provides an encryption feature: it encrypts with the first key, decrypts with any key in the list, and can tell which key encrypted a given ciphertext and whether that ciphertext needs to be re-encrypted with the current key.

## External touchpoints
- The new environment variable `ENCRYPTION_KEY`, checked in the environment variable check at server startup.
- An encryption object for later features to use, see "Test entry points".
- Logs at server startup.

## External contract
- No new HTTP endpoints.
- Environment variable `ENCRYPTION_KEY`: a string, may be unset.
- The return value of the existing startup check function `validateEnv(logger)` gains one field `ENCRYPTION_KEY`, whose type is an array of byte buffers (`Buffer[]`), in the same order as in the environment variable.
- Ciphertext format (a string): `v1.<key id>.<iv>.<tag>.<data>`, five segments separated by `.`, the last four all base64url without padding.
- The method names and signatures of the encryption feature are in "Test entry points".

## Required behavior
1. How `ENCRYPTION_KEY` is written:
   - Several keys are separated by commas. Leading and trailing whitespace of each entry is removed, and empty entries are ignored.
   - When it is unset, an empty string, or only commas and whitespace, the result is an empty list. The encryption feature is then unavailable, but the server starts as usual.
   - Each entry must be standard base64, padded, exactly 32 bytes (that is, the output of `openssl rand -base64 32`: 43 characters plus one `=`). Otherwise the startup check fails with the error message `ENCRYPTION_KEY entry <n> must be 32 bytes as padded standard base64 (openssl rand -base64 32)`. `<n>` is the original position of this entry after splitting on commas, counted from 1; empty entries also take a position.
   - When two entries decode to the same bytes, the startup check fails with the error message `ENCRYPTION_KEY entry <n> duplicates an earlier entry`, where `<n>` is the position of the later entry.
   - When the check passes, the result gives the decoded bytes in the original order.
2. Key id: take the SHA-256 of the key bytes, take the first 4 bytes, and convert them to base64url, which gives 6 characters.
3. The first key in the list is the "current key".
4. Encryption:
   - Uses the current key, algorithm AES-256-GCM, a 12-byte IV generated at random each time, and a 16-byte authentication tag.
   - The additional authenticated data is the UTF-8 bytes of the string `v1.<current key id>`.
   - The output is the five-segment format in "External contract" above. Encrypting the same plaintext twice gives different results. The plaintext cannot be seen in the ciphertext.
5. Decryption:
   - Looks up the key in the list by the key id in the ciphertext; it does not have to be the current key.
   - Authenticates with the same additional authenticated data. If the data segment, the tag segment or the IV segment has been changed, or the key id has been replaced by the id of another key in the list, authentication must fail.
6. On error, throw the project's existing application error type, with `status` 500 and `message` as follows:
   - encrypt, decrypt, get the current key id, or check whether re-encryption is needed, called when the list is empty: `ENCRYPTION_KEY is not configured`;
   - no key in the list matches the id in the ciphertext: `No encryption key matches ciphertext`, with `keyId` (the id in the ciphertext) in the error details;
   - authentication fails: `Ciphertext failed authentication`;
   - the first segment is not `v1`: `Unsupported ciphertext version`, with `version` (the original text of the first segment) in the error details;
   - the number of segments is not 5, a segment contains characters outside base64url, the key id is empty, the IV does not decode to 12 bytes, or the tag does not decode to 16 bytes: `Ciphertext is malformed`.
7. Getting the key id of a ciphertext only parses the format; it needs no keys to be set and does not decrypt. On a format error, report as in item 6.
8. Checking whether re-encryption is needed: true when the key id of the ciphertext is not equal to the id of the current key.
9. When the encryption object is created:
   - if any key is not 32 bytes, report the error `ENCRYPTION_KEY is not 32 bytes`, with `keyIdx` (the index counted from 0) in the error details;
   - if two keys have the same id, report the error `ENCRYPTION_KEY key ids collide; regenerate one key`;
   - on success, log one info message: with keys it is `Encryption configured with <count> key(s); current key id <current key id>`, without keys it is `ENCRYPTION_KEY not set; encrypted fields are unavailable`.
10. The same key list can be used both in the process that serves the HTTP endpoints and in the process that runs checks.

## Unchanged
When `ENCRYPTION_KEY` is not set, all existing features behave as before. Other environment variables are unchanged. Other endpoints are unchanged.

## Not required
The frontend UI, the endpoint documentation (OpenAPI), the README and the example environment file do not need to change. This step does not require any existing field to be stored encrypted.

## Test entry points
The tests obtain the object of the encryption feature and call the methods below directly. Names and signatures must match:

- Object name `EncryptionService`
  - `isConfigured(): boolean`: true when the key list is not empty;
  - `currentKeyId(): string`: the id of the current key;
  - `keyIdOf(ciphertext: string): string`: the key id in the ciphertext;
  - `needsReencryption(ciphertext: string): boolean`;
  - `encrypt(plaintext: string): string`;
  - `decrypt(ciphertext: string): string`.

The environment variable part is entered through the existing `validateEnv`.

An instance of `EncryptionService` must be obtainable by the key `encryptionService` from the collection that the existing `buildShared` returns.

To obtain the instance, the tests call the assembly function with the parameter shape that already exists at step 0; the shape, and the interfaces of the logger object and the settings object that the tests supply, are written in `accessBoot` at the top level of the contract. The encryption keys are given in both places: the `encryptionKeys` parameter and the environment variable `ENCRYPTION_KEY`.
