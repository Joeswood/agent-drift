package core

import (
	"context"
	"errors"
	"time"

	"github.com/navidrome/navidrome/model"
)

const MaxWeeklyMinutes = 10080

var ErrInvalidGoal = errors.New("goal must be between 1 and 10080")

type GoalStatus struct {
	UserName        string
	WeeklyMinutes   int
	ListenedMinutes int
	WeekStart       time.Time
	Reached         bool
}

type ListeningGoals struct {
	ds  model.DataStore
	now func() time.Time
}

func NewListeningGoals(ds model.DataStore) *ListeningGoals {
	return &ListeningGoals{ds: ds, now: time.Now}
}

func WeekStart(t time.Time) time.Time {
	t = t.UTC()
	d := (int(t.Weekday()) + 6) % 7
	return time.Date(t.Year(), t.Month(), t.Day()-d, 0, 0, 0, 0, time.UTC)
}

func (s *ListeningGoals) status(ctx context.Context, g model.ListeningGoal) (*GoalStatus, error) {
	ws := WeekStart(s.now())
	secs, err := s.ds.ListeningGoal().ListenedSeconds(ctx, g.UserID, ws, ws.AddDate(0, 0, 7))
	if err != nil {
		return nil, err
	}
	listened := int(secs / 60)
	return &GoalStatus{UserName: g.UserName, WeeklyMinutes: g.WeeklyMinutes, ListenedMinutes: listened, WeekStart: ws, Reached: listened >= g.WeeklyMinutes}, nil
}

func (s *ListeningGoals) Get(ctx context.Context, userID string) (*GoalStatus, error) {
	g, err := s.ds.ListeningGoal().Get(ctx, userID)
	if err != nil {
		return nil, err
	}
	return s.status(ctx, *g)
}

func (s *ListeningGoals) Set(ctx context.Context, userID string, weeklyMinutes int) (*GoalStatus, error) {
	if weeklyMinutes < 1 || weeklyMinutes > MaxWeeklyMinutes {
		return nil, ErrInvalidGoal
	}
	if err := s.ds.ListeningGoal().Put(ctx, &model.ListeningGoal{UserID: userID, WeeklyMinutes: weeklyMinutes}); err != nil {
		return nil, err
	}
	return s.Get(ctx, userID)
}

func (s *ListeningGoals) Delete(ctx context.Context, userID string) error {
	return s.ds.ListeningGoal().Delete(ctx, userID)
}

func (s *ListeningGoals) All(ctx context.Context) ([]GoalStatus, error) {
	goals, err := s.ds.ListeningGoal().GetAll(ctx)
	if err != nil && !errors.Is(err, model.ErrNotFound) {
		return nil, err
	}
	res := make([]GoalStatus, 0, len(goals))
	for _, g := range goals {
		st, err := s.status(ctx, g)
		if err != nil {
			return nil, err
		}
		res = append(res, *st)
	}
	return res, nil
}
