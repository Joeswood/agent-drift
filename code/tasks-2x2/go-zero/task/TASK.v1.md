<!-- set=go-zero-2x2 unit=concurrencylimit draft=v1; this line is removed by the pipeline and is not shown to the agent -->
# Redis-backed concurrency limit

## Background
`core/limit` can already cap how often something happens (`PeriodLimit`, `TokenLimiter`). Users also want to cap how many holders of the same key can run at the same time, for example "at most 3 exports per tenant at once", across all processes that share one Redis.

## Goal
Add a concurrency limit to package `core/limit`. A caller acquires a slot for a key and gets a lease back. The lease is released when the work is done, can be renewed while the work is still running, and expires by itself if its holder disappears.

## External touch points
- New, in package `github.com/zeromicro/go-zero/core/limit`:
  - `NewConcurrencyLimit(maxConcurrent int, leaseTTL time.Duration, store *redis.Redis, keyPrefix string)`, where `redis` is `github.com/zeromicro/go-zero/core/stores/redis`. It returns the limiter.
  - On the limiter: `Acquire(key string)` and `AcquireCtx(ctx context.Context, key string)`, both returning the lease and an `error`; `InUse(key string)` returning `(int, error)`.
  - On the lease: `Release() error` and `Renew() error`.
  - Exported error variables `ErrConcurrencyExceeded` and `ErrLeaseLost`.

## External contract
- `Acquire` / `AcquireCtx`: if the key has fewer than `maxConcurrent` live leases, take a slot and return the lease with a nil error. If all slots are taken, return an error for which `errors.Is(err, limit.ErrConcurrencyExceeded)` is true; its text is `concurrency limit exceeded`.
- If Redis cannot be reached, `Acquire` returns a non-nil error that is not `ErrConcurrencyExceeded`. It never hands out a lease without Redis.
- `InUse(key)`: the number of live leases for the key, with a nil error. Expired leases are not counted.
- `Release()`: frees the lease's slot and returns nil. Calling it again on the same lease returns nil and frees nothing more.
- `Renew()`: extends the lease to `leaseTTL` from now and returns nil. If the lease has already expired or has been released, it returns an error for which `errors.Is(err, limit.ErrLeaseLost)` is true; its text is `lease lost`.

## Behaviour
1. The limit counts live leases per key. Different keys under the same limiter do not affect each other, and two limiters with different `keyPrefix` values on the same Redis do not affect each other for the same key.
2. A lease that is neither released nor renewed within `leaseTTL` expires, and its slot becomes free again.
3. The check and the take are one atomic step: when many goroutines call `Acquire` / `AcquireCtx` for the same key at the same time, exactly as many succeed as there are free slots, and every other caller gets `ErrConcurrencyExceeded`.
4. The slots are kept in the given Redis `store`, not in process memory.

## Not required
Waiting or blocking until a slot frees up, metrics, configuration-file support, changes to `PeriodLimit` or `TokenLimiter`.
