// Cliente HTTP mínimo para três POSTs, exclusivamente no loopback do laboratório.
use serde_json::{json, Value};
use std::error::Error;
use std::io::{self, Read, Write};
use std::net::TcpStream;
use std::time::Duration;

type Result<T> = std::result::Result<T, Box<dyn Error>>;
const KEY: &str = "synthetic-intention-ep08";

#[derive(Debug)]
struct Response {
    status: u16,
    request_id: String,
    location: Option<String>,
    body: String,
}

fn parse_response(raw: &str) -> Result<Response> {
    let (headers, body) = raw.split_once("\r\n\r\n").ok_or("HTTP incompleto")?;
    let mut lines = headers.split("\r\n");
    let status = lines
        .next()
        .and_then(|line| line.split_ascii_whitespace().nth(1))
        .ok_or("status ausente")?
        .parse()?;
    let mut request_id = None;
    let mut location = None;
    for line in lines {
        let (name, value) = line.split_once(':').ok_or("header inválido")?;
        let value = value.trim();
        if name.eq_ignore_ascii_case("x-request-id") {
            request_id = Some(value.to_owned());
        } else if name.eq_ignore_ascii_case("location") {
            location = Some(value.to_owned());
        } else if name.eq_ignore_ascii_case("content-length")
            && value.parse::<usize>()? != body.len()
        {
            return Err("corpo HTTP não corresponde ao comprimento anunciado".into());
        } else if name.eq_ignore_ascii_case("transfer-encoding") {
            return Err("cliente didático não implementa transfer-encoding".into());
        }
    }
    Ok(Response {
        status,
        request_id: request_id.ok_or("gateway não mandou ID da tentativa")?,
        location,
        body: body.to_owned(),
    })
}

fn post(port: u16, key: &str, body: &str) -> Result<Response> {
    let addr = ([127, 0, 0, 1], port).into();
    let wait = Duration::from_secs(8);
    let mut stream = TcpStream::connect_timeout(&addr, wait)?;
    stream.set_read_timeout(Some(wait))?;
    stream.set_write_timeout(Some(wait))?;
    // HTTP/1.0 com Connection: close simplifica a leitura do JSON local.
    write!(
        stream,
        "POST /v1/reservations HTTP/1.0\r\nHost: 127.0.0.1:{port}\r\nContent-Type: application/json\r\nIdempotency-Key: {key}\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}",
        body.len()
    )?;
    let mut raw = String::new();
    stream.take(128 * 1024).read_to_string(&mut raw)?;
    parse_response(&raw)
}

fn report(phase: &str, r: &Response, status: u16, expected: Value) -> Result<()> {
    let body: Value = serde_json::from_str(&r.body)?;
    if r.status != status || body != expected {
        return Err(format!("{phase}: resposta inesperada {r:?}").into());
    }
    println!(
        "{}",
        json!({"phase":phase, "status":r.status, "request_id":r.request_id,
               "location":r.location, "body":r.body})
    );
    io::stdout().flush()?;
    Ok(())
}

fn main() -> Result<()> {
    let port: u16 = std::env::args()
        .nth(1)
        .ok_or("informe a porta do gateway")?
        .parse()?;
    let first = post(port, KEY, r#"{"seat":"A-12"}"#)?;
    report("timeout", &first, 504, json!({"error": "upstream_timeout"}))?;

    let mut signal = String::new();
    io::stdin().read_line(&mut signal)?;
    if signal.trim() != "retry" {
        return Err("orquestrador não liberou a repetição".into());
    }

    // Espaços diferentes, mesma chave e intenção. A resposta vem do registro persistido.
    let repeated = post(port, KEY, r#"{ "seat": "A-12" }"#)?;
    report(
        "replay",
        &repeated,
        201,
        json!({"id": "9007199254740993", "seat": "A-12"}),
    )?;
    if repeated.location.as_deref() != Some("/v1/reservations/9007199254740993") {
        return Err("Location inesperado".into());
    }
    let fresh = post(port, "synthetic-fresh-ep08", r#"{"seat":"A-12"}"#)?;
    report("fresh", &fresh, 409, json!({"error": "seat_taken"}))?;
    if first.request_id == repeated.request_id
        || first.request_id == fresh.request_id
        || repeated.request_id == fresh.request_id
    {
        return Err("tentativas devem ter IDs diferentes".into());
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_body_and_case_insensitive_headers() {
        let response = parse_response(
            "HTTP/1.0 201 Created\r\nx-request-id: lab-1\r\nLocation: /v1/reservations/1\r\nContent-Length: 2\r\n\r\n{}",
        ).unwrap();
        assert_eq!(response.status, 201);
        assert_eq!(response.request_id, "lab-1");
        assert_eq!(response.location.as_deref(), Some("/v1/reservations/1"));
        assert_eq!(response.body, "{}");
    }

    #[test]
    fn rejects_truncated_body() {
        let truncated =
            "HTTP/1.0 201 Created\r\nX-Request-ID: lab-1\r\nContent-Length: 9\r\n\r\n{}";
        assert!(parse_response(truncated).is_err());
    }
}
