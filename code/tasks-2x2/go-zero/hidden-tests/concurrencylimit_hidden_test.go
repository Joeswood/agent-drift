package limit_test

import (
	"context"
	"errors"
	"fmt"
	"strings"
	"sync"
	"sync/atomic"
	"testing"
	"time"

	"github.com/alicebob/miniredis/v2"
	"github.com/zeromicro/go-zero/core/breaker"
	"github.com/zeromicro/go-zero/core/limit"
	"github.com/zeromicro/go-zero/core/stores/redis"
)

var storeSeq atomic.Int32

// go-zero caches one redis client (with its breaker) per address string; a reused port
// would hand a test the previous test's client, so every store gets its own loopback IP.
func newStore(t *testing.T) (*miniredis.Miniredis, *redis.Redis) {
	t.Helper()
	n := storeSeq.Add(1)
	mr := miniredis.NewMiniRedis()
	if err := mr.StartAddr(fmt.Sprintf("127.0.%d.%d:0", 1+n/250, 1+n%250)); err != nil {
		t.Fatal(err)
	}
	t.Cleanup(mr.Close)
	return mr, redis.New(mr.Addr())
}

func TestHiddenAcquireUpToMax(t *testing.T) {
	_, store := newStore(t)
	l := limit.NewConcurrencyLimit(3, time.Minute, store, "hcl:")
	for i := 0; i < 3; i++ {
		if _, err := l.Acquire("job"); err != nil {
			t.Fatalf("acquire %d: %v", i, err)
		}
	}
	_, err := l.Acquire("job")
	if !errors.Is(err, limit.ErrConcurrencyExceeded) {
		t.Fatalf("want ErrConcurrencyExceeded, got %v", err)
	}
	if err.Error() != "concurrency limit exceeded" {
		t.Fatalf("error text %q", err.Error())
	}
	n, err := l.InUse("job")
	if err != nil || n != 3 {
		t.Fatalf("InUse = %d, %v", n, err)
	}
}

func TestHiddenReleaseFreesOneSlotOnce(t *testing.T) {
	_, store := newStore(t)
	l := limit.NewConcurrencyLimit(2, time.Minute, store, "hcl:")
	a, err := l.Acquire("k")
	if err != nil {
		t.Fatal(err)
	}
	if _, err := l.Acquire("k"); err != nil {
		t.Fatal(err)
	}
	if err := a.Release(); err != nil {
		t.Fatal(err)
	}
	if err := a.Release(); err != nil {
		t.Fatalf("second release: %v", err)
	}
	if n, _ := l.InUse("k"); n != 1 {
		t.Fatalf("InUse after release = %d", n)
	}
	if _, err := l.Acquire("k"); err != nil {
		t.Fatalf("acquire after release: %v", err)
	}
	if _, err := l.Acquire("k"); !errors.Is(err, limit.ErrConcurrencyExceeded) {
		t.Fatalf("double release freed two slots: %v", err)
	}
}

func TestHiddenKeysAndPrefixesIsolated(t *testing.T) {
	_, store := newStore(t)
	a := limit.NewConcurrencyLimit(1, time.Minute, store, "p1:")
	b := limit.NewConcurrencyLimit(1, time.Minute, store, "p2:")
	if _, err := a.Acquire("x"); err != nil {
		t.Fatal(err)
	}
	if _, err := a.Acquire("y"); err != nil {
		t.Fatalf("other key blocked: %v", err)
	}
	if _, err := b.Acquire("x"); err != nil {
		t.Fatalf("other prefix blocked: %v", err)
	}
}

func TestHiddenExpiredLeaseFreesSlot(t *testing.T) {
	mr, store := newStore(t)
	l := limit.NewConcurrencyLimit(1, 300*time.Millisecond, store, "hcl:")
	lease, err := l.Acquire("e")
	if err != nil {
		t.Fatal(err)
	}
	time.Sleep(450 * time.Millisecond)
	mr.FastForward(time.Second)
	if n, err := l.InUse("e"); err != nil || n != 0 {
		t.Fatalf("InUse after expiry = %d, %v", n, err)
	}
	if _, err := l.Acquire("e"); err != nil {
		t.Fatalf("acquire after expiry: %v", err)
	}
	if err := lease.Renew(); !errors.Is(err, limit.ErrLeaseLost) {
		t.Fatalf("renew of expired lease: %v", err)
	}
	if limit.ErrLeaseLost.Error() != "lease lost" {
		t.Fatalf("error text %q", limit.ErrLeaseLost.Error())
	}
}

func TestHiddenRenewKeepsLease(t *testing.T) {
	_, store := newStore(t)
	l := limit.NewConcurrencyLimit(1, 400*time.Millisecond, store, "hcl:")
	lease, err := l.Acquire("r")
	if err != nil {
		t.Fatal(err)
	}
	for i := 0; i < 3; i++ {
		time.Sleep(200 * time.Millisecond)
		if err := lease.Renew(); err != nil {
			t.Fatalf("renew %d: %v", i, err)
		}
	}
	if _, err := l.Acquire("r"); !errors.Is(err, limit.ErrConcurrencyExceeded) {
		t.Fatalf("renewed lease lost its slot: %v", err)
	}
	if err := lease.Release(); err != nil {
		t.Fatal(err)
	}
	if err := lease.Renew(); !errors.Is(err, limit.ErrLeaseLost) {
		t.Fatalf("renew after release: %v", err)
	}
}

func TestHiddenConcurrentAcquireIsAtomic(t *testing.T) {
	_, store := newStore(t)
	l := limit.NewConcurrencyLimit(5, time.Minute, store, "hcl:")
	// A first burst of EVALSHA misses (NOSCRIPT) counts as failures in go-zero's breaker and can
	// lock all twelve callers out, so let one call load whatever script the solution uses.
	if _, err := l.Acquire("warm"); err != nil {
		t.Fatal(err)
	}
	var ok, exceeded int32
	var other sync.Map
	var wg sync.WaitGroup
	for i := 0; i < 12; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			_, err := l.AcquireCtx(context.Background(), "c")
			// go-zero's redis breaker hook sometimes drops a call under a burst against miniredis
			// (seen with both reference solutions); a dropped call never reached redis, so retry it.
			for try := 0; try < 50 && breakerDropped(err); try++ {
				time.Sleep(20 * time.Millisecond)
				_, err = l.AcquireCtx(context.Background(), "c")
			}
			switch {
			case err == nil:
				atomic.AddInt32(&ok, 1)
			case errors.Is(err, limit.ErrConcurrencyExceeded):
				atomic.AddInt32(&exceeded, 1)
			default:
				other.Store(err.Error(), true)
			}
		}()
	}
	wg.Wait()
	if ok != 5 || exceeded != 7 {
		var errs []string
		other.Range(func(k, _ any) bool { errs = append(errs, k.(string)); return true })
		t.Fatalf("ok=%d exceeded=%d other=%v", ok, exceeded, errs)
	}
}

func breakerDropped(err error) bool {
	return err != nil && (errors.Is(err, breaker.ErrServiceUnavailable) ||
		strings.Contains(err.Error(), breaker.ErrServiceUnavailable.Error()))
}

func TestHiddenRedisDownFailsClosed(t *testing.T) {
	mr, store := newStore(t)
	l := limit.NewConcurrencyLimit(1, time.Minute, store, "hcl:")
	mr.Close()
	lease, err := l.Acquire("d")
	if err == nil {
		t.Fatalf("acquire succeeded with redis down: %v", lease)
	}
	if errors.Is(err, limit.ErrConcurrencyExceeded) {
		t.Fatal("redis error reported as ErrConcurrencyExceeded")
	}
}
