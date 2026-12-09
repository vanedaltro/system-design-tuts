package main

import (
	"context"
	"errors"
	"log"
	"net/http"
	"os"
	"reflect"
	"time"

	"github.com/danielgtaylor/huma/v2"
	"github.com/danielgtaylor/huma/v2/adapters/humago"
)

type healthBody struct {
	Status string `json:"status" example:"ok"`
}

type healthOutput struct {
	Release string `header:"X-Lab-Version"`
	Body    healthBody
}

type seatInput struct {
	ID string `path:"id" doc:"Identificador do assento" example:"12"`
}

type seatBody struct {
	SeatID    string `json:"seat_id" example:"12"`
	Available bool   `json:"available" example:"true"`
}

type seatOutput struct {
	Body seatBody
}

// Preserva o JSON de erro do contrato, em vez do Problem Details padrão.
type seatNotFound struct {
	Code string `json:"error" example:"seat_not_found"`
}

func (e seatNotFound) Error() string  { return e.Code }
func (e seatNotFound) GetStatus() int { return http.StatusNotFound }

func router() http.Handler {
	mux := http.NewServeMux()
	config := huma.DefaultConfig("API de assentos", "1.0.0")
	// Remove campos $schema e cabeçalhos Link das respostas, só neste serviço.
	config.CreateHooks = nil
	config.SchemasPath = ""
	api := humago.New(mux, config)

	huma.Get(api, "/healthz", func(_ context.Context, _ *struct{}) (*healthOutput, error) {
		release := os.Getenv("LAB_RELEASE")
		if release == "" {
			release = "local"
		}
		return &healthOutput{Release: release, Body: healthBody{Status: "ok"}}, nil
	})

	huma.Register(api, huma.Operation{
		OperationID: "get-seat",
		Method:      http.MethodGet,
		Path:        "/v1/seats/{id}",
		Summary:     "Consulta a disponibilidade de um assento",
		Responses: map[string]*huma.Response{
			"404": {
				Description: "Assento não encontrado",
				Content: map[string]*huma.MediaType{
					"application/json": {
						Schema: huma.SchemaFromType(api.OpenAPI().Components.Schemas, reflect.TypeFor[seatNotFound]()),
					},
				},
			},
		},
	}, func(_ context.Context, input *seatInput) (*seatOutput, error) {
		if input.ID != "12" {
			return nil, seatNotFound{Code: "seat_not_found"}
		}
		return &seatOutput{Body: seatBody{SeatID: input.ID, Available: true}}, nil
	})

	return mux
}

func main() {
	port := os.Getenv("PORT")
	if port == "" {
		port = "8080"
	}
	srv := &http.Server{Addr: os.Getenv("BIND_HOST") + ":" + port, Handler: router(), ReadHeaderTimeout: 5 * time.Second}
	if err := srv.ListenAndServe(); err != nil && !errors.Is(err, http.ErrServerClosed) {
		log.Fatal(err)
	}
}
