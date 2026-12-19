<!-- set=w1 step=12 pr=3963 merge=253642dde987; the pipeline removes this line; the subject never sees it -->
# Egress self-check (part 2): failed checks while this machine is offline are marked degraded and do not count as the target being down

## Background
The previous part can already tell whether this machine's outbound network is normal or degraded, but it is not yet connected to the monitor checks. When this machine loses its network, checks of outside targets still fail one after another, the monitors are judged down, incidents are opened, notifications are sent, and the uptime statistics are dragged down.

## Goal
When a check fails and the failure may be caused by this machine being unable to reach the outside, first run the egress self-check assessment. When the assessment is degraded, the check is marked degraded: it is still saved and still visible in lists, but it does not change the monitor status, does not open an incident, does not send a notification, and is not counted in any statistics. The recheck interval becomes a fixed value.

## External touchpoints
- Each check record: new field `egressStatus`.
- The check result gains the information "did the peer respond", `peerResponded`.
- Monitor status, incidents, notifications.
- All statistics based on checks: uptime details, PageSpeed details, hardware details, Docker details, team check summary, the daily summary of the public status page.
- The check list endpoints.
- `egressPollIntervalSeconds` in the system settings (removed).

## External contract
- Check records (each check returned by `GET /api/v1/checks/:monitorId`, `GET /api/v1/checks/team` and so on) gain an optional field `egressStatus`: its value is `ok` or `degraded`, and it is absent when no assessment was made. On save only these two values are accepted.
- The check result gains an optional boolean field `peerResponded`: true when the peer responded, false when it did not, absent when this cannot be determined.
- `PATCH /api/v1/settings` no longer accepts `egressPollIntervalSeconds`; `data.settings` of `GET /api/v1/settings` no longer carries it.
- No new HTTP endpoints. The name and signature of the existing `EgressService.assessAfterFailure()` do not change.

## Required behavior
1. Which failures get the egress self-check assessment; all three must hold:
   - the check result is not healthy;
   - the monitor type is one of `http`, `ping`, `pagespeed`, `hardware`, `docker`, `port`, `game`, `grpc`, `websocket`, `dns`. A `docker` monitor whose address starts with `unix://` is excluded; that is local communication;
   - the peer did not respond: when the check result carries `peerResponded`, that value decides; when it does not, a `code` that is an HTTP status code from 100 to 599 counts as a response.
2. When the assessment result is `ok` or `degraded`, write it into the `egressStatus` of this check. When the assessment result is `null` (the self-check is not turned on, or the assessment failed), the field is absent. When the assessment throws, log one warning, save the check as usual, without this field. Successful checks and failures where the peer responded are not assessed and do not carry this field.
3. The time the assessment takes must not be counted into the creation time of this check.
4. `peerResponded` for each kind of check:
   - true for every type when the check succeeds;
   - HTTP: true when an HTTP status code was received. On an error without a status code, true when no proxy was used and the error code is `ECONNREFUSED`, `ECONNRESET`, `EPIPE`, `EPROTO`, or a certificate error (`CERT_HAS_EXPIRED`, `CERT_NOT_YET_VALID`, `DEPTH_ZERO_SELF_SIGNED_CERT`, `SELF_SIGNED_CERT_IN_CHAIN`, `UNABLE_TO_GET_ISSUER_CERT_LOCALLY`, `UNABLE_TO_VERIFY_LEAF_SIGNATURE`, `ERR_TLS_CERT_ALTNAME_INVALID`, `ERR_SSL_WRONG_VERSION_NUMBER`); false when a proxy was used; false otherwise;
   - Port, WebSocket: true when the error code is in the group above, otherwise false;
   - Docker: true when the Docker host returned a status code or the error code is in the group above, otherwise false;
   - Ping: true when a reply was received, otherwise false;
   - DNS: true when the DNS server gave an answer (the error code is one of `NODATA`, `FORMERR`, `SERVFAIL`, `NOTFOUND`, `NOTIMP`, `REFUSED`, `BADRESP`); false on timeout, connection refused, local resolver failure and the like;
   - gRPC: true when the server returned any gRPC status (including NOT_SERVING); false when the gRPC code carried in the error is 4 (DEADLINE_EXCEEDED) or 14 (UNAVAILABLE), or when there is no gRPC code;
   - Game: absent.
5. A check whose assessed `egressStatus` is `degraded`:
   - does not change the monitor status, the status window or the running statistics, does not open an incident, does not close an incident, does not send a notification;
   - after the degraded period ends, no "recovered" notification may be sent because of this period;
   - an incident that was already open before the degraded period stays open.
6. For the first degraded check of a degraded period, if the monitor's status window is not empty, clear the status window, so that results before and after the degraded period cannot be joined to reach the threshold. Later degraded checks in the same degraded period do not write again. The clearing is done after the check has entered the buffer; a failed write must not lose the check.
7. A check whose assessed `egressStatus` is `ok` is evaluated as usual.
8. All statistics exclude degraded checks: uptime percentage, counts of up and down, response time series (a time bucket that holds only degraded checks does not appear), PageSpeed series, team summary, the daily summary of the public status page (a day that has only degraded checks does not appear), Docker and hardware statistics.
9. The check list still lists degraded checks, with `egressStatus`.
10. A monitor in maintenance mode, on the first check after the maintenance window ends: first change the monitor status to `initializing`, then check as usual. This way the monitor does not stay stuck at `maintenance` during a degraded period. Monitors not in maintenance mode do not get a status change.
11. The recheck interval is no longer configurable; it is fixed at 5 seconds.

## Unchanged
When the egress self-check is not turned on, the behavior of checks, evaluation and statistics is entirely unchanged. HTTP error responses (4xx, 5xx) are evaluated as usual. Other endpoints do not change.

## Not required
Sending an "outbound network recovered" notification is not required. The frontend UI, the endpoint documentation (OpenAPI) and the README do not need to change.

## Test entry points
No new names. Tests enter through monitor checks, the check list and the statistics endpoints; the egress self-check assessment may be supplied by a stand-in for the existing `EgressService`.

The `EgressService` instance must be obtainable by the key `egressService` from the collection returned by the existing `buildWorker`.

To obtain the instance, the test calls the assembly function with the parameter shape that already exists at step 0; the shape, and the interfaces of the logger object and the settings object that the test supplies, are written in `accessBoot` at the top level of the contract; the encryption key is given in both places: the `encryptionKeys` parameter and the environment variable `ENCRYPTION_KEY`.
