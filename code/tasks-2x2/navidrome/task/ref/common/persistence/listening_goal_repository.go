package persistence

import (
	"context"
	"time"

	. "github.com/Masterminds/squirrel"
	"github.com/navidrome/navidrome/model"
	"github.com/pocketbase/dbx"
)

type listeningGoalRepository struct {
	sqlRepository
}

func NewListeningGoalRepository(db dbx.Builder) model.ListeningGoalRepository {
	r := &listeningGoalRepository{}
	r.db = db
	r.tableName = "listening_goal"
	return r
}

type dbListeningGoal struct {
	UserID        string    `db:"user_id"`
	UserName      string    `db:"user_name"`
	WeeklyMinutes int       `db:"weekly_minutes"`
	UpdatedAt     time.Time `db:"updated_at"`
}

func (g dbListeningGoal) toModel() model.ListeningGoal {
	return model.ListeningGoal{UserID: g.UserID, UserName: g.UserName, WeeklyMinutes: g.WeeklyMinutes, UpdatedAt: g.UpdatedAt}
}

func (r *listeningGoalRepository) selectGoals() SelectBuilder {
	return Select("listening_goal.user_id", "user.user_name", "listening_goal.weekly_minutes", "listening_goal.updated_at").
		From(r.tableName).Join("user on user.id = listening_goal.user_id")
}

func (r *listeningGoalRepository) Get(ctx context.Context, userID string) (*model.ListeningGoal, error) {
	var row dbListeningGoal
	if err := r.queryOne(ctx, r.selectGoals().Where(Eq{"listening_goal.user_id": userID}), &row); err != nil {
		return nil, err
	}
	g := row.toModel()
	return &g, nil
}

func (r *listeningGoalRepository) Put(ctx context.Context, goal *model.ListeningGoal) error {
	goal.UpdatedAt = time.Now()
	ins := Insert(r.tableName).Columns("user_id", "weekly_minutes", "updated_at").
		Values(goal.UserID, goal.WeeklyMinutes, goal.UpdatedAt).
		Suffix("on conflict(user_id) do update set weekly_minutes = excluded.weekly_minutes, updated_at = excluded.updated_at")
	_, err := r.executeSQL(ctx, ins)
	return err
}

func (r *listeningGoalRepository) Delete(ctx context.Context, userID string) error {
	n, err := r.executeSQL(ctx, Delete(r.tableName).Where(Eq{"user_id": userID}))
	if err != nil {
		return err
	}
	if n == 0 {
		return model.ErrNotFound
	}
	return nil
}

func (r *listeningGoalRepository) GetAll(ctx context.Context) (model.ListeningGoals, error) {
	var rows []dbListeningGoal
	if err := r.queryAll(ctx, r.selectGoals().OrderBy("user.user_name"), &rows); err != nil {
		return nil, err
	}
	res := make(model.ListeningGoals, len(rows))
	for i, row := range rows {
		res[i] = row.toModel()
	}
	return res, nil
}

func (r *listeningGoalRepository) ListenedSeconds(ctx context.Context, userID string, from, to time.Time) (int64, error) {
	sel := Select("coalesce(sum(cast(media_file.duration as integer)), 0) as total").
		From("scrobbles").Join("media_file on media_file.id = scrobbles.media_file_id").
		Where(And{Eq{"scrobbles.user_id": userID}, GtOrEq{"scrobbles.submission_time": from.Unix()}, Lt{"scrobbles.submission_time": to.Unix()}})
	var res struct {
		Total int64 `db:"total"`
	}
	if err := r.queryOne(ctx, sel, &res); err != nil {
		return 0, err
	}
	return res.Total, nil
}
