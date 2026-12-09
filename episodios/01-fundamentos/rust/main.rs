//! Estimativas de demanda, não benchmarks. Sem dependências externas.
use std::{env, process};

const DOMAIN_ERROR: &str =
    "intervalo e capacidade devem ser positivos; hit rate entre 0 e 1; contagens e bitrate não negativos";

struct Inputs {
    users: i64,
    interval: f64,
    hit_rate: f64,
    per_replica: f64,
    failures: i64,
    viewers: i64,
    bitrate: f64,
}

impl Default for Inputs {
    fn default() -> Self {
        Self {
            users: 10_000,
            interval: 20.0,
            hit_rate: 0.9,
            per_replica: 200.0,
            failures: 1,
            viewers: 10_000,
            bitrate: 4.0,
        }
    }
}

fn help() {
    println!("Estimativas de demanda, não benchmarks.\n\n\
Uso: escala [opções]\n\
  --usuarios INT        Usuários (padrão: 10000)\n\
  --intervalo FLOAT     Intervalo em segundos (padrão: 20)\n\
  --hit-rate FLOAT      Fração de acertos no cache (padrão: 0.9)\n\
  --rps-replica FLOAT   Capacidade por réplica (padrão: 200)\n\
  --falhas INT          Réplicas adicionais (padrão: 1)\n\
  --espectadores INT    Espectadores simultâneos (padrão: 10000)\n\
  --mbps FLOAT          Bitrate por espectador (padrão: 4)\n\
  -h, --help            Mostra esta ajuda");
}

fn parse_number<T: std::str::FromStr>(flag: &str, value: &str) -> Result<T, String> {
    value.parse().map_err(|_| format!("valor inválido para {flag}: {value}"))
}

fn parse() -> Result<Option<Inputs>, String> {
    let mut inputs = Inputs::default();
    let mut args = env::args().skip(1);
    while let Some(arg) = args.next() {
        if arg == "--help" || arg == "-h" {
            help();
            return Ok(None);
        }
        let (flag, inline) = match arg.split_once('=') {
            Some((flag, value)) => (flag, Some(value.to_owned())),
            None => (arg.as_str(), None),
        };
        if !matches!(flag, "--usuarios" | "--intervalo" | "--hit-rate" |
            "--rps-replica" | "--falhas" | "--espectadores" | "--mbps") {
            return Err(format!("argumento desconhecido: {flag}"));
        }
        let value = inline.or_else(|| args.next())
            .ok_or_else(|| format!("falta o valor de {flag}"))?;
        match flag {
            "--usuarios" => inputs.users = parse_number(flag, &value)?,
            "--intervalo" => inputs.interval = parse_number(flag, &value)?,
            "--hit-rate" => inputs.hit_rate = parse_number(flag, &value)?,
            "--rps-replica" => inputs.per_replica = parse_number(flag, &value)?,
            "--falhas" => inputs.failures = parse_number(flag, &value)?,
            "--espectadores" => inputs.viewers = parse_number(flag, &value)?,
            "--mbps" => inputs.bitrate = parse_number(flag, &value)?,
            _ => unreachable!(),
        }
    }
    Ok(Some(inputs))
}

fn estimate(a: &Inputs) -> Result<(f64, f64, u128, f64), String> {
    if ![a.interval, a.hit_rate, a.per_replica, a.bitrate].iter().all(|v| v.is_finite()) {
        return Err("os valores devem ser finitos".into());
    }
    if a.users < 0 || a.viewers < 0 || a.failures < 0 || a.interval <= 0.0
        || !(0.0..=1.0).contains(&a.hit_rate) || a.per_replica <= 0.0 || a.bitrate < 0.0 {
        return Err(DOMAIN_ERROR.into());
    }
    let rps = a.users as f64 / a.interval;
    let db = rps * (1.0 - a.hit_rate);
    let nominal = (rps / a.per_replica).ceil();
    let gbps = a.viewers as f64 * a.bitrate / 1000.0;
    // Reject overflow rather than silently saturating a float-to-integer cast.
    if ![rps, db, nominal, gbps].iter().all(|v| v.is_finite()) || nominal >= u128::MAX as f64 {
        return Err("resultado fora do intervalo numérico suportado".into());
    }
    let replicas = (nominal as u128).checked_add(a.failures as u128)
        .ok_or("quantidade de réplicas fora do intervalo suportado")?;
    Ok((rps, db, replicas, gbps))
}

fn run() -> Result<(), String> {
    if let Some(inputs) = parse()? {
        let (rps, db, replicas, gbps) = estimate(&inputs)?;
        println!("Leitura: {rps:.2} RPS | Misses: {db:.2}/s | Réplicas nominais: {replicas} | Vídeo: {gbps:.2} Gb/s");
    }
    Ok(())
}

fn main() {
    if let Err(error) = run() {
        eprintln!("Erro: {error}");
        process::exit(2);
    }
}
