// API de autorização de brinquedo, exclusivamente local; sem credenciais reais.
package main

import (
	"encoding/json"
	"fmt"
	"log"
	"net"
	"net/http"
	"os"
	"strings"
	"time"
)

const read = "reservation:read"
const challenge = `Bearer realm="lab"`
const deniedScope = challenge + `, error="insufficient_scope", scope="reservation:read"`

type principal struct{ subject, scope string }
type reservation struct{ owner, seat string }

var tokens = map[string]principal{
	"lab-alice-read":    {"alice", read},
	"lab-bob-read":      {"bob", read},
	"lab-alice-write":   {"alice", "reservation:write"},
	"lab-alice-unknown": {"alice", "reservation:unknown"},
}
var reservations = map[string]reservation{"r-1": {"alice", "A-12"}, "r-2": {"bob", "B-2"}}

func authenticate(h http.Header) (principal, bool) {
	values := h.Values("Authorization")
	if len(values) != 1 {
		return principal{}, false
	}
	for _, c := range values[0] {
		if c > 127 {
			return principal{}, false
		}
	}
	fields := strings.Fields(values[0])
	if len(fields) != 2 || !strings.EqualFold(fields[0], "Bearer") {
		return principal{}, false
	}
	p, ok := tokens[fields[1]]
	return p, ok
}

func reply(w http.ResponseWriter, status int, body map[string]string, authHeader string) {
	w.Header().Set("Content-Type", "application/json")
	w.Header().Set("Cache-Control", "no-store")
	if authHeader != "" {
		w.Header().Set("WWW-Authenticate", authHeader)
	}
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(body)
}

func getReservation(w http.ResponseWriter, r *http.Request) {
	p, ok := authenticate(r.Header)
	if !ok {
		reply(w, 401, map[string]string{"error": "unauthenticated"}, challenge)
		return
	}
	if p.scope != read {
		reply(w, 403, map[string]string{"error": "forbidden"}, deniedScope)
		return
	}
	id := r.PathValue("id")
	row, ok := reservations[id] // Só após autenticação e escopo.
	if !ok || row.owner != p.subject {
		reply(w, 404, map[string]string{"error": "not_found"}, "")
		return
	}
	reply(w, 200, map[string]string{"id": id, "seat": row.seat}, "")
}

func main() {
	port := os.Getenv("PORT")
	if port == "" {
		port = "8202"
	}
	listener, err := net.Listen("tcp", "127.0.0.1:"+port)
	if err != nil {
		log.Fatal(err)
	}
	mux := http.NewServeMux()
	mux.HandleFunc("GET /v1/reservations/{id}", getReservation)
	server := http.Server{Handler: mux, ReadHeaderTimeout: 3 * time.Second}
	fmt.Printf("PORT=%d\n", listener.Addr().(*net.TCPAddr).Port)
	log.Fatal(server.Serve(listener))
}
