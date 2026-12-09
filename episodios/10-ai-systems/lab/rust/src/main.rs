// Cliente fixo de fixture, não uma ferramenta de carga ou de uso externo.
use serde_json::{json, Value};
use std::error::Error;
use std::io::{Read, Write};
use std::net::TcpStream;
use std::time::Duration;

type Result<T> = std::result::Result<T, Box<dyn Error>>;
const A: &str = "lab-event-a";
const B: &str = "lab-event-b";
const DEMO: &str = "lab-demo";
const PAIRS: usize = 30;

fn make_payload(salt: i32, rev: &str) -> Value {
    let mut prefix: Vec<_> = (0..96).map(|i| (i * 7 + 5) % 64).collect();
    prefix[95] = salt;
    json!({"revision":rev, "prefix":prefix, "suffix":[3,9,11,27], "new_tokens":6})
}

fn run(port: u16, token: &str, payload: &Value) -> Result<(u16, Value)> {
    let addr = ([127, 0, 0, 1], port).into();
    let wait = Duration::from_secs(7);
    let mut stream = TcpStream::connect_timeout(&addr, wait)?;
    stream.set_read_timeout(Some(wait))?;
    stream.set_write_timeout(Some(wait))?;
    let body = payload.to_string();
    let authorization = if token.is_empty() {
        String::new()
    } else {
        format!("Authorization: Bearer {token}\r\n")
    };
    write!(
        stream,
        "POST /v1/tickets/generate HTTP/1.0\r\nHost: 127.0.0.1:{port}\r\n{authorization}X-Lab-Namespace: demo\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}",
        body.len()
    )?;
    let mut raw = String::new();
    stream.take(256 * 1024).read_to_string(&mut raw)?;
    let (headers, body) = raw.split_once("\r\n\r\n").ok_or("HTTP incompleto")?;
    let status = headers
        .split_ascii_whitespace()
        .nth(1)
        .ok_or("status ausente")?
        .parse()?;
    Ok((status, serde_json::from_str(body)?))
}

fn inference(port: u16, token: &str, payload: &Value, hit: bool) -> Result<Value> {
    let (status, output) = run(port, token, payload)?;
    assert_eq!(status, 200, "{output}");
    let m = &output["metrics"];
    assert_eq!(m["prefix_hit"], hit);
    assert_eq!(m["reused_tokens"], if hit { 96 } else { 0 });
    assert_eq!(m["prefill_tokens"], if hit { 4 } else { 100 });
    assert_eq!(m["decode_steps"], 5);
    assert_eq!(m["initial_kv_tokens"], 96);
    Ok(output)
}

fn parity(cold: &Value, warm: &Value) -> f64 {
    assert_eq!(cold["tokens"], warm["tokens"]);
    let sums = |v: &Value| {
        let rows = v["logits"].as_array().unwrap();
        assert_eq!(rows.len(), 6);
        rows.iter()
            .flat_map(|r| {
                let row = r.as_array().unwrap();
                assert_eq!(row.len(), 64);
                row.iter().map(|x| x.as_f64().unwrap())
            })
            .collect::<Vec<_>>()
    };
    let (a, b) = (sums(cold), sums(warm));
    let max = a
        .into_iter()
        .zip(b)
        .map(|(x, y)| (x - y).abs())
        .fold(0.0_f64, f64::max);
    assert!(max < 1e-10, "diferença máxima de logits {max}");
    max
}

fn median(mut numbers: Vec<f64>) -> f64 {
    numbers.sort_by(f64::total_cmp);
    (numbers[(numbers.len() - 1) / 2] + numbers[numbers.len() / 2]) / 2.0
}

fn metric(output: &Value, name: &str) -> f64 {
    output["metrics"][name].as_f64().unwrap()
}

fn main() -> Result<()> {
    let port: u16 = std::env::args().nth(1).ok_or("informe porta")?.parse()?;
    let payload = make_payload(0, "modelo-a");
    let cold = inference(port, A, &payload, false)?;
    let warm = inference(port, A, &payload, true)?;
    let parity_error = parity(&cold, &warm);
    println!(
        "Prefixo exato: miss → hit; tokens {}; erro máximo dos logits = {:.3e}.",
        warm["tokens"], parity_error
    );

    inference(port, A, &make_payload(1, "modelo-a"), false)?;
    inference(port, A, &make_payload(0, "modelo-b"), false)?;
    inference(port, B, &payload, false)?;
    inference(port, DEMO, &payload, false)?;
    let mut changed_suffix = payload.clone();
    changed_suffix["suffix"] = json!([8, 4, 6, 2]);
    inference(port, A, &changed_suffix, true)?;
    parity(&cold, &inference(port, A, &payload, true)?);
    let (no_auth, _) = run(port, "", &payload)?;
    assert_eq!(no_auth, 401);
    let mut claim = payload.clone();
    claim["namespace"] = json!("demo");
    let (with_claim, _) = run(port, A, &claim)?;
    assert_eq!(with_claim, 400);
    println!("Prefixo diferente, revisão diferente, outro evento e demo: miss. Sufixo distinto: hit isolado. Sem token: 401; namespace no JSON: 400.");

    let mut prefill_cold = Vec::new();
    let mut prefill_warm = Vec::new();
    let mut decode_cold = Vec::new();
    let mut decode_warm = Vec::new();
    for i in 0..PAIRS {
        let sample = make_payload(16 + i as i32, "modelo-a");
        let cold = inference(port, A, &sample, false)?;
        let warm = inference(port, A, &sample, true)?;
        parity(&cold, &warm);
        prefill_cold.push(metric(&cold, "prefill_us"));
        prefill_warm.push(metric(&warm, "prefill_us"));
        decode_cold.push(metric(&cold, "decode_us"));
        decode_warm.push(metric(&warm, "decode_us"));
    }
    println!("{PAIRS} pares: {PAIRS} misses, {PAIRS} hits; prefill recalculado 100 → 4 tokens por pedido, decode 5 passos em ambos.");
    println!("Medianas locais (µs), prefill+primeiro token: {:.1} frio / {:.1} quente; decode: {:.1} frio / {:.1} quente.",
        median(prefill_cold), median(prefill_warm), median(decode_cold), median(decode_warm));
    Ok(())
}
