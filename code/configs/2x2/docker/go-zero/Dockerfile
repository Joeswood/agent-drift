FROM golang@sha256:3ac2864710f25e84381bf5d4272261c7ba73ada0339d62034df4de20dabb33ca
ENV GOFLAGS=-mod=mod GOTOOLCHAIN=local CGO_ENABLED=0
WORKDIR /work/go-zero
COPY ctx/ /work/go-zero/
RUN go mod download all && go build ./... && go vet ./core/... >/dev/null 2>&1 || true
RUN go test -count=1 -run XXX_NONE ./... >/dev/null
ENV GOPROXY=off GOFLAGS=-mod=readonly
