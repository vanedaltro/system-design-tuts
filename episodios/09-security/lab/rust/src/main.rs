// API de autorização de brinquedo, exclusivamente local; sem credenciais reais.
use axum::{
    extract::Path,
    http::{header, HeaderMap, HeaderValue, StatusCode},
    response::{IntoResponse, Response},
    routing::get,
    Json, Router,
};
use serde_json::{json, Value};

const READ: &str = "reservation:read";
const CHALLENGE: &str = "Bearer realm=\"lab\"";
const DENIED_SCOPE: &str =
    "Bearer realm=\"lab\", error=\"insufficient_scope\", scope=\"reservation:read\"";

fn authenticate(headers: &HeaderMap) -> Option<(&'static str, &'static str)> {
    let values = headers.get_all(header::AUTHORIZATION);
    let mut values = values.iter();
    let value = values.next()?.to_str().ok()?;
    if values.next().is_some() || !value.is_ascii() {
        return None;
    }
    let fields: Vec<_> = value.split_ascii_whitespace().collect();
    let [scheme, token] = fields.as_slice() else {
        return None;
    };
    if !scheme.eq_ignore_ascii_case("bearer") {
        return None;
    }
    match *token {
        "lab-alice-read" => Some(("alice", READ)),
        "lab-bob-read" => Some(("bob", READ)),
        "lab-alice-write" => Some(("alice", "reservation:write")),
        "lab-alice-unknown" => Some(("alice", "reservation:unknown")),
        _ => None,
    }
}

fn reply(status: StatusCode, payload: Value, challenge: Option<&'static str>) -> Response {
    let mut response = (status, Json(payload)).into_response();
    let headers = response.headers_mut();
    headers.insert(header::CACHE_CONTROL, HeaderValue::from_static("no-store"));
    if let Some(value) = challenge {
        headers.insert(header::WWW_AUTHENTICATE, HeaderValue::from_static(value));
    }
    response
}

fn lookup(id: &str) -> Option<(&'static str, &'static str)> {
    match id {
        "r-1" => Some(("alice", "A-12")),
        "r-2" => Some(("bob", "B-2")),
        _ => None,
    }
}

async fn get_reservation(Path(id): Path<String>, headers: HeaderMap) -> Response {
    let Some((subject, scope)) = authenticate(&headers) else {
        return reply(
            StatusCode::UNAUTHORIZED,
            json!({"error":"unauthenticated"}),
            Some(CHALLENGE),
        );
    };
    if scope != READ {
        return reply(
            StatusCode::FORBIDDEN,
            json!({"error":"forbidden"}),
            Some(DENIED_SCOPE),
        );
    }
    match lookup(&id) {
        // Só após autenticação e escopo.
        Some((owner, seat)) if owner == subject => {
            reply(StatusCode::OK, json!({"id":id,"seat":seat}), None)
        }
        _ => reply(StatusCode::NOT_FOUND, json!({"error":"not_found"}), None),
    }
}

#[tokio::main]
async fn main() -> std::io::Result<()> {
    let port = std::env::var("PORT").unwrap_or_else(|_| "8203".into());
    let listener = tokio::net::TcpListener::bind(format!("127.0.0.1:{port}")).await?;
    println!("PORT={}", listener.local_addr()?.port());
    let app = Router::new().route("/v1/reservations/{id}", get(get_reservation));
    axum::serve(listener, app).await
}
