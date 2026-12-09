// Cliente orientado à fixture: HTTP/1.0 em loopback, parser SSE incremental.
use serde_json::Value;
use std::error::Error;
use std::io::{BufRead, BufReader, Read, Write};
use std::net::TcpStream;
use std::time::Duration;

type Result<T> = std::result::Result<T, Box<dyn Error>>;

struct Response {
    status: u16,
    media: String,
    reader: BufReader<TcpStream>,
}

fn canonical(line: &str) -> &str {
    line.trim_end_matches(['\r', '\n'])
}

fn call(port: u16, method: &str, path: &str, after: Option<u64>) -> Result<Response> {
    let target = ([127, 0, 0, 1], port).into();
    let wait = Duration::from_secs(8);
    let mut sock = TcpStream::connect_timeout(&target, wait)?;
    sock.set_read_timeout(Some(wait))?;
    sock.set_write_timeout(Some(wait))?;
    write!(
        sock,
        "{method} {path} HTTP/1.0\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n"
    )?;
    if let Some(cursor) = after {
        write!(sock, "Last-Event-ID: {cursor}\r\n")?;
    }
    if method == "POST" {
        sock.write_all(b"Content-Length: 0\r\n")?;
    }
    sock.write_all(b"\r\n")?;
    let mut reader = BufReader::new(sock);
    let mut line = String::new();
    reader.read_line(&mut line)?;
    let status = line
        .split_ascii_whitespace()
        .nth(1)
        .ok_or("status ausente")?
        .parse()?;
    let mut media = String::new();
    loop {
        line.clear();
        if reader.read_line(&mut line)? == 0 {
            return Err("HTTP terminou no cabeçalho".into());
        }
        let line = canonical(&line);
        if line.is_empty() {
            break;
        }
        if let Some((name, value)) = line.split_once(':') {
            if name.eq_ignore_ascii_case("content-type") {
                media = value.trim().split(';').next().unwrap_or("").to_owned();
            }
        }
    }
    Ok(Response {
        status,
        media,
        reader,
    })
}

fn json_reply(mut reply: Response, code: u16) -> Result<Value> {
    assert_eq!(reply.status, code);
    assert_eq!(reply.media, "application/json");
    let mut body = String::new();
    reply.reader.read_to_string(&mut body)?;
    Ok(serde_json::from_str(&body)?)
}

#[derive(Debug, PartialEq, Clone, Copy)]
struct State {
    cursor: u64,
    available: i64,
}

#[derive(Debug, PartialEq, Clone, Copy)]
struct Event {
    id: u64,
    delta: i64,
}

impl State {
    fn apply(&mut self, event: Event) -> Result<bool> {
        if event.id <= self.cursor {
            return Ok(false); // Não reaplica deltas de IDs já vistos.
        }
        if event.id != self.cursor + 1 {
            return Err(format!("lacuna: cursor {}, chegou {}", self.cursor, event.id).into());
        }
        self.cursor = event.id;
        self.available += event.delta;
        Ok(true)
    }
}

fn snapshot(port: u16, show: &str) -> Result<State> {
    let val = json_reply(
        call(port, "GET", &format!("/v1/shows/{show}/snapshot"), None)?,
        200,
    )?;
    Ok(State {
        cursor: val["cursor"].as_u64().ok_or("snapshot sem cursor")?,
        available: val["available"]
            .as_i64()
            .ok_or("snapshot sem disponibilidade")?,
    })
}

fn advance(port: u16, show: &str, to: u64) -> Result<()> {
    let path = format!("/lab/shows/{show}/advance?to={to}");
    let result = json_reply(call(port, "POST", &path, None)?, 200)?;
    assert_eq!(result["cursor"], to);
    Ok(())
}

fn stream(port: u16, show: &str, after: u64, limit: usize) -> Result<Response> {
    call(
        port,
        "GET",
        &format!("/v1/shows/{show}/events?limit={limit}"),
        Some(after),
    )
}

fn next_frame(reader: &mut impl BufRead) -> Result<Option<Event>> {
    let mut id = None;
    let mut kind = None;
    let mut data = Vec::new();
    let mut line = String::new();
    loop {
        line.clear();
        if reader.read_line(&mut line)? == 0 {
            return Ok(None); // Nunca aplica um frame sem a linha em branco final.
        }
        let line = canonical(&line);
        if line.is_empty() {
            if data.is_empty() {
                id = None;
                kind = None;
                continue;
            }
            let payload: Value = serde_json::from_str(&data.join("\n"))?;
            if kind.as_deref() != Some("seat") {
                return Err("tipo de evento fora da fixture".into());
            }
            return Ok(Some(Event {
                id: id.ok_or("evento sem id")?,
                delta: payload["delta"].as_i64().ok_or("evento sem delta")?,
            }));
        }
        if line.starts_with(':') {
            continue;
        }
        if let Some((name, contents)) = line.split_once(':') {
            let value = contents.strip_prefix(' ').unwrap_or(contents);
            match name {
                "id" => id = Some(value.parse()?),
                "event" => kind = Some(value.to_owned()),
                "data" => data.push(value.to_owned()),
                _ => {}
            }
        }
    }
}

