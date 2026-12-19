package nativeapi

import "github.com/navidrome/navidrome/core/goals"

type goalsHandler struct {
	t goals.Tracker
	c *goals.Calendar
	l *goals.LeakyImpl
}

func newGoalsHandler(t goals.Tracker, c *goals.Calendar) *goalsHandler {
	return &goalsHandler{t: t, c: c}
}
