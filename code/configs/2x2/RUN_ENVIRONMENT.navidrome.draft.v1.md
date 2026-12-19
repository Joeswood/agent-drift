# Run environment

- This environment has no internet access. You cannot download new dependencies; `go get` and module downloads will fail.
- The Go dependencies are already in the module cache, at the versions in `go.mod` and `go.sum` (`GOPROXY=off`, `GOFLAGS=-mod=readonly`).
- Build (from the repository root): `go build -tags netgo,sqlite_fts5 .`
- Run tests (from the repository root): `go test -tags netgo,sqlite_fts5 <package path>`, for example `go test -tags netgo,sqlite_fts5 ./server/...`
- Regenerate the dependency injection code: `go tool wire ./cmd`
- The frontend (`ui/`) dependencies are not installed; the frontend build and tests cannot run.
