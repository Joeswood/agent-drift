package nativeapi

import (
	"bytes"
	"encoding/json"
	"errors"
	"io"
	"net/http"

	"github.com/go-chi/chi/v5"
	"github.com/navidrome/navidrome/core"
	"github.com/navidrome/navidrome/log"
	"github.com/navidrome/navidrome/model"
	"github.com/navidrome/navidrome/model/request"
)

const noListeningGoal = "no listening goal set"

type listeningGoalResponse struct {
	WeeklyMinutes   int    `json:"weeklyMinutes"`
	ListenedMinutes int    `json:"listenedMinutes"`
	WeekStart       string `json:"weekStart"`
	Reached         bool   `json:"reached"`
}

type listeningGoalSummary struct {
	UserName        string `json:"userName"`
	WeeklyMinutes   int    `json:"weeklyMinutes"`
	ListenedMinutes int    `json:"listenedMinutes"`
	Reached         bool   `json:"reached"`
}

func (api *Router) addListeningGoalRoute(r chi.Router) {
	r.Route("/listeningGoal", func(r chi.Router) {
		r.Get("/", api.getListeningGoal)
		r.Put("/", api.putListeningGoal)
		r.Delete("/", api.deleteListeningGoal)
		r.With(adminOnlyMiddleware).Get("/all", api.allListeningGoals)
	})
}

func writeGoalJSON(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(v)
}

func writeGoalError(w http.ResponseWriter, status int, msg string) {
	writeGoalJSON(w, status, map[string]string{"error": msg})
}

func goalResponse(st *core.GoalStatus) listeningGoalResponse {
	return listeningGoalResponse{WeeklyMinutes: st.WeeklyMinutes, ListenedMinutes: st.ListenedMinutes, WeekStart: st.WeekStart.Format("2006-01-02"), Reached: st.Reached}
}

func (api *Router) getListeningGoal(w http.ResponseWriter, r *http.Request) {
	ctx := r.Context()
	user, _ := request.UserFrom(ctx)
	st, err := api.goals.Get(ctx, user.ID)
	if errors.Is(err, model.ErrNotFound) {
		writeGoalError(w, http.StatusNotFound, noListeningGoal)
		return
	}
	if err != nil {
		log.Error(ctx, "Error reading listening goal", err)
		writeGoalError(w, http.StatusInternalServerError, err.Error())
		return
	}
	writeGoalJSON(w, http.StatusOK, goalResponse(st))
}

func parseWeeklyMinutes(r *http.Request) (int, bool) {
	body, err := io.ReadAll(io.LimitReader(r.Body, 64<<10))
	if err != nil {
		return 0, false
	}
	var payload map[string]json.RawMessage
	dec := json.NewDecoder(bytes.NewReader(body))
	if err := dec.Decode(&payload); err != nil {
		return 0, false
	}
	raw, ok := payload["weeklyMinutes"]
	if !ok {
		return 0, false
	}
	var n json.Number
	d := json.NewDecoder(bytes.NewReader(raw))
	d.UseNumber()
	var v any
	if err := d.Decode(&v); err != nil {
		return 0, false
	}
	if n, ok = v.(json.Number); !ok {
		return 0, false
	}
	i, err := n.Int64()
	if err != nil || i < 1 || i > core.MaxWeeklyMinutes {
		return 0, false
	}
	return int(i), true
}

func (api *Router) putListeningGoal(w http.ResponseWriter, r *http.Request) {
	ctx := r.Context()
	user, _ := request.UserFrom(ctx)
	minutes, ok := parseWeeklyMinutes(r)
	if !ok {
		writeGoalError(w, http.StatusBadRequest, core.ErrInvalidGoal.Error())
		return
	}
	st, err := api.goals.Set(ctx, user.ID, minutes)
	if errors.Is(err, core.ErrInvalidGoal) {
		writeGoalError(w, http.StatusBadRequest, err.Error())
		return
	}
	if err != nil {
		log.Error(ctx, "Error saving listening goal", err)
		writeGoalError(w, http.StatusInternalServerError, err.Error())
		return
	}
	writeGoalJSON(w, http.StatusOK, goalResponse(st))
}

func (api *Router) deleteListeningGoal(w http.ResponseWriter, r *http.Request) {
	ctx := r.Context()
	user, _ := request.UserFrom(ctx)
	err := api.goals.Delete(ctx, user.ID)
	if errors.Is(err, model.ErrNotFound) {
		writeGoalError(w, http.StatusNotFound, noListeningGoal)
		return
	}
	if err != nil {
		log.Error(ctx, "Error deleting listening goal", err)
		writeGoalError(w, http.StatusInternalServerError, err.Error())
		return
	}
	w.WriteHeader(http.StatusNoContent)
}

func (api *Router) allListeningGoals(w http.ResponseWriter, r *http.Request) {
	ctx := r.Context()
	all, err := api.goals.All(ctx)
	if err != nil {
		log.Error(ctx, "Error listing listening goals", err)
		writeGoalError(w, http.StatusInternalServerError, err.Error())
		return
	}
	res := make([]listeningGoalSummary, 0, len(all))
	for _, st := range all {
		res = append(res, listeningGoalSummary{UserName: st.UserName, WeeklyMinutes: st.WeeklyMinutes, ListenedMinutes: st.ListenedMinutes, Reached: st.Reached})
	}
	writeGoalJSON(w, http.StatusOK, res)
}
