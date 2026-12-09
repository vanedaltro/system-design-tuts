package main

import (
	"encoding/json"
	"mime"
	"net/http"
	"net/http/httptest"
	"reflect"
	"strings"
	"testing"
)

func TestRoutes(t *testing.T) {
	mux := router()
	for _, tc := range []struct {
		path string
		code int
		body map[string]any
	}{
		{"/healthz", 200, map[string]any{"status": "ok"}},
		{"/v1/seats/12", 200, map[string]any{"seat_id": "12", "available": true}},
		{"/v1/seats/13", 404, map[string]any{"error": "seat_not_found"}},
		{"/v1/seats/012", 404, map[string]any{"error": "seat_not_found"}},
		{"/v1/seats/outro", 404, map[string]any{"error": "seat_not_found"}},
	} {
		t.Run(tc.path, func(t *testing.T) {
			w := httptest.NewRecorder()
			mux.ServeHTTP(w, httptest.NewRequest(http.MethodGet, tc.path, nil))
			if w.Code != tc.code {
				t.Fatalf("status = %d, esperado %d; resposta %q", w.Code, tc.code, w.Body)
			}
			media, _, err := mime.ParseMediaType(w.Header().Get("Content-Type"))
			if err != nil || media != "application/json" {
				t.Fatalf("Content-Type inesperado: %s", w.Header().Get("Content-Type"))
			}
			if link := w.Header().Get("Link"); link != "" {
				t.Fatalf("Link inesperado: %s", link)
			}
			var got map[string]any
			if err := json.Unmarshal(w.Body.Bytes(), &got); err != nil {
				t.Fatal(err)
			}
			if !reflect.DeepEqual(got, tc.body) {
				t.Fatalf("JSON = %v, esperado %v", got, tc.body)
			}
		})
	}
}

func TestOpenAPI(t *testing.T) {
	w := httptest.NewRecorder()
	router().ServeHTTP(w, httptest.NewRequest(http.MethodGet, "/openapi.json", nil))
	if w.Code != 200 {
		t.Fatalf("status = %d; resposta %q", w.Code, w.Body)
	}
	var spec struct {
		OpenAPI string `json:"openapi"`
		Paths   map[string]struct {
			Get *struct {
				Parameters []struct {
					Name, In string
					Required bool
					Schema   struct{ Type string }
				}
				Responses map[string]struct {
					Content map[string]struct {
						Schema json.RawMessage
					}
				}
			}
		}
	}
	if err := json.Unmarshal(w.Body.Bytes(), &spec); err != nil {
		t.Fatal(err)
	}
	if !strings.HasPrefix(spec.OpenAPI, "3.") {
		t.Fatalf("versão OpenAPI inesperada: %q", spec.OpenAPI)
	}
	health := spec.Paths["/healthz"].Get
	seat := spec.Paths["/v1/seats/{id}"].Get
	if health == nil || seat == nil {
		t.Fatalf("OpenAPI sem os dois GETs: %v", spec.Paths)
	}
	if len(seat.Parameters) != 1 {
		t.Fatalf("parâmetros inesperados: %v", seat.Parameters)
	}
	p := seat.Parameters[0]
	if p.Name != "id" || p.In != "path" || !p.Required || p.Schema.Type != "string" {
		t.Fatalf("parâmetro id não é texto obrigatório no caminho: %+v", p)
	}
	for _, status := range []string{"200", "404"} {
		if len(seat.Responses[status].Content["application/json"].Schema) == 0 {
			t.Fatalf("OpenAPI sem schema JSON para status %s", status)
		}
	}
	if !strings.Contains(string(seat.Responses["404"].Content["application/json"].Schema), `"error"`) {
		t.Fatalf("OpenAPI 404 não documenta campo error: %s", seat.Responses["404"].Content["application/json"].Schema)
	}
}
