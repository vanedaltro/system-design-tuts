//! Cliente didático de contrato HTTP. Atua somente no loopback e não faz retries.
use serde::{Deserialize, Serialize};
use std::{
    error::Error,
    process::{self, Command},
    time::{SystemTime, UNIX_EPOCH},
};

type Result<T> = std::result::Result<T, Box<dyn Error>>;
const ROUTE: &str = "/v1/reservations";

#[derive(Debug, PartialEq, Eq, Deserialize)]
struct Reservation {
    id: String,
    seat: String,
}

#[derive(Serialize)]
struct Payload<'a> {
    seat: &'a str,
}

#[derive(Deserialize)]
struct ApiError {
    error: String,
}

#[derive(Debug, PartialEq, Eq)]
struct Reply {
    status: u16,
    location: String,
    body: Vec<u8>,
}

impl Reply {
    // O curl acrescenta duas linhas de metadados depois do corpo, que fica intacto.
    fn from_stdout(stdout: &[u8]) -> Result<Self> {
        let mut parts = stdout.rsplitn(3, |&b| b == b'\n');
        let location = std::str::from_utf8(parts.next().ok_or("resposta vazia")?)?.to_owned();
        let status: u16 = std::str::from_utf8(parts.next().ok_or("sem código HTTP")?)?.parse()?;
        let body = parts.next().ok_or("sem separador do corpo HTTP")?.to_vec();
        if !(100..=599).contains(&status) {
            return Err("status HTTP inválido".into());
        }
        Ok(Self {
            status,
            location,
            body,
        })
    }

    fn require(&self, status: u16) -> Result<()> {
        if self.status != status {
            return Err(format!(
                "esperava HTTP {status}, recebi HTTP {}: {}",
                self.status,
                String::from_utf8_lossy(&self.body)
            )
            .into());
        }
        Ok(())
    }
}

fn send(port: u16, route: &str, post: Option<(&str, &str)>) -> Result<Reply> {
    let mut curl = Command::new("curl");
    // --disable precisa ser o primeiro argumento: ignora ~/.curlrc.
    // Sem shell, redirecionamento, proxy, cookies ou autenticação.
    curl.args([
        "--disable",
        "--silent",
        "--show-error",
        "--noproxy",
        "*",
        "--proto",
        "=http",
        "--connect-timeout",
        "2",
        "--max-time",
        "5",
        "--max-filesize",
        "65536",
        "--write-out",
        "\\n%{http_code}\\n%header{location}",
    ]);
    if let Some((seat, key)) = post {
        let body = serde_json::to_string(&Payload { seat })?;
        curl.args(["--header", "Content-Type: application/json", "--header"]);
        curl.arg(format!("Idempotency-Key: {key}"));
        curl.args(["--data-binary", &body]);
    }
    let response = curl
        .arg("--")
        .arg(format!("http://127.0.0.1:{port}{route}"))
        .output()?;
    if !response.status.success() {
        return Err(format!(
            "curl falhou: {}",
            String::from_utf8_lossy(&response.stderr).trim()
        )
        .into());
    }
    // Não usar --fail: as duas respostas 409 são resultados esperados do laboratório.
    Reply::from_stdout(&response.stdout)
}

fn expected_location(id: &str) -> Result<String> {
    if id.is_empty() || !id.bytes().all(|b| b.is_ascii_digit()) || id.parse::<u64>()? <= 1u64 << 53
    {
        return Err("a reserva precisa ter ID decimal em string acima de 2^53".into());
    }
    Ok(format!("{ROUTE}/{id}"))
}

fn require_conflict(reply: &Reply, code: &str) -> Result<()> {
    reply.require(409)?;
    let obj: ApiError = serde_json::from_slice(&reply.body)?;
    if obj.error != code {
        return Err(format!("esperava conflito {code}; recebi {}", obj.error).into());
    }
    Ok(())
}

fn smoke(port: u16, seat: &str) -> Result<Reservation> {
    // Escopo desta execução no banco de teste. Em produção, persista a chave
    // por intenção de negócio se ela precisar sobreviver ao reinício do cliente.
    let key = format!(
        "rust-{}-{}",
        process::id(),
        SystemTime::now().duration_since(UNIX_EPOCH)?.as_nanos()
    );
    let created = send(port, ROUTE, Some((seat, &key)))?;
    created.require(201)?;
    let reservation: Reservation = serde_json::from_slice(&created.body)?;
    let location = expected_location(&reservation.id)?;
    if reservation.seat != seat || created.location != location {
        return Err("assento ou Location diverge do contrato".into());
    }
    let replay = send(port, ROUTE, Some((seat, &key)))?;
    if replay != created {
        return Err("o replay precisa devolver 201, Location e corpo idênticos".into());
    }
    let read = send(port, &location, None)?;
    read.require(200)?;
    if serde_json::from_slice::<Reservation>(&read.body)? != reservation {
        return Err("a consulta não retornou a mesma reserva".into());
    }
    let other = if seat == "B-9" { "B-10" } else { "B-9" };
    require_conflict(
        &send(port, ROUTE, Some((other, &key)))?,
        "idempotency_conflict",
    )?;
    require_conflict(
        &send(port, ROUTE, Some((seat, &format!("{key}-other"))))?,
        "seat_taken",
    )?;
    Ok(reservation)
}

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    if args.first().is_some_and(|s| s == "--help" || s == "-h") {
        println!("cargo run --locked -- [assento_livre] [porta_do_gateway]");
        return Ok(());
    }
    if args.len() > 2 {
        return Err("use no máximo dois argumentos; consulte --help".into());
    }
    let seat = args.first().map_or("A-14", String::as_str);
    let port: u16 = args.get(1).map(|s| s.parse()).transpose()?.unwrap_or(8100);
    if port == 0 {
        return Err("use uma porta entre 1 e 65535".into());
    }
    let reservation = smoke(port, seat)?;
    println!(
        "OK: 5 chamadas via gateway; ID={} (string), replay 201, GET 200 e dois 409",
        reservation.id
    );
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_location_without_changing_body_bytes() {
        let r = Reply::from_stdout(
            b"{\n \"seat\": \"A-14\"\n}\n\n201\n/v1/reservations/9007199254740993",
        )
        .unwrap();
        assert_eq!(r.status, 201);
        assert_eq!(r.body, b"{\n \"seat\": \"A-14\"\n}\n");
        assert_eq!(r.location, "/v1/reservations/9007199254740993");
    }

    #[test]
    fn parses_missing_location_on_conflict() {
        let r = Reply::from_stdout(b"{\"error\":\"seat_taken\"}\n409\n").unwrap();
        assert!(r.location.is_empty());
        require_conflict(&r, "seat_taken").unwrap();
        assert!(require_conflict(&r, "idempotency_conflict").is_err());
    }

    #[test]
    fn rejects_broken_status() {
        assert!(Reply::from_stdout(b"body\n000\n").is_err());
        assert!(Reply::from_stdout(b"no status").is_err());
    }

    #[test]
    fn rejects_json_numeric_id_and_non_relative_location() {
        let numeric = br#"{"id":9007199254740993,"seat":"A-14"}"#;
        assert!(serde_json::from_slice::<Reservation>(numeric).is_err());
        assert!(expected_location("9007199254740992").is_err());
        assert!(expected_location("//example.com/v1").is_err());
        assert_eq!(
            expected_location("9007199254740993").unwrap(),
            "/v1/reservations/9007199254740993"
        );
    }
}
