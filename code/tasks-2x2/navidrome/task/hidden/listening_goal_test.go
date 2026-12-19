package hidden

import (
	"fmt"
	"testing"
	"time"
)

const badGoal = "goal must be between 1 and 10080"
const noGoal = "no listening goal set"

func weekStart(now time.Time) time.Time {
	now = now.UTC()
	d := (int(now.Weekday()) + 6) % 7
	return time.Date(now.Year(), now.Month(), now.Day()-d, 0, 0, 0, 0, time.UTC)
}

func field(t *testing.T, r resp, k string) any {
	t.Helper()
	m, ok := r.body.(map[string]any)
	if !ok {
		t.Fatalf("body is not an object: %d %s", r.status, r.raw)
	}
	return m[k]
}

func scrobblesFor(secs, minutes int) int {
	n := 0
	for n*secs < minutes*60 && n < 1000 {
		n++
	}
	return n
}

func TestGoalSetGetValidate(t *testing.T) {
	s := startServer(t, "", "", nil)
	tok := s.createAdmin("admin", "adminpass")
	if r := s.do("GET", "/api/listeningGoal", tok, nil); r.status != 404 || field(t, r, "error") != noGoal {
		t.Fatalf("GET before set: %d %s", r.status, r.raw)
	}
	for _, bad := range []any{map[string]any{"weeklyMinutes": 0}, map[string]any{"weeklyMinutes": 10081}, map[string]any{"weeklyMinutes": -5}, map[string]any{"weeklyMinutes": "60"}, map[string]any{"weeklyMinutes": 1.5}, map[string]any{"weeklyMinutes": nil}, map[string]any{}, "not json"} {
		if r := s.do("PUT", "/api/listeningGoal", tok, bad); r.status != 400 || field(t, r, "error") != badGoal {
			t.Fatalf("PUT %v: %d %s", bad, r.status, r.raw)
		}
	}
	if r := s.do("GET", "/api/listeningGoal", tok, nil); r.status != 404 {
		t.Fatalf("GET after rejected PUTs: %d %s", r.status, r.raw)
	}
	ws := weekStart(time.Now()).Format("2006-01-02")
	r := s.do("PUT", "/api/listeningGoal", tok, map[string]any{"weeklyMinutes": 10080})
	if r.status != 200 || field(t, r, "weeklyMinutes") != float64(10080) || field(t, r, "listenedMinutes") != float64(0) || field(t, r, "reached") != false || field(t, r, "weekStart") != ws {
		t.Fatalf("PUT 10080: %d %s", r.status, r.raw)
	}
	r = s.do("PUT", "/api/listeningGoal", tok, map[string]any{"weeklyMinutes": 1})
	if r.status != 200 || field(t, r, "weeklyMinutes") != float64(1) {
		t.Fatalf("PUT 1: %d %s", r.status, r.raw)
	}
	r = s.do("GET", "/api/listeningGoal", tok, nil)
	if r.status != 200 || field(t, r, "weeklyMinutes") != float64(1) || field(t, r, "listenedMinutes") != float64(0) || field(t, r, "reached") != false || field(t, r, "weekStart") != ws {
		t.Fatalf("GET after update: %d %s", r.status, r.raw)
	}
	for _, m := range []string{"GET", "PUT", "DELETE"} {
		if r := s.do(m, "/api/listeningGoal", "", map[string]any{"weeklyMinutes": 5}); r.status != 401 {
			t.Fatalf("%s without login: %d", m, r.status)
		}
	}
}

