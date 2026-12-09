// Gateway local didático para a API de reservas. Não é um gateway de produção.
package main

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"log"
	"math"
	"net"
	"net/http"
	"net/http/httputil"
	"net/url"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"time"
)

const (
	defaultTarget = "http://127.0.0.1:8101"
	reservations  = "/v1/reservations"
	requestID     = "X-Request-ID"
	maxRequest    = 16 << 10
	maxResponse   = 64 << 10
)

func parseUpstream(raw string) (*url.URL, error) {
	u, err := url.Parse(raw)
	if err != nil {
		return nil, fmt.Errorf("URL de upstream inválida")
	}
	ip := net.ParseIP(u.Hostname())
	port, portErr := strconv.Atoi(u.Port())
	if u.Scheme != "http" || ip == nil || !ip.IsLoopback() ||
		portErr != nil || port < 1 || port > 65535 ||
		u.User != nil || u.RawQuery != "" || u.ForceQuery || u.Fragment != "" ||
		(u.Path != "" && u.Path != "/") || u.RawPath != "" {
		return nil, fmt.Errorf("use um upstream HTTP loopback literal com porta, por exemplo %s", defaultTarget)
	}
	u.Path = "" // SetURL preservará o caminho permitido da requisição.
	return u, nil
}

// Retorna o único método aceito para uma rota ou vazio se ela não existe.
func allowedMethod(u *url.URL) string {
	if u.IsAbs() || u.Host != "" || u.EscapedPath() != u.Path {
		return ""
	}
	if u.Path == reservations {
		return http.MethodPost
	}
	id, ok := strings.CutPrefix(u.Path, reservations+"/")
	if !ok || id == "" {
		return ""
	}
	for _, c := range id {
		if !(c >= 'a' && c <= 'z' || c >= 'A' && c <= 'Z' ||
			c >= '0' && c <= '9' || c == '-' || c == '_') {
			return ""
		}
	}
	return http.MethodGet
}

type tokenBucket struct {
	mu     sync.Mutex
	tokens float64
	burst  float64
	rate   float64 // tokens por segundo
	last   time.Time
	now    func() time.Time
}

func newTokenBucket(rate float64, burst int, now func() time.Time) *tokenBucket {
	return &tokenBucket{tokens: float64(burst), burst: float64(burst), rate: rate, last: now(), now: now}
}

// Retorna zero se aceito, ou segundos para Retry-After se rejeitado.
func (b *tokenBucket) take() string {
	b.mu.Lock()
	defer b.mu.Unlock()
	now := b.now()
	b.tokens = math.Min(b.burst, b.tokens+now.Sub(b.last).Seconds()*b.rate)
	b.last = now
	if b.tokens >= 1 {
		b.tokens--
		return ""
	}
	return strconv.FormatFloat(math.Max(1, math.Ceil((1-b.tokens)/b.rate)), 'f', 0, 64)
}

func writeError(w http.ResponseWriter, status int, code string) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(map[string]string{"error": code})
}

