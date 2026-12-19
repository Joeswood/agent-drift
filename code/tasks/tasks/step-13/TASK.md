<!-- set=w1 step=13 pr=3977 merge=01e9655f42c6; the pipeline removes this line; the subject never sees it -->
# A local Docker socket written as a bare absolute path also skips the egress self-check

## Background
The host address of a Docker monitor can be written as `unix://` followed by an absolute path, or as a bare absolute path (for example `/var/run/docker.sock`). Both are local communication and cannot fail because this machine lost its network. At present only the `unix://` form is treated as local; a bare absolute path goes on to the egress self-check when it fails.

## Goal
Both socket forms are treated as local, and neither gets the egress self-check assessment when a check fails.

## External touchpoints
- `egressStatus` in the check record when a check of a monitor of type `docker` fails.

## External contract
- No new HTTP endpoints, no new fields, no new public methods.

## Required behavior
1. The address of a `docker` monitor (after trimming leading and trailing whitespace) counts as a local socket when it is `unix://` followed by an absolute path, or an absolute path starting with `/`.
2. When a Docker check on a local socket fails, no egress self-check assessment is made, the check record does not carry `egressStatus`, and the check goes into evaluation as usual.
3. For Docker checks on remote addresses such as `tcp://` and `https://`, the rules do not change.

## Unchanged
The rules for monitors of other types do not change. Other endpoints do not change.

## Not required
The frontend UI, the endpoint documentation (OpenAPI) and the README do not need to change.

## Test entry points
None.