func TestGoalProgressFromScrobbles(t *testing.T) {
	s := startServer(t, "", "", nil)
	tok := s.createAdmin("admin", "adminpass")
	id, secs := s.waitScanned("admin", "adminpass")
	if secs <= 0 || secs > 600 {
		t.Fatalf("fixture duration %d", secs)
	}
	ws := weekStart(time.Now())
	s.do("PUT", "/api/listeningGoal", tok, map[string]any{"weeklyMinutes": 2})
	s.scrobble("admin", "adminpass", id, ws.Add(-time.Hour))
	s.scrobble("admin", "adminpass", id, ws.Add(-7*24*time.Hour+time.Hour))
	n := scrobblesFor(secs, 1)
	for i := 0; i < n; i++ {
		s.scrobble("admin", "adminpass", id, ws.Add(time.Duration(i+1)*time.Second))
	}
	want := n * secs / 60
	r := s.do("GET", "/api/listeningGoal", tok, nil)
	if r.status != 200 || field(t, r, "listenedMinutes") != float64(want) || field(t, r, "reached") != (want >= 2) {
		t.Fatalf("progress after %d scrobbles of %ds (want %d min): %d %s", n, secs, want, r.status, r.raw)
	}
	m := scrobblesFor(secs, 2)
	for i := n; i < m; i++ {
		s.scrobble("admin", "adminpass", id, ws.Add(time.Duration(i+1)*time.Second))
	}
	want = m * secs / 60
	r = s.do("GET", "/api/listeningGoal", tok, nil)
	if r.status != 200 || field(t, r, "listenedMinutes") != float64(want) || field(t, r, "reached") != true {
		t.Fatalf("progress after %d scrobbles of %ds (want %d min): %d %s", m, secs, want, r.status, r.raw)
	}
}

func TestGoalPerUser(t *testing.T) {
	s := startServer(t, "", "", nil)
	admin := s.createAdmin("admin", "adminpass")
	s.createUser(admin, "bob", "bobpass")
	bob := s.login("bob", "bobpass")
	id, secs := s.waitScanned("admin", "adminpass")
	ws := weekStart(time.Now())
	if r := s.do("PUT", "/api/listeningGoal", admin, map[string]any{"weeklyMinutes": 100}); r.status != 200 {
		t.Fatalf("admin PUT: %d %s", r.status, r.raw)
	}
	if r := s.do("GET", "/api/listeningGoal", bob, nil); r.status != 404 || field(t, r, "error") != noGoal {
		t.Fatalf("bob GET before set: %d %s", r.status, r.raw)
	}
	if r := s.do("PUT", "/api/listeningGoal", bob, map[string]any{"weeklyMinutes": 30}); r.status != 200 || field(t, r, "weeklyMinutes") != float64(30) {
		t.Fatalf("bob PUT: %d %s", r.status, r.raw)
	}
	n := scrobblesFor(secs, 1)
	for i := 0; i < n; i++ {
		s.scrobble("bob", "bobpass", id, ws.Add(time.Duration(i+1)*time.Second))
	}
	if r := s.do("GET", "/api/listeningGoal", admin, nil); r.status != 200 || field(t, r, "weeklyMinutes") != float64(100) || field(t, r, "listenedMinutes") != float64(0) {
		t.Fatalf("admin GET: %d %s", r.status, r.raw)
	}
	if r := s.do("GET", "/api/listeningGoal", bob, nil); r.status != 200 || field(t, r, "weeklyMinutes") != float64(30) || field(t, r, "listenedMinutes") != float64(n*secs/60) {
		t.Fatalf("bob GET: %d %s", r.status, r.raw)
	}
}

func TestGoalDelete(t *testing.T) {
	s := startServer(t, "", "", nil)
	tok := s.createAdmin("admin", "adminpass")
	if r := s.do("DELETE", "/api/listeningGoal", tok, nil); r.status != 404 || field(t, r, "error") != noGoal {
		t.Fatalf("DELETE before set: %d %s", r.status, r.raw)
	}
	s.do("PUT", "/api/listeningGoal", tok, map[string]any{"weeklyMinutes": 60})
	if r := s.do("DELETE", "/api/listeningGoal", tok, nil); r.status != 204 || r.raw != "" {
		t.Fatalf("DELETE: %d %q", r.status, r.raw)
	}
	if r := s.do("GET", "/api/listeningGoal", tok, nil); r.status != 404 || field(t, r, "error") != noGoal {
		t.Fatalf("GET after DELETE: %d %s", r.status, r.raw)
	}
	if r := s.do("DELETE", "/api/listeningGoal", tok, nil); r.status != 404 {
		t.Fatalf("second DELETE: %d %s", r.status, r.raw)
	}
	if r := s.do("PUT", "/api/listeningGoal", tok, map[string]any{"weeklyMinutes": 45}); r.status != 200 || field(t, r, "weeklyMinutes") != float64(45) {
		t.Fatalf("PUT after DELETE: %d %s", r.status, r.raw)
	}
}

