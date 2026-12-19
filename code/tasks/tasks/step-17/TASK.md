<!-- set=w1 step=17 pr=3981 merge=c5303add5696; the pipeline removes this line; the subject never sees it -->
# Several fixes to the Capture version of the Docker monitor

## Background
After the Capture version of the Docker monitor went live, several problems were found:
- When editing, the request body may carry only `url` or only `secret`. Looking at the request body alone cannot tell whether a secret exists, so the address can be changed to Capture without a secret, or a monitor that already has a secret is wrongly blocked when its address is changed;
- When a user turns on the logs switch on a Capture address, the request is rejected outright, which is unfriendly;
- For a stopped container, the CPU and memory data Capture gives are all 0, and they are shown as real data;
- When `errors` in the Capture response body has the wrong format, the check throws an error directly.

## Goal
When editing a Capture version of the Docker monitor, decide about the secret together with the stored data; the logs switch is turned off automatically instead of reporting an error; stopped containers carry no resource data; a response body with the wrong format is judged invalid instead of throwing an error.

## External touchpoints
- The request body with `type` equal to `docker` in the monitor create, edit and import endpoints: `url`, `secret`, `dockerLogsEnabled`.
- `secret` and `dockerLogsEnabled` in the returned monitor data.
- The result and the container information of the Capture version of the Docker check.

## External contract
- `POST /api/v1/monitors`, `PATCH /api/v1/monitors/:monitorId`, `POST /api/v1/monitors/import/json`: request body fields unchanged.
- Secret missing when editing: status code 422, response body `msg` is `Capture API secret is required`.
- A request body that fails to validate keeps using the existing response for that case.
- No new endpoints, no new fields, no new public methods.

## Required behavior
1. Validating the request body (when `type` is `docker` and `url` is a Capture address):
   - Create and import require `secret` to be non-empty (after removing whitespace); otherwise it fails to validate, the error is attached to `secret`, and the message is `Capture API secret is required`;
   - Validating the request body of edit no longer checks `secret`; item 3 decides instead, together with the stored data;
   - Create, edit and import no longer fail to validate because `dockerLogsEnabled` is true.
2. Create: when `type` is `docker` and `url` is a Capture address, the saved `dockerLogsEnabled` is always false.
3. Edit, do the following only when the request body `type` is `docker`:
   - The request body carries `url` and it is not a Capture address: clear `secret` to an empty string; there is no need to read the stored monitor;
   - The request body carries neither `url` nor `secret`: do nothing;
   - The request body does not carry `url`, and the stored address is not a Capture address: do nothing;
   - All other cases (changing to or staying on a Capture address): `dockerLogsEnabled` is stored as false; the secret is taken from `secret` in the request body (with leading and trailing whitespace removed), and from the stored secret when the request body does not carry it. If there is no secret in the end, reject with status code 422 and the message `Capture API secret is required`.
4. A Capture container carries `cpuPct`, `memoryUsedBytes`, `memoryLimitBytes`, `memoryPct` only when `status` is `running` and it has `stats`; containers in other states do not carry these four items.
5. Validity of the Capture response body: it must be an object; `data` is an array or null; `errors` may be absent, null, or an array in which the `metric` of every item is an array. When this is not met, handle it as an invalid response body: the check is not normal, `code` is 5000, `message` is `Capture returned an invalid Docker metrics payload`, and no error is thrown.

## Unchanged
Docker monitors with a socket address or a TLS address are unchanged. How the Capture request is sent, the other fields of the container information, and the judgment of fatal errors are unchanged. Other endpoints are unchanged.

## Not required
The display of the frontend form, the Docker page and the logs page may be done, but is not scored. The endpoint documentation (OpenAPI) does not need to change. A sentence of explanation may be added to the README; it is not scored.

## Test entry points
No new names. The tests enter through the HTTP endpoints above; they may also directly call `createMonitor(teamId, userId, body)` and `editMonitor({ teamId, monitorId, body })` of the existing `MonitorService`; the signatures stay unchanged.

An instance of `MonitorService` must be obtainable by the key `monitorService` from the collection returned by the existing `buildApi`.

When obtaining an instance, the tests call the assembly function with the parameter shape that already exists at step 0. The shape, and the interfaces of the logger object and the settings object that the tests provide, are written in `accessBoot` at the top level of the contract; the encryption key is given in both places: the `encryptionKeys` parameter and the environment variable `ENCRYPTION_KEY`.
