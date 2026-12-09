use axum::{
    extract::Path,
    http::{HeaderValue, StatusCode},
    routing::get,
    Json, Router,
};
use serde::Serialize;
use utoipa::{OpenApi, ToSchema};

#[derive(Serialize, ToSchema)]
struct HealthResponse {
    status: &'static str,
}

#[derive(Serialize, ToSchema)]
struct SeatResponse {
    seat_id: &'static str,
    available: bool,
}

#[derive(Serialize, ToSchema)]
struct ErrorResponse {
    error: &'static str,
}

#[utoipa::path(
    get,
    path = "/healthz",
    responses((status = 200, description = "Serviço ativo", body = HealthResponse))
)]
async fn health() -> ([(&'static str, HeaderValue); 1], Json<HealthResponse>) {
    let release = std::env::var("LAB_RELEASE").unwrap_or_default();
    let version = HeaderValue::from_str(if release.is_empty() {
        "local"
    } else {
        &release
    })
    .unwrap_or_else(|_| HeaderValue::from_static("local"));
    (
        [("x-lab-version", version)],
        Json(HealthResponse { status: "ok" }),
    )
}

#[utoipa::path(
    get,
    path = "/v1/seats/{id}",
    params(("id" = String, Path, description = "Identificador do assento")),
    responses(
        (status = 200, description = "Assento encontrado", body = SeatResponse),
        (status = 404, description = "Assento não encontrado", body = ErrorResponse)
    )
)]
async fn seat(
    Path(id): Path<String>,
) -> Result<Json<SeatResponse>, (StatusCode, Json<ErrorResponse>)> {
    if id == "12" {
        Ok(Json(SeatResponse {
            seat_id: "12",
            available: true,
        }))
    } else {
        Err((
            StatusCode::NOT_FOUND,
            Json(ErrorResponse {
                error: "seat_not_found",
            }),
        ))
    }
}

#[derive(OpenApi)]
#[openapi(
    info(title = "Seats API", version = "1.0.0"),
    paths(health, seat),
    components(schemas(HealthResponse, SeatResponse, ErrorResponse))
)]
struct ApiDoc;

async fn openapi() -> Json<utoipa::openapi::OpenApi> {
    Json(ApiDoc::openapi())
}

#[tokio::main]
async fn main() -> std::io::Result<()> {
    let app = Router::new()
        .route("/healthz", get(health))
        .route("/v1/seats/{id}", get(seat))
        .route("/openapi.json", get(openapi));
    let host = std::env::var("BIND_HOST").unwrap_or_else(|_| "0.0.0.0".into());
    let port = std::env::var("PORT").unwrap_or_else(|_| "8080".into());
    let sock = tokio::net::TcpListener::bind(format!("{host}:{port}")).await?;
    axum::serve(sock, app).await
}