func gateway(upstream *url.URL, timeout time.Duration, bucket *tokenBucket) http.Handler {
	transport := http.DefaultTransport.(*http.Transport).Clone()
	transport.Proxy = nil // O destino loopback nunca sai por um proxy do ambiente.
	proxy := &httputil.ReverseProxy{
		Transport: transport,
		Rewrite: func(p *httputil.ProxyRequest) {
			p.SetURL(upstream)
			p.Out.Header.Set(requestID, p.In.Header.Get(requestID))
			// Idempotency-Key segue como cabeçalho fim a fim. O backend decide
			// se é obrigatório e como persistir a idempotência.
		},
		ModifyResponse: func(r *http.Response) error {
			defer r.Body.Close()
			body, err := io.ReadAll(io.LimitReader(r.Body, maxResponse+1))
			if err != nil {
				return err
			}
			if len(body) > maxResponse {
				return fmt.Errorf("resposta do upstream acima do limite")
			}
			r.Body = io.NopCloser(bytes.NewReader(body))
			r.Header.Del(requestID) // Somente o identificador do gateway sai para o cliente.
			// O Location do backend, de preferência relativo, é preservado.
			return nil
		},
		ErrorHandler: func(w http.ResponseWriter, r *http.Request, err error) {
			var netErr net.Error
			if errors.Is(r.Context().Err(), context.DeadlineExceeded) ||
				errors.Is(err, context.DeadlineExceeded) ||
				(errors.As(err, &netErr) && netErr.Timeout()) {
				writeError(w, http.StatusGatewayTimeout, "upstream_timeout")
				return
			}
			writeError(w, http.StatusBadGateway, "upstream_error")
		},
	}
	var counter atomic.Uint64
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		id := fmt.Sprintf("lab-%06d", counter.Add(1))
		w.Header().Set(requestID, id)
		method := allowedMethod(r.URL)
		if method == "" {
			writeError(w, http.StatusNotFound, "route_not_found")
			return
		}
		if r.Method != method {
			w.Header().Set("Allow", method)
			writeError(w, http.StatusMethodNotAllowed, "method_not_allowed")
			return
		}
		if r.Method == http.MethodGet && r.ContentLength != 0 {
			writeError(w, http.StatusBadRequest, "get_body_not_allowed")
			return
		}
		if bucket != nil {
			if wait := bucket.take(); wait != "" {
				w.Header().Set("Retry-After", wait)
				writeError(w, http.StatusTooManyRequests, "rate_limited")
				return
			}
		}
		if r.Method == http.MethodPost {
			defer r.Body.Close()
			body, err := io.ReadAll(http.MaxBytesReader(w, r.Body, maxRequest))
			var sizeErr *http.MaxBytesError
			if errors.As(err, &sizeErr) {
				writeError(w, http.StatusRequestEntityTooLarge, "body_too_large")
				return
			}
			if err != nil {
				writeError(w, http.StatusBadRequest, "body_read_error")
				return
			}
			r.Body = io.NopCloser(bytes.NewReader(body))
			r.ContentLength = int64(len(body))
		}
		r.Header.Set(requestID, id)
		ctx, cancel := context.WithTimeout(r.Context(), timeout)
		defer cancel()
		proxy.ServeHTTP(w, r.WithContext(ctx))
	})
}

func main() {
	listenPort := flag.Int("listen-port", 8100, "porta no loopback; 0 escolhe uma porta efêmera")
	rawTarget := flag.String("upstream", defaultTarget, "URL HTTP loopback fixa do backend")
	timeout := flag.Duration("timeout", 2*time.Second, "prazo para a resposta do upstream")
	rate := flag.Float64("rate", 0, "taxa global por segundo; zero desativa o limite")
	burst := flag.Int("burst", 2, "capacidade do balde de tokens")
	flag.Parse()

	upstream, err := parseUpstream(*rawTarget)
	if err != nil {
		log.Fatal(err)
	}
	if *listenPort < 0 || *listenPort > 65535 {
		log.Fatal("porta local inválida")
	}
	if flag.NArg() != 0 || *timeout <= 0 || *rate < 0 || math.IsNaN(*rate) ||
		math.IsInf(*rate, 0) || (*rate > 0 && *rate < .001) || *burst < 1 {
		log.Fatal("parâmetros inválidos: timeout > 0, rate 0 ou >= 0,001, burst >= 1")
	}
	var bucket *tokenBucket
	if *rate > 0 {
		bucket = newTokenBucket(*rate, *burst, time.Now)
	}
	listener, err := net.Listen("tcp", "127.0.0.1:"+strconv.Itoa(*listenPort))
	if err != nil {
		log.Fatal(err)
	}
	defer listener.Close()
	server := &http.Server{
		Addr:              listener.Addr().String(),
		Handler:           gateway(upstream, *timeout, bucket),
		ReadHeaderTimeout: 3 * time.Second,
		ReadTimeout:       5 * time.Second,
		IdleTimeout:       15 * time.Second,
	}
	fmt.Printf("GATEWAY_PORT=%d\n", listener.Addr().(*net.TCPAddr).Port)
	log.Printf("Gateway local em http://%s → %s", listener.Addr(), upstream)
	if err := server.Serve(listener); err != nil && !errors.Is(err, http.ErrServerClosed) {
		log.Fatal(err)
	}
}
