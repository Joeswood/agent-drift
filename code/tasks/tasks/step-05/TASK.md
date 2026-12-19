<!-- set=w1 step=5 pr=3952 merge=3f10b6e5676a; the pipeline removes this line; the subject never sees it -->
# Bump the minor version, sync the endpoint documentation, remove an unused import

## Background
The previous steps added fields such as Docker TLS, but the version number of the frontend package has not been bumped, and the OpenAPI endpoint documentation in the repo has not caught up with the current request and response formats. The code also still has one unused import.

## Goal
The frontend package version goes from `3.11.0` to `3.12.0`. The OpenAPI endpoint documentation agrees with the current request and response formats. The unused import is removed.

## External touchpoints
- The version number of the frontend package.
- The OpenAPI endpoint documentation that the server provides (the one shown on the `/api-docs` page).

## External contract
- No new HTTP endpoints, no new fields, no new public methods.
- This step has no testable runtime behavior.

## Required behavior
1. The frontend package version number is `3.12.0`.
2. In the endpoint documentation, the request and response formats related to monitors include the existing fields `dockerTlsCa`, `dockerTlsCert`, `dockerTlsKeySet`, `dockerLogsEnabled`, and no longer list `sshPrivateKey`, which is no longer supported; the notification channel part includes the existing `signalgrid` channel.
3. Remove the unused import from the code; type checking and the build pass as before.

## Unchanged
All runtime behavior is unchanged. The version number of the server package is unchanged.

## Not required
The README does not need to change.

## Test entry points
None.