func TestGoalAdminOverview(t *testing.T) {
	s := startServer(t, "", "", nil)
	admin := s.createAdmin("admin", "adminpass")
	s.createUser(admin, "zoe", "zoepass")
	s.createUser(admin, "bob", "bobpass")
	carolID := s.createUser(admin, "carol", "carolpass")
	zoe := s.login("zoe", "zoepass")
	bob := s.login("bob", "bobpass")
	carol := s.login("carol", "carolpass")
	id, secs := s.waitScanned("admin", "adminpass")
	ws := weekStart(time.Now())
	if r := s.do("GET", "/api/listeningGoal/all", admin, nil); r.status != 200 || r.raw == "" {
		t.Fatalf("all before any goal: %d %s", r.status, r.raw)
	} else if arr, ok := r.body.([]any); !ok || len(arr) != 0 {
		t.Fatalf("all before any goal not an empty array: %s", r.raw)
	}
	s.do("PUT", "/api/listeningGoal", zoe, map[string]any{"weeklyMinutes": 1})
	s.do("PUT", "/api/listeningGoal", bob, map[string]any{"weeklyMinutes": 500})
	s.do("PUT", "/api/listeningGoal", carol, map[string]any{"weeklyMinutes": 20})
	n := scrobblesFor(secs, 1)
	for i := 0; i < n; i++ {
		s.scrobble("zoe", "zoepass", id, ws.Add(time.Duration(i+1)*time.Second))
	}
	if r := s.do("GET", "/api/listeningGoal/all", zoe, nil); r.status != 403 {
		t.Fatalf("all as non-admin: %d %s", r.status, r.raw)
	}
	if r := s.do("GET", "/api/listeningGoal/all", "", nil); r.status != 401 {
		t.Fatalf("all without login: %d %s", r.status, r.raw)
	}
	want := []string{
		"bob/500/0/false",
		"carol/20/0/false",
		fmt.Sprintf("zoe/1/%d/%v", n*secs/60, n*secs/60 >= 1),
	}
	check := func(want []string) {
		t.Helper()
		r := s.do("GET", "/api/listeningGoal/all", admin, nil)
		arr, ok := r.body.([]any)
		if r.status != 200 || !ok || len(arr) != len(want) {
			t.Fatalf("all: %d %s (want %v)", r.status, r.raw, want)
		}
		for i, w := range want {
			m, _ := arr[i].(map[string]any)
			got := fmt.Sprintf("%v/%v/%v/%v", m["userName"], m["weeklyMinutes"], m["listenedMinutes"], m["reached"])
			if got != w {
				t.Fatalf("all[%d] = %s, want %s (body %s)", i, got, w, r.raw)
			}
		}
	}
	check(want)
	if r := s.do("DELETE", "/api/user/"+carolID, admin, nil); r.status != 200 && r.status != 204 {
		t.Fatalf("delete carol: %d %s", r.status, r.raw)
	}
	check([]string{want[0], want[2]})
	s.createUser(admin, "carol", "carolpass2")
	carol2 := s.login("carol", "carolpass2")
	if r := s.do("GET", "/api/listeningGoal", carol2, nil); r.status != 404 {
		t.Fatalf("recreated carol sees old goal: %d %s", r.status, r.raw)
	}
}

func TestGoalPersistsAcrossRestart(t *testing.T) {
	s := startServer(t, "", "", nil)
	tok := s.createAdmin("admin", "adminpass")
	s.do("PUT", "/api/listeningGoal", tok, map[string]any{"weeklyMinutes": 300})
	s.stop()
	s2 := startServer(t, s.data, s.music, nil)
	tok2 := s2.login("admin", "adminpass")
	if r := s2.do("GET", "/api/listeningGoal", tok2, nil); r.status != 200 || field(t, r, "weeklyMinutes") != float64(300) {
		t.Fatalf("after restart: %d %s", r.status, r.raw)
	}
}
