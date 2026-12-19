ARG BASE_IMAGE=golang:1.27-trixie@sha256:f18c3d73a184fb0582828510722e723b63a93f7188d11dd223d9be6f6880e65d
FROM ${BASE_IMAGE}

ENV CGO_ENABLED=1 GOFLAGS=-mod=mod GOTOOLCHAIN=local GOPATH=/go GOCACHE=/go/cache
WORKDIR /seed
COPY go.mod go.sum ./
RUN go mod download -x 2>&1 | tail -n 3 && go mod verify

COPY src.tar /tmp/src.tar
RUN mkdir /tmp/src && tar -xf /tmp/src.tar -C /tmp/src && cd /tmp/src \
    && go build -tags netgo,sqlite_fts5 -o /dev/null . \
    && go test -tags netgo,sqlite_fts5 -count=1 -run '^$' ./... > /dev/null \
    && go tool -n ginkgo > /dev/null \
    && cd / && rm -rf /tmp/src /tmp/src.tar /seed

RUN chmod -R a+rwX /go
ENV GOPROXY=off GOFLAGS=-mod=readonly GONOSUMDB=* GOSUMDB=off
WORKDIR /work
