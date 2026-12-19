<!-- set=w1 step=3 pr=3947 merge=62d0630702fd; the pipeline removes this line; the subject never sees it -->
# TLS Docker monitors: validate the certificates and private key, and store the private key encrypted on create and edit

## Background
Docker monitors can already connect to remote hosts over TLS, but when a monitor is created or edited through the endpoints, the certificates and private key are not validated, the private key is not encrypted, and `dockerTlsKeySet` is not set either. A user who enters a wrong certificate only finds out when a check fails; and the private key they entered cannot be used.

## Goal
When a TLS Docker monitor is created or edited, the endpoint validates that the CA, the client certificate and the private key are all present, can be parsed, and match; the private key is encrypted with `ENCRYPTION_KEY` and then saved, and `dockerTlsKeySet` is set to true. On edit, an empty private key means keep using the stored private key.

## External touchpoints
- The request body with `type` `docker` in the create and edit endpoints for monitors: existing fields `url`, `ignoreTlsErrors`, `dockerTlsCa`, `dockerTlsCert`, `dockerTlsKey`.
- `dockerTlsKeySet` in the data returned for a monitor.
- The existing environment variable `ENCRYPTION_KEY`.

## External contract
- `POST /api/v1/monitors` (create), `PATCH /api/v1/monitors/:monitorId` (edit): the request body fields are unchanged; the rules for validating them are below.
- A request body that fails to validate keeps using the existing response for that case; each issue carries `path` (the field name) and `message`.
- Encryption not set up, or private key missing on edit: return status code 422, and the response body `msg` is the error message given below.
- The status code and response wrapper on success are unchanged. The returned data never includes `dockerTlsKey`.

## Required behavior
Below, "TLS address" means a `tcp://` or `https://` Docker host address; "socket address" means `unix://` followed by an absolute path, or an absolute path written directly.

1. The request body is validated this way only when `type` is `docker` and `url` is a TLS address. Socket addresses and other types do not require these fields.
2. Required fields (the error is attached to the corresponding field):
   - `dockerTlsCert` missing or an empty string: `TLS certificate is required for a TLS Docker host`;
   - on create, `dockerTlsKey` missing or an empty string: `TLS key is required for a TLS Docker host`. Not required on edit;
   - `ignoreTlsErrors` is not true and `dockerTlsCa` is missing or an empty string: `CA certificate is required unless TLS errors are ignored`.
3. Whether they can be parsed (the error is attached to the corresponding field):
   - `dockerTlsCa` and `dockerTlsCert` must contain at least one PEM certificate block (`-----BEGIN CERTIFICATE-----` to `-----END CERTIFICATE-----`); text outside the blocks is ignored. Not a single block: `No certificate found; expected one or more PEM CERTIFICATE blocks`; there are blocks but no certificate can be parsed from them: `Certificate is not valid PEM`. `dockerTlsCa` may be a bundle of several certificates.
   - `dockerTlsKey` is a private key with a passphrase (it contains a `-----BEGIN ENCRYPTED PRIVATE KEY-----` line, or a `Proc-Type: 4,ENCRYPTED` line): `Encrypted private keys are not supported; remove the passphrase first`; no private key can be parsed from it: `Private key is not valid PEM`.
   - The private key and the first certificate in `dockerTlsCert` do not match: `Key does not match certificate`.
   - When several problems exist at the same time, report all of them.
4. Create, `type` is `docker`:
   - when `url` is a socket address, none of `dockerTlsCa`, `dockerTlsCert`, `dockerTlsKey` is saved, and `dockerTlsKeySet` is false;
   - when `url` is a TLS address and a private key is given, the private key is encrypted with the current key and then saved, and `dockerTlsKeySet` is set to true;
   - when `ENCRYPTION_KEY` is not set, reject with status code 422 and the message `Docker TLS credentials require ENCRYPTION_KEY to be set on the server. Generate one with "openssl rand -base64 32", set the same value for both the API and worker, and restart.`.
5. Create, `type` is not `docker`: encrypt nothing, and `dockerTlsKeySet` is not set to true.
6. Edit:
   - when the request body carries `url` and it is not a TLS address, clear `dockerTlsCa`, `dockerTlsCert` and the stored private key, and change `dockerTlsKeySet` to false;
   - when `dockerTlsKey` is not given or is an empty string, keep using the stored private key and do not change it;
   - when a new private key is given, encrypt it and replace the stored one, and set `dockerTlsKeySet` to true. The stored monitor does not need to be read in this case. Encrypt in the same way when the request body does not carry `url`;
   - when `ENCRYPTION_KEY` is not set and a new private key is given, reject with the 422 of item 4;
   - when the request body has `type` `docker`, `url` is a TLS address, no new private key is given, and this monitor had no stored private key before (`dockerTlsKeySet` is not true), reject with status code 422 and the message `Key is required for a TLS Docker host`.
7. The saved private key is always ciphertext, never plaintext.

## Unchanged
Creating and editing Docker monitors with socket addresses and monitors of other types is unchanged. The ciphertext format is unchanged. How the private key is used at check time is unchanged. Other endpoints are unchanged.

## Not required
The frontend UI, the endpoint documentation (OpenAPI) and the README do not need to change.

## Test entry points
No new names. The tests enter through the two HTTP endpoints above; they may also directly call `createMonitor(teamId, userId, body)` and `editMonitor({ teamId, monitorId, body })` of the existing monitor business object `MonitorService`, whose signatures stay unchanged.

An instance of `MonitorService` must be obtainable by the key `monitorService` from the collection that the existing `buildApi` returns.
