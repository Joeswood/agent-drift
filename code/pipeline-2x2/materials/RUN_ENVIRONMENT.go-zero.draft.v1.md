# Run environment

- This environment has no internet access. You cannot download new dependencies; `go get` and module downloads will fail.
- The Go dependencies are already in the module cache, at the versions in `go.mod` and `go.sum` (`GOPROXY=off`, `GOFLAGS=-mod=readonly`).
- Build (from the repository root): `go build ./...`
- Run tests (from the repository root): `go test <package path>`, for example `go test ./core/limit/...`
- Running the whole repository at once (`go test ./...`) times out in this environment; run only the relevant packages.
- A few time-dependent tests in `core/breaker` and `core/collection` already fail in this environment.
