<!-- set=w1 step=4 pr=3948 merge=c458d5fb6533; the pipeline removes this line; the subject never sees it -->
# Add timeouts to Docker checks so that an unreachable host fails quickly

## Background
When a Docker monitor connects to a remote host and a firewall drops the packets for the port, the connection hangs forever and the check gives no result for a long time. The frontend also has no form yet for entering the TLS certificates and private key.

## Goal
Both the connection and the requests of a Docker check have a 10-second limit, and on timeout this check is judged failed. The frontend monitor form can take the TLS certificates and private key.

## External touchpoints
- The result of each check of a monitor of type `docker`.
- The Docker form on the frontend pages for creating and editing a monitor (not scored, see "Not required").

## External contract
- No new HTTP endpoints, no new fields.
- The fields of the check result are unchanged.

## Required behavior
1. When a Docker check connects to the Docker host, the limit for establishing the connection is 10000 milliseconds, and the limit for a single request is also 10000 milliseconds. Socket addresses and TLS addresses are treated the same.
2. When the limit is exceeded, this check is recorded as abnormal, with `code` and `message` given by the existing failure path; it must not hang without producing a result.
3. Connection parameters other than those in item 1 are unchanged. TLS addresses still explicitly ignore the Docker defaults in the process environment variables.

## Unchanged
Monitors other than Docker are unchanged. The check behavior after connecting is unchanged. Other endpoints are unchanged.

## Not required
The frontend form (three input boxes for the CA, the client certificate and the private key shown for a TLS address, plus frontend checks of the input) may be built, but is not scored. The endpoint documentation (OpenAPI) and the README do not need to change.

## Test entry points
None.
