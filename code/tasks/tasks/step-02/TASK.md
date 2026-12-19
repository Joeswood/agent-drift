<!-- set=w1 step=2 pr=3946 merge=cfb50afe422a; the pipeline removes this line; the subject never sees it -->
# Docker monitors can connect to remote hosts over TLS; the client private key is stored encrypted and re-encrypted automatically after a key change

## Background
Docker monitors can only connect to the local socket today. Remote Docker hosts usually open a TCP port with mutual TLS authentication (2376 by default), and connecting needs a CA certificate, a client certificate and a client private key. The private key is sensitive. The system already has the environment variable `ENCRYPTION_KEY` and the matching encryption feature: several keys can be given, the first one is used to encrypt, and every one can be used to decrypt. When an administrator changes keys, they want the stored private keys to be re-encrypted with the new key automatically.

## Goal
A Docker monitor can take a `tcp://` or `https://` address and connect to a remote host with a TLS client certificate. The private key is stored as ciphertext and the endpoints never return it. Each time the process that runs checks starts, it re-encrypts with the current key the private keys that were encrypted with an old key.

## External touchpoints
- The create and edit endpoints for monitors, and the endpoints that return monitors: how `url` is validated when `type` is `docker`; the new fields `dockerTlsCa`, `dockerTlsCert`, `dockerTlsKey`, `dockerTlsKeySet`.
- The existing monitor field `ignoreTlsErrors`.
- The result of each check of a monitor of type `docker`: status, `code`, `message`, `responseTime`.
- The existing environment variable `ENCRYPTION_KEY`.
- The behavior and logs when the process that runs checks starts.

## External contract
- `POST /api/v1/monitors` (create), `PATCH /api/v1/monitors/:monitorId` (edit): the request body gains three optional fields, all strings, which may be empty strings:
  - `dockerTlsCa`: CA certificate, PEM;
  - `dockerTlsCert`: client certificate, PEM;
  - `dockerTlsKey`: client private key, PEM, write-only.
- All endpoints that return monitors (including `GET /api/v1/monitors/:monitorId`, the team list, and export):
  - `dockerTlsCa`, `dockerTlsCert`: strings, returned when they have a value;
  - `dockerTlsKeySet`: boolean, always returned;
  - `dockerTlsKey` is never returned.
- A request that fails to validate keeps using the existing response for that case. The status code and response wrapper on success are unchanged.
- The re-encryption at startup has one public entry point, see "Test entry points".

## Required behavior
1. Besides the two existing forms (`unix://` followed by an absolute path, or an absolute path written directly), a Docker host address also accepts `tcp://<host>` and `https://<host>`, optionally with `:<port>`, optionally with one trailing `/`; leading and trailing whitespace is ignored. The host part must not contain `/`, `:` or whitespace. When the request body of create or edit has `type` `docker` and carries `url`, a value that fits none of these forms fails to validate; the error is attached to `url` and the message becomes `Docker host must be unix:///path, an absolute socket path, or tcp://host[:port]`.
2. On create and edit, `dockerTlsCa`, `dockerTlsCert` and `dockerTlsKey` may all be left out, and may also be empty strings.
3. Returned data: `dockerTlsCa` and `dockerTlsCert` are returned as they are when they have a value; `dockerTlsKey` is never included, whether plaintext or ciphertext; `dockerTlsKeySet` is always included, and is false when it was never set.
4. A stored private key is stored as ciphertext in the existing encryption format of `ENCRYPTION_KEY`, and `dockerTlsKeySet` of that monitor is true. A monitor whose `dockerTlsKeySet` is not true is treated at check time as having no private key, even if a private key is stored. Only monitors of type `docker` fetch the private key.
5. When `url` is a `tcp://` or `https://` address, the check first decrypts the private key. In the cases below it does not connect; it records one abnormal check directly, with `code` 5000, `responseTime` 0, and `message` as follows:
   - no usable private key: `Docker TLS key is missing`;
   - `ENCRYPTION_KEY` is not set: `ENCRYPTION_KEY is not configured`;
   - none of the keys that are set can decrypt it: `No encryption key matches ciphertext (key id <key id in the ciphertext>)`;
   - the ciphertext has been changed and fails authentication: `Ciphertext failed authentication`;
   - the ciphertext format is wrong: `Ciphertext is malformed`; the version is not recognized: `Unsupported ciphertext version`;
   - any other case where it cannot be decrypted: `Docker TLS key could not be decrypted`.
6. After the private key is decrypted, connect over HTTPS to the host in `url`, using port 2376 when no port is written. The client certificate is `dockerTlsCert`, and the client private key is the decrypted private key.
   - When `ignoreTlsErrors` is not true, verify the server certificate. When `dockerTlsCa` contains PEM certificate blocks (there may be several), each block is a trusted CA; when it contains none, use the system default CAs.
   - When `ignoreTlsErrors` is true, do not verify the server certificate and do not use `dockerTlsCa`.
   - The Docker client library fills in defaults from the process environment variables (for example `DOCKER_HOST`, the certificate directory). The TLS connection must not be affected by these environment variables.
7. After connecting, the behavior is the same as with the local socket: ping, listing containers, resource usage, log collection, and the `code` and `message` of the check result are all unchanged.
8. The behavior for socket addresses is unchanged; they need no private key and do not touch the encryption feature.
9. Each time the process that runs checks starts, it processes all monitors whose `dockerTlsKeySet` is true and that have a stored private key:
   - when there are no such monitors, do nothing and log nothing;
   - when `ENCRYPTION_KEY` is not set, change no data, log one warning `<count> monitor(s) have a stored Docker TLS key but ENCRYPTION_KEY is not set; their checks will fail until it is`, and count all of them as skipped;
   - a private key already encrypted with the current key is left alone;
   - a private key encrypted with another key in the list is decrypted, re-encrypted with the current key, and stored back. Only the private key changes; the other fields of that monitor are unchanged;
   - when processing the private key of one monitor fails, its private key stays as it was, one warning `Could not reencrypt Docker TLS key for monitor <monitor ID>: <error message>` is logged, it counts as skipped, and the other monitors are processed as usual;
   - after processing, log one info message `Docker TLS key rotation: <re-encrypted count> re-encrypted, <skipped count> skipped, <total> scanned`;
   - the result gives three numbers: total, re-encrypted count, skipped count.
10. When item 9 fails as a whole, log one warning `Could not rotate Docker TLS secrets: <error message>`, and the process starts as usual.

## Unchanged
Docker monitors with socket addresses, monitors other than Docker, the format of `ENCRYPTION_KEY` and the encryption format are all unchanged. Other endpoints are unchanged.

## Not required
The frontend UI, the endpoint documentation (OpenAPI) and the README do not need to change. Private keys with a passphrase do not need to be supported. This step does not require a `dockerTlsKey` submitted through the endpoints to be encrypted, saved and have `dockerTlsKeySet` set; the format of a stored private key is as given in item 4.

## Test entry points
The tests obtain the object of the re-encryption-at-startup feature and call it directly:

- Object name `SecretsRotationService`
  - `run(): Promise<{ scanned: number; reencrypted: number; skipped: number }>`: processes once as in item 9 and returns the three numbers.

The remaining behavior is entered through the HTTP endpoints and the monitor check results.
