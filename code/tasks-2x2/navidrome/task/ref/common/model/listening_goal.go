package model

import (
	"context"
	"time"
)

type ListeningGoal struct {
	UserID        string    `structs:"user_id"`
	UserName      string    `structs:"-"`
	WeeklyMinutes int       `structs:"weekly_minutes"`
	UpdatedAt     time.Time `structs:"updated_at"`
}

type ListeningGoals []ListeningGoal

type ListeningGoalRepository interface {
	Get(ctx context.Context, userID string) (*ListeningGoal, error)
	Put(ctx context.Context, goal *ListeningGoal) error
	Delete(ctx context.Context, userID string) error
	GetAll(ctx context.Context) (ListeningGoals, error)
	ListenedSeconds(ctx context.Context, userID string, from, to time.Time) (int64, error)
}
