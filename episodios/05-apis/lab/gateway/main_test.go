package main

import (
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync/atomic"
	"testing"
	"time"
)

func runRequest(handler http.Handler, method, target string, body io.Reader) *httptest.ResponseRecorder {
	w := httptest.NewRecorder()
	handler.ServeHTTP(w, httptest.NewRequest(method, target, body))
	return w
}

func testGateway(t *testing.T, backend http.HandlerFunc, timeout time.Duration, bucket *tokenBucket) http.Handler {
	t.Helper()
	srv := httptest.NewServer(backend)
	t.Cleanup(srv.Close)
	target, err := parseUpstream(srv.URL)
	if err != nil {
		t.Fatal(err)
	}
	return gateway(target, timeout, bucket)
}

func TestForwardsRequestAndResponse(t *testing.T) {
	type seen struct{ path, method, key, id, body, forwarded string }
	requests := make(chan seen, 1)
	gw := testGateway(t, func(w http.ResponseWriter, r *http.Request) {
		body, _ := io.ReadAll(r.Body)
		requests <- seen{r.URL.Path, r.Method, r.Header.Get("Idempotency-Key"), r.Header.Get(requestID),
			string(body), r.Header.Get("X-Forwarded-For")}
		w.Header().Set("Location", reservations+"/res-12")
		w.Header().Set(requestID, "id-do-backend")
		w.WriteHeader(http.StatusCreated)
		_, _ = io.WriteString(w, `{"id":"res-12"}`)
	}, time.Second, nil)

	req := httptest.NewRequest(http.MethodPost, reservations, strings.NewReader(`{"seat_id":"12"}`))
	req.Header.Set("Idempotency-Key", "tentativa-abc")
	req.Header.Set(requestID, "id-do-cliente")
	req.Header.Set("Connection", requestID)
	req.Header.Set("X-Forwarded-For", "cliente")
	w := httptest.NewRecorder()
	gw.ServeHTTP(w, req)
	if w.Code != 201 || w.Header().Get("Location") != reservations+"/res-12" || w.Body.String() != `{"id":"res-12"}` {
		t.Fatalf("resposta = %d, %v, %q", w.Code, w.Header(), w.Body)
	}
	select {
	case got := <-requests:
		if got != (seen{reservations, "POST", "tentativa-abc", "lab-000001", `{"seat_id":"12"}`, ""}) ||
			len(w.Header().Values(requestID)) != 1 || w.Header().Get(requestID) != got.id {
			t.Fatalf("requisição recebida = %+v; request IDs da resposta = %v", got, w.Header().Values(requestID))
		}
	default:
		t.Fatal("backend não recebeu o pedido")
	}
}

func TestAllowedRoutesAndMethod(t *testing.T) {
	var calls atomic.Int32
	gw := testGateway(t, func(w http.ResponseWriter, r *http.Request) {
		calls.Add(1)
		_, _ = fmt.Fprint(w, r.URL.Path)
	}, time.Second, nil)
	for _, tc := range []struct {
		method, path string
		status       int
		allow        string
	}{
		{"GET", reservations + "/r_12-a", 200, ""},
		{"GET", reservations, 405, "POST"},
		{"POST", reservations + "/12", 405, "GET"},
		{"GET", "/healthz", 404, ""},
		{"GET", reservations + "/12/extra", 404, ""},
		{"GET", reservations + "/%31%32", 404, ""},
		{"GET", reservations + "/..", 404, ""},
		{"POST", "http://127.0.0.1:9999" + reservations, 404, ""},
	} {
		w := runRequest(gw, tc.method, tc.path, nil)
		if w.Code != tc.status || w.Header().Get("Allow") != tc.allow {
			t.Errorf("%s %s = %d Allow %q, esperado %d %q", tc.method, tc.path, w.Code, w.Header().Get("Allow"), tc.status, tc.allow)
		}
	}
	if got := calls.Load(); got != 1 {
		t.Errorf("backend recebeu %d pedidos, esperado 1", got)
	}
}

func TestTokenBucketAndRetryAfter(t *testing.T) {
	now := time.Unix(0, 0)
	bucket := newTokenBucket(2, 2, func() time.Time { return now })
	gw := testGateway(t, func(w http.ResponseWriter, _ *http.Request) {
		w.WriteHeader(200)
	}, time.Second, bucket)
	for _, status := range []int{200, 200, 429} {
		w := runRequest(gw, "GET", reservations+"/12", nil)
		if w.Code != status || (status == 429 && w.Header().Get("Retry-After") != "1") {
			t.Fatalf("status=%d Retry-After=%q, esperado status=%d", w.Code, w.Header().Get("Retry-After"), status)
		}
	}
	now = now.Add(500 * time.Millisecond)
	if w := runRequest(gw, "GET", reservations+"/13", nil); w.Code != 200 {
		t.Fatalf("token não foi reposto: %d", w.Code)
	}
}

func TestTimeoutBeforeHeadersOrBeforeCompleteBody(t *testing.T) {
	for _, sendHeaders := range []bool{false, true} {
		t.Run(fmt.Sprintf("headers=%t", sendHeaders), func(t *testing.T) {
			gw := testGateway(t, func(w http.ResponseWriter, r *http.Request) {
				if sendHeaders {
					_, _ = io.WriteString(w, "{")
					w.(http.Flusher).Flush()
				}
				<-r.Context().Done()
			}, 50*time.Millisecond, nil)
			w := runRequest(gw, "GET", reservations+"/12", nil)
			if w.Code != 504 || w.Body.String() != "{\"error\":\"upstream_timeout\"}\n" {
				t.Fatalf("status=%d, corpo=%q", w.Code, w.Body)
			}
		})
	}
}

func TestBodyLimits(t *testing.T) {
	var calls atomic.Int32
	gw := testGateway(t, func(w http.ResponseWriter, _ *http.Request) {
		calls.Add(1)
		_, _ = io.WriteString(w, strings.Repeat("a", maxResponse+1))
	}, time.Second, nil)
	if w := runRequest(gw, "POST", reservations, strings.NewReader(strings.Repeat("a", maxRequest+1))); w.Code != 413 {
		t.Fatalf("entrada acima do limite: %d", w.Code)
	}
	if w := runRequest(gw, "GET", reservations+"/12", strings.NewReader("{}")); w.Code != 400 {
		t.Fatalf("GET com corpo chegou ao backend: %d", w.Code)
	}
	if w := runRequest(gw, "GET", reservations+"/12", nil); w.Code != 502 {
		t.Fatalf("resposta acima do limite: %d", w.Code)
	}
	if got := calls.Load(); got != 1 {
		t.Fatalf("backend recebeu %d pedidos", got)
	}
}

func TestOnlyLoopbackUpstream(t *testing.T) {
	for _, raw := range []string{defaultTarget, "http://[::1]:8101/"} {
		if _, err := parseUpstream(raw); err != nil {
			t.Errorf("%s: %v", raw, err)
		}
	}
	for _, raw := range []string{"http://example.com:8101", "https://127.0.0.1:8101",
		"http://localhost:8101", "http://127.0.0.1", "http://127.0.0.1:8101/a",
		"http://127.0.0.1:8101/?url=x", "http://u:p@127.0.0.1:8101"} {
		if _, err := parseUpstream(raw); err == nil {
			t.Errorf("aceitou upstream inválido: %s", raw)
		}
	}
}