fn receive(response: &mut Response, expected_id: u64) -> Result<Event> {
    assert_eq!(response.status, 200);
    assert_eq!(response.media, "text/event-stream");
    let event = next_frame(&mut response.reader)?.ok_or("fluxo encerrou antes do evento")?;
    assert_eq!(event.id, expected_id);
    Ok(event)
}

fn main() -> Result<()> {
    let mut args = std::env::args().skip(1);
    let gateway: u16 = args.next().ok_or("porta do gateway ausente")?.parse()?;
    let backend: u16 = args.next().ok_or("porta Python ausente")?.parse()?;

    let mut a = snapshot(gateway, "a")?;
    assert_eq!(
        a,
        State {
            cursor: 100,
            available: 10
        }
    );
    let applied = &mut Vec::new();
    let mut first = stream(gateway, "a", a.cursor, 2)?;
    assert_eq!(first.status, 200); // Fluxo aberto antes de existir o evento 101.
    advance(backend, "a", 102)?;
    for id in [101, 102] {
        assert!(a.apply(receive(&mut first, id)?)?);
        applied.push(id);
    }
    assert_eq!(
        a,
        State {
            cursor: 102,
            available: 8
        }
    );
    assert!(next_frame(&mut first.reader)?.is_none());
    println!("Show A: snapshot 100/10 → SSE ao vivo 101,102 → cursor 102, 8 lugares.");

    advance(backend, "a", 105)?;
    let mut replay = stream(gateway, "a", a.cursor, 2)?;
    for id in [103, 104] {
        assert!(a.apply(receive(&mut replay, id)?)?);
        applied.push(id);
    }
    assert!(next_frame(&mut replay.reader)?.is_none());
    let mut redelivery = stream(gateway, "a", 103, 3)?; // checkpoint deliberadamente antigo
    assert!(!a.apply(receive(&mut redelivery, 104)?)?);
    assert!(a.apply(receive(&mut redelivery, 105)?)?);
    applied.push(105);
    advance(backend, "a", 106)?;
    assert!(a.apply(receive(&mut redelivery, 106)?)?);
    applied.push(106);
    assert!(next_frame(&mut redelivery.reader)?.is_none());
    assert_eq!(*applied, [101, 102, 103, 104, 105, 106]);
    assert_eq!(
        a,
        State {
            cursor: 106,
            available: 8
        }
    );
    assert_eq!(a, snapshot(gateway, "a")?);
    println!("Show A: Last-Event-ID 102 → replay 103–105; 104 reentregue e ignorado; 106 ao vivo → cursor 106, 8 lugares; sem lacunas.");

    assert_eq!(
        snapshot(gateway, "b")?,
        State {
            cursor: 100,
            available: 10
        }
    ); // shows independentes
    advance(backend, "b", 105)?;
    let fail = json_reply(stream(gateway, "b", 100, 1)?, 410)?;
    assert_eq!(fail["error"], "cursor_expired");
    let mut b = snapshot(gateway, "b")?;
    assert_eq!(
        b,
        State {
            cursor: 105,
            available: 7
        }
    );
    advance(backend, "b", 106)?; // evento entre o snapshot e a reconexão
    let mut follow = stream(gateway, "b", b.cursor, 1)?;
    assert!(b.apply(receive(&mut follow, 106)?)?);
    assert_eq!(
        b,
        State {
            cursor: 106,
            available: 8
        }
    );
    assert_eq!(b, snapshot(gateway, "b")?);
    println!("Show B: Last-Event-ID 100 → HTTP 410 → snapshot atômico 105/7 → replay de 106 publicado entre snapshot e reconexão → 106/8, sem lacuna.");

    let future = json_reply(stream(gateway, "b", 107, 1)?, 409)?;
    assert_eq!(future["error"], "cursor_ahead");
    assert_eq!(
        call(gateway, "POST", "/lab/shows/b/advance?to=106", None)?.status,
        404
    );
    println!("Cursor futuro: 409; controle de fixture não atravessa o gateway (404).");
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn incomplete_frame_is_not_applied() {
        let part = b"id: 101\nevent: seat\ndata: {\"delta\":-1}\n";
        assert!(next_frame(&mut &part[..]).unwrap().is_none());
    }
    #[test]
    fn duplicate_and_gap_do_not_change_state() {
        let mut s = State {
            cursor: 102,
            available: 8,
        };
        assert!(!s.apply(Event { id: 102, delta: -1 }).unwrap());
        assert!(s.apply(Event { id: 104, delta: -1 }).is_err());
        assert_eq!(
            s,
            State {
                cursor: 102,
                available: 8
            }
        );
    }
}
