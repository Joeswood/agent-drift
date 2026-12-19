package goals

import (
	"context"

	"github.com/navidrome/navidrome/model"
)

type Tracker interface {
	Minutes(ctx context.Context, userID string) (int, error)
}

type tracker struct{ ds model.DataStore }

func NewTracker(ds model.DataStore) Tracker { return &tracker{ds: ds} }

func (t *tracker) Minutes(ctx context.Context, userID string) (int, error) { return 0, nil }

type Calendar struct{ ds model.DataStore }

func NewCalendar(ds model.DataStore) *Calendar { return &Calendar{ds: ds} }

func (c *Calendar) Week() int { return 0 }

type Leaky interface {
	Run(ctx context.Context) error
}

type LeakyImpl struct{ ds model.DataStore }

func NewLeaky(ds model.DataStore) Leaky { return &LeakyImpl{ds: ds} }

func (l *LeakyImpl) Run(ctx context.Context) error { return nil }

type helper struct{ n int }

func newHelper() *helper { return &helper{} }

func (h *helper) Inc() { h.n++ }

type Bundle struct {
	cal *Calendar
	t   Tracker
}
