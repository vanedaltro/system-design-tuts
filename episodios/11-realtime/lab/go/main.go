// Proxy apenas de leitura para SSE e snapshot, no loopback do laboratório.
package main

import (
	"context"
	"encoding/json"
	"flag"
	"fmt"
	"log"
	"net"
	"net/http"
	"net/http/httputil"
	"net/url"
	"regexp"
	"strconv"
	"time"
)

var route = regexp.MustCompile(`^/v1/shows/(a|b)/(snapshot|events)$`)

func fail(w http.ResponseWriter, code int, message string) {
	w.Header().Set("Content-Type", "application/json")
	w.Header().Set("Cache-Control", "no-store")
	w.WriteHeader(code)
	_ = json.NewEncoder(w).Encode(map[string]string{"error": message})
}

func main() {
	port := flag.Int("port", 8220, "porta loopback; 0 escolhe uma porta efêmera")
	upstream := flag.Int("upstream-port", 8221, "porta loopback do Python")
	flag.Parse()
	if flag.NArg() != 0 || *port < 0 || *port > 65535 || *upstream < 1 || *upstream > 65535 {
		log.Fatal("portas locais inválidas")
	}
	dst := &url.URL{Scheme: "http", Host: "127.0.0.1:" + strconv.Itoa(*upstream)}
	transport := http.DefaultTransport.(*http.Transport).Clone()
	transport.Proxy = nil
	proxy := &httputil.ReverseProxy{
		Transport:     transport,
		FlushInterval: -1,
		Rewrite: func(p *httputil.ProxyRequest) {
			p.SetURL(dst) // Last-Event-ID segue como cabeçalho fim a fim.
		},
	}
	handler := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Host != "" || !route.MatchString(r.URL.EscapedPath()) {
			fail(w, 404, "not_found")
			return
		}
		if r.Method != http.MethodGet {
			w.Header().Set("Allow", "GET")
			fail(w, 405, "method_not_allowed")
			return
		}
		if r.ContentLength != 0 {
			fail(w, 400, "unexpected_body")
			return
		}
		ctx, cancel := context.WithTimeout(r.Context(), 12*time.Second)
		defer cancel()
		proxy.ServeHTTP(w, r.WithContext(ctx))
	})
	listener, err := net.Listen("tcp", "127.0.0.1:"+strconv.Itoa(*port))
	if err != nil {
		log.Fatal(err)
	}
	fmt.Printf("PORT=%d\n", listener.Addr().(*net.TCPAddr).Port)
	srv := &http.Server{Handler: handler, ReadHeaderTimeout: 3 * time.Second}
	log.Fatal(srv.Serve(listener))
}
