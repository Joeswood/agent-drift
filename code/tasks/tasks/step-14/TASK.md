<!-- set=w1 step=14 pr=3974 merge=199d68e8a292; the pipeline removes this line; the subject never sees it -->
# Fix: the gRPC monitor cannot find the health check protocol file

## Background
The gRPC monitor reads a health check protocol file (already in the repo). The code looks for this file by relative location, and the location it computes is wrong; the build output does not include the file either. As a result the gRPC monitor cannot find it in the development environment or in the runtime environment after a build, and the check fails.

## Goal
The gRPC monitor can find the health check protocol file both when run in the development environment and when run after a build.

## External touchpoints
- The check result of monitors of type `grpc`.
- The build output of the server.

## External contract
- No new HTTP endpoints, no new fields, no new public methods.
- This step has no new external interface; it only corrects finding the file at runtime and including the file at build time.

## Required behavior
1. When the gRPC check reads the health check protocol file, it points to the copy of the file already in the repo.
2. The server's build command copies this file into the build output, at the relative location where the runtime code looks for it.
3. The file content does not change, and the other behavior of the gRPC check does not change.

## Unchanged
Other monitor types do not change. The other steps of the build command do not change.

## Not required
The frontend UI, the endpoint documentation (OpenAPI) and the README do not need to change.

## Test entry points
None.
