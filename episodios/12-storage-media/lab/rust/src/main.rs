// Cliente da fixture local, não cliente HTTP genérico.
use serde_json::{json, Value};
use std::{
    collections::HashMap,
    error::Error,
    fs,
    io::{Read, Write},
    net::TcpStream,
    time::Duration,
};

type Result<T> = std::result::Result<T, Box<dyn Error>>;

struct Reply {
    status: u16,
    headers: HashMap<String, String>,
    body: Vec<u8>,
}

fn request(
    port: u16,
    method: &str,
    path: &str,
    mime: &str,
    body: &[u8],
    extra: &str,
) -> Result<Reply> {
    let address = ([127, 0, 0, 1], port).into();
    let delay = Duration::from_secs(45);
    let mut sock = TcpStream::connect_timeout(&address, delay)?;
    sock.set_read_timeout(Some(delay))?;
    sock.set_write_timeout(Some(delay))?;
    write!(
        sock,
        "{method} {path} HTTP/1.0\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\nContent-Length: {}\r\nContent-Type: {mime}\r\n{extra}\r\n",
        body.len()
    )?;
    sock.write_all(body)?;
    let mut response = Vec::new();
    sock.take(4 * 1024 * 1024).read_to_end(&mut response)?;
    let end = response
        .windows(4)
        .position(|part| part == b"\r\n\r\n")
        .ok_or("HTTP incompleto")?;
    let head = std::str::from_utf8(&response[..end])?;
    let mut lines = head.split("\r\n");
    let status = lines
        .next()
        .and_then(|line| line.split_whitespace().nth(1))
        .ok_or("status ausente")?
        .parse()?;
    let headers = lines
        .filter_map(|line| line.split_once(':'))
        .map(|(k, v)| (k.to_ascii_lowercase(), v.trim().into()))
        .collect();
    Ok(Reply {
        status,
        headers,
        body: response[end + 4..].to_vec(),
    })
}

fn json_reply(r: Reply, status: u16) -> Result<Value> {
    assert_eq!(r.status, status, "{}", String::from_utf8_lossy(&r.body));
    Ok(serde_json::from_slice(&r.body)?)
}

fn create(api: u16, body: &[u8], sha: &str) -> Result<Value> {
    json_reply(
        request(
            api,
            "POST",
            "/v1/media",
            "application/json",
            &serde_json::to_vec(&json!({"size":body.len(), "sha256":sha}))?,
            "",
        )?,
        201,
    )
}

fn finish(api: u16, id: &str) -> Result<Reply> {
    request(
        api,
        "POST",
        &format!("/v1/media/{id}/complete"),
        "application/json",
        &[],
        "",
    )
}

fn main() -> Result<()> {
    let mut args = std::env::args().skip(1);
    let api: u16 = args.next().ok_or("porta API")?.parse()?;
    let storage: u16 = args.next().ok_or("porta armazenamento")?.parse()?;
    let media = fs::read(args.next().ok_or("fixture válida")?)?;
    let sha = args.next().ok_or("checksum")?;
    let bad = fs::read(args.next().ok_or("fixture inválida")?)?;
    let bad_sha = args.next().ok_or("checksum da fixture inválida")?;

    let init = create(api, &media, &sha)?;
    let id = init["id"].as_str().ok_or("id ausente")?;
    let put = init["upload_path"].as_str().ok_or("upload_path ausente")?;
    let path = format!("/media/{id}/v1/index.m3u8");
    assert_eq!(init["state"], "awaiting_upload");
    assert!(init.get("playback").is_none());
    assert_eq!(request(storage, "GET", &path, "", &[], "")?.status, 404);
    assert_eq!(
        json_reply(finish(api, id)?, 409)?["error"],
        "object_missing"
    );
    assert_eq!(
        request(storage, "PUT", put, "text/plain", &media, "")?.status,
        415
    );
    assert_eq!(
        request(storage, "PUT", put, "video/mp4", &media, "")?.status,
        201
    );
    assert_eq!(
        request(storage, "PUT", put, "video/mp4", &media, "")?.status,
        409
    );
    println!("Inicialização: awaiting_upload; playlist 404; sem objeto 409; tipo incorreto 415; PUT direto 201; sobrescrita 409.");

    let a = finish(api, id)?;
    let b = finish(api, id)?;
    assert_eq!((a.status, b.status), (200, 200));
    assert_eq!(a.body, b.body);
    let ready = json_reply(a, 200)?;
    assert_eq!(ready["state"], "ready");
    assert_eq!(ready["playback"], path);
    assert_eq!(ready["processing_runs"], 1);
    assert_eq!(ready["ready_transitions"], 1);
    let vod = request(storage, "GET", &path, "", &[], "")?;
    assert_eq!(vod.status, 200);
    assert_eq!(vod.headers["content-type"], "application/vnd.apple.mpegurl");
    assert_eq!(
        vod.headers["cache-control"],
        "public, max-age=31536000, immutable"
    );
    let text = std::str::from_utf8(&vod.body)?;
    assert!(text.contains("#EXTM3U") && text.contains("#EXT-X-ENDLIST"));
    let chunks: Vec<_> = text
        .lines()
        .filter(|line| line.starts_with("segment"))
        .collect();
    assert_eq!(ready["segments"], chunks.len());
    assert_eq!(chunks.len(), 3);
    let segment = format!("/media/{id}/v1/{}", chunks[0]);
    let range = request(storage, "GET", &segment, "", &[], "Range: bytes=0-187\r\n")?;
    assert_eq!(range.status, 206);
    assert_eq!(range.body.len(), 188);
    assert_eq!(range.body[0], 0x47); // sync byte do primeiro pacote TS
    println!("Pronto: 1 processamento, 1 transição, callback duplicado idêntico; HLS VOD 200 com 3 segmentos, Range 206 (188 bytes).");

    for (data, digest, reason) in [
        (&bad, bad_sha.as_str(), "invalid_media"),
        (
            &media,
            "0000000000000000000000000000000000000000000000000000000000000000",
            "checksum_mismatch",
        ),
    ] {
        let f = create(api, data, digest)?;
        let id = f["id"].as_str().ok_or("id ausente")?;
        let put = f["upload_path"].as_str().ok_or("upload_path ausente")?;
        assert_eq!(
            request(storage, "PUT", put, "video/mp4", data, "")?.status,
            201
        );
        let rejected = json_reply(finish(api, id)?, 422)?;
        assert_eq!(rejected["reason"], reason);
        assert_eq!(rejected["state"], "rejected");
        assert_eq!(rejected["ready_transitions"], 0);
        assert_eq!(rejected["processing_runs"], 0);
        assert!(rejected.get("playback").is_none());
        assert_eq!(json_reply(finish(api, id)?, 422)?, rejected);
        assert_eq!(
            request(
                storage,
                "GET",
                &format!("/media/{id}/v1/index.m3u8"),
                "",
                &[],
                ""
            )?
            .status,
            404
        );
        println!("Rejeição: {reason} → 422, sem URL de playback; origem 404.");
    }
    Ok(())
}
