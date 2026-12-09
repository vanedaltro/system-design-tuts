// Gateway HTTP didático, não exposto à rede.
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
	"net"
	"net/http"
	"net/http/httputil"
	"net/url"
	"strconv"
	"time"
)

const route = "/v1/tickets/generate"

func fail(w http.ResponseWriter, code int, message string) {
	w.Header().Set("Content-Type", "application/json")
	w.Header().Set("Cache-Control", "no-store")
	w.WriteHeader(code)
	_ = json.NewEncoder(w).Encode(map[string]string{"error": message})
}

func main() {
	upstreamPort := flag.Int("upstream-port", 8211, "porta da API Python local")
	port := flag.Int("port", 8210, "porta loopback do gateway; 0 escolhe uma efêmera")
	flag.Parse()
	if flag.NArg() != 0 || *upstreamPort < 1 || *upstreamPort > 65535 || *port < 0 || *port > 65535 {
		log.Fatal("portas locais inválidas")
	}
	dst := &url.URL{Scheme: "http", Host: "127.0.0.1:" + strconv.Itoa(*upstreamPort)}
	transport := http.DefaultTransport.(*http.Transport).Clone()
	transport.Proxy = nil
	proxy := &httputil.ReverseProxy{
		Transport: transport,
		Rewrite: func(p *httputil.ProxyRequest) {
			p.SetURL(dst)
			p.Out.Header.Del("X-Lab-Namespace") // jamais estabelece identidade
		},
		ErrorHandler: func(w http.ResponseWriter, r *http.Request, err error) {
			if errors.Is(r.Context().Err(), context.DeadlineExceeded) {
				fail(w, 504, "upstream_timeout")
				return
			}
			fail(w, 502, "upstream_error")
		},
	}
	handler := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Host != "" || r.URL.EscapedPath() != route || r.URL.RawQuery != "" {
			fail(w, 404, "not_found")
			return
		}
		if r.Method != http.MethodPost {
			w.Header().Set("Allow", "POST")
			fail(w, 405, "method_not_allowed")
			return
		}
		defer r.Body.Close()
		body, err := io.ReadAll(http.MaxBytesReader(w, r.Body, 16*1024))
		if err != nil {
			var size *http.MaxBytesError
			if errors.As(err, &size) {
				fail(w, 413, "too_large")
			} else {
				fail(w, 400, "bad_request")
			}
			return
		}
		r.Body = io.NopCloser(bytes.NewReader(body))
		r.ContentLength = int64(len(body))
		r.TransferEncoding = nil
		ctx, cancel := context.WithTimeout(r.Context(), 4*time.Second)
		defer cancel()
		proxy.ServeHTTP(w, r.WithContext(ctx))
	})

	listener, err := net.Listen("tcp", "127.0.0.1:"+strconv.Itoa(*port))
	if err != nil {
		log.Fatal(err)
	}
	fmt.Printf("PORT=%d\n", listener.Addr().(*net.TCPAddr).Port)
	server := &http.Server{Handler: handler, ReadHeaderTimeout: 3 * time.Second, ReadTimeout: 5 * time.Second}
	log.Fatal(server.Serve(listener))
}
