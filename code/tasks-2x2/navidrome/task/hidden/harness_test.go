package hidden

import (
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/url"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

type server struct {
	t        *testing.T
	base     string
	data     string
	music    string
	cmd      *exec.Cmd
	out      *bytes.Buffer
	exited   chan struct{}
	adminTok string
}

func freePort(t *testing.T) int {
	l, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	defer l.Close()
	return l.Addr().(*net.TCPAddr).Port
}

func startServer(t *testing.T, data, music string, env map[string]string) *server {
	t.Helper()
	bin := os.Getenv("ND_BIN")
	if bin == "" {
		t.Fatal("ND_BIN not set")
	}
	if data == "" {
		data = t.TempDir()
	}
	if music == "" {
		music = t.TempDir()
		src := os.Getenv("ND_FIXTURE_MP3")
		b, err := os.ReadFile(src)
		if err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(filepath.Join(music, "track.mp3"), b, 0o644); err != nil {
			t.Fatal(err)
		}
	}
	port := freePort(t)
	s := &server{t: t, base: fmt.Sprintf("http://127.0.0.1:%d", port), data: data, music: music, out: &bytes.Buffer{}, exited: make(chan struct{})}
	s.cmd = exec.Command(bin)
	s.cmd.Env = append(os.Environ(),
		"ND_DATAFOLDER="+data, "ND_MUSICFOLDER="+music, "ND_CACHEFOLDER="+filepath.Join(data, "cache"),
		fmt.Sprintf("ND_PORT=%d", port), "ND_ADDRESS=127.0.0.1", "ND_SCANNER_SCANONSTARTUP=true",
		"ND_ENABLESCROBBLEHISTORY=true", "ND_ENABLEINSIGHTSCOLLECTOR=false", "ND_AUTHREQUESTLIMIT=0", "ND_LOGLEVEL=info")
	for k, v := range env {
		s.cmd.Env = append(s.cmd.Env, k+"="+v)
	}
	s.cmd.Stdout, s.cmd.Stderr = s.out, s.out
	if err := s.cmd.Start(); err != nil {
		t.Fatal(err)
	}
	go func() { s.cmd.Wait(); close(s.exited) }()
	deadline := time.Now().Add(60 * time.Second)
	for time.Now().Before(deadline) {
		select {
		case <-s.exited:
			t.Fatalf("server exited before ready:\n%s", tail(s.out.String()))
		default:
		}
		c := http.Client{Timeout: 2 * time.Second, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
		if r, err := c.Get(s.base + "/"); err == nil {
			r.Body.Close()
			t.Cleanup(s.stop)
			return s
		}
		time.Sleep(200 * time.Millisecond)
	}
	s.stop()
	t.Fatalf("server not ready in 60s:\n%s", tail(s.out.String()))
	return nil
}

func tail(s string) string {
	if len(s) > 3000 {
		return s[len(s)-3000:]
	}
	return s
}

func (s *server) stop() {
	select {
	case <-s.exited:
		return
	default:
	}
	s.cmd.Process.Signal(os.Interrupt)
	select {
	case <-s.exited:
	case <-time.After(15 * time.Second):
		s.cmd.Process.Kill()
		<-s.exited
	}
}

type resp struct {
	status int
	body   any
	raw    string
}

func (s *server) do(method, path, tok string, body any) resp {
	s.t.Helper()
	var rd io.Reader
	if body != nil {
		switch b := body.(type) {
		case string:
			rd = strings.NewReader(b)
		default:
			j, _ := json.Marshal(b)
			rd = bytes.NewReader(j)
		}
	}
	req, _ := http.NewRequest(method, s.base+path, rd)
	req.Header.Set("Content-Type", "application/json")
	if tok != "" {
		req.Header.Set("X-ND-Authorization", "Bearer "+tok)
	}
	r, err := (&http.Client{Timeout: 20 * time.Second}).Do(req)
	if err != nil {
		s.t.Fatalf("%s %s: %v", method, path, err)
	}
	defer r.Body.Close()
	raw, _ := io.ReadAll(r.Body)
	out := resp{status: r.StatusCode, raw: string(raw)}
	json.Unmarshal(raw, &out.body)
	return out
}

func (s *server) createAdmin(user, pass string) string {
	r := s.do("POST", "/auth/createAdmin", "", map[string]string{"username": user, "password": pass})
	if r.status != 200 {
		s.t.Fatalf("createAdmin: %d %s", r.status, r.raw)
	}
	return r.body.(map[string]any)["token"].(string)
}

func (s *server) login(user, pass string) string {
	r := s.do("POST", "/auth/login", "", map[string]string{"username": user, "password": pass})
	if r.status != 200 {
		s.t.Fatalf("login %s: %d %s", user, r.status, r.raw)
	}
	return r.body.(map[string]any)["token"].(string)
}

func (s *server) createUser(adminTok, user, pass string) string {
	r := s.do("POST", "/api/user", adminTok, map[string]any{"userName": user, "name": user, "password": pass, "isAdmin": false})
	if r.status != 200 {
		s.t.Fatalf("create user %s: %d %s", user, r.status, r.raw)
	}
	return r.body.(map[string]any)["id"].(string)
}

func (s *server) subsonic(user, pass, view string, q url.Values) map[string]any {
	s.t.Helper()
	if q == nil {
		q = url.Values{}
	}
	q.Set("u", user)
	q.Set("p", pass)
	q.Set("v", "1.16.1")
	q.Set("c", "hidden")
	q.Set("f", "json")
	r := s.do("GET", "/rest/"+view+"?"+q.Encode(), "", nil)
	m, _ := r.body.(map[string]any)
	sr, _ := m["subsonic-response"].(map[string]any)
	if r.status != 200 || sr == nil || sr["status"] != "ok" {
		s.t.Fatalf("subsonic %s: %d %s", view, r.status, r.raw)
	}
	return sr
}

func (s *server) waitScanned(user, pass string) (songID string, seconds int) {
	s.t.Helper()
	deadline := time.Now().Add(90 * time.Second)
	for time.Now().Before(deadline) {
		sr := s.subsonic(user, pass, "search3", url.Values{"query": {""}, "songCount": {"10"}})
		if res, ok := sr["searchResult3"].(map[string]any); ok {
			if songs, ok := res["song"].([]any); ok && len(songs) > 0 {
				song := songs[0].(map[string]any)
				return song["id"].(string), int(song["duration"].(float64))
			}
		}
		time.Sleep(500 * time.Millisecond)
	}
	s.t.Fatalf("library scan found no song in 90s:\n%s", tail(s.out.String()))
	return "", 0
}

func (s *server) scrobble(user, pass, id string, at time.Time) {
	s.subsonic(user, pass, "scrobble", url.Values{"id": {id}, "submission": {"true"}, "time": {fmt.Sprint(at.UnixMilli())}})
}
