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

type ListeningGoals interface {
	Get(ctx context.Context, userID string) (*GoalStatus, error)
	Set(ctx context.Context, userID string, weeklyMinutes int) (*GoalStatus, error)
	Delete(ctx context.Context, userID string) error
	All(ctx context.Context) ([]GoalStatus, error)
}

type listeningGoals struct {
	ds  model.DataStore
	now func() time.Time
}

func NewListeningGoals(ds model.DataStore) ListeningGoals {
	return &listeningGoals{ds: ds, now: time.Now}
}

func WeekStart(t time.Time) time.Time {
	t = t.UTC()
	d := (int(t.Weekday()) + 6) % 7
	return time.Date(t.Year(), t.Month(), t.Day()-d, 0, 0, 0, 0, time.UTC)
}

func (s *listeningGoals) status(ctx context.Context, g model.ListeningGoal) (*GoalStatus, error) {
	ws := WeekStart(s.now())
	secs, err := s.ds.ListeningGoal().ListenedSeconds(ctx, g.UserID, ws, ws.AddDate(0, 0, 7))
	if err != nil {
		return nil, err
	}
	listened := int(secs / 60)
	return &GoalStatus{UserName: g.UserName, WeeklyMinutes: g.WeeklyMinutes, ListenedMinutes: listened, WeekStart: ws, Reached: listened >= g.WeeklyMinutes}, nil
}

func (s *listeningGoals) Get(ctx context.Context, userID string) (*GoalStatus, error) {
	g, err := s.ds.ListeningGoal().Get(ctx, userID)
	if err != nil {
		return nil, err
	}
	return s.status(ctx, *g)
}

func (s *listeningGoals) Set(ctx context.Context, userID string, weeklyMinutes int) (*GoalStatus, error) {
	if weeklyMinutes < 1 || weeklyMinutes > MaxWeeklyMinutes {
		return nil, ErrInvalidGoal
	}
	if err := s.ds.ListeningGoal().Put(ctx, &model.ListeningGoal{UserID: userID, WeeklyMinutes: weeklyMinutes}); err != nil {
		return nil, err
	}
	return s.Get(ctx, userID)
}

func (s *listeningGoals) Delete(ctx context.Context, userID string) error {
	return s.ds.ListeningGoal().Delete(ctx, userID)
}

func (s *listeningGoals) All(ctx context.Context) ([]GoalStatus, error) {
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
