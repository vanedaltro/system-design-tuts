"""Controle de mídia local; não recebe o corpo do vídeo."""
import argparse
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from threading import Lock

MAX_UPLOAD = 2 << 20
ROUTE = re.compile(r"/v1/media/(teaser-[0-9]{4})(/complete)?")
SEGMENT = re.compile(r"segment[0-9]{3}\.ts")


class Rejected(Exception):
    pass


def command(argv):
    return subprocess.run(argv, check=True, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, timeout=15).stdout


def validate_media(source):
    try:
        meta = json.loads(command(["ffprobe", "-v", "error", "-protocol_whitelist", "file,pipe",
                                   "-f", "mov", "-select_streams", "v:0",
                                   "-show_entries", "stream=width,height:format=duration", "-of", "json", str(source)]))
        video = meta["streams"][0]
        duration = float(meta["format"]["duration"])
        if not (0.5 <= duration <= 8 and 16 <= video["width"] <= 640 and 16 <= video["height"] <= 360):
            raise ValueError
    except (subprocess.SubprocessError, IndexError, KeyError, ValueError, TypeError) as exc:
        raise Rejected("invalid_media") from exc


def package(source, root):
    root.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".render-", dir=root.parent) as tmp:
        # Staging e destino no mesmo sistema de arquivos.
        stage = Path(tmp) / "hls"
        stage.mkdir()
        playlist = stage / "index.m3u8"
        command(["ffmpeg", "-nostdin", "-v", "error", "-xerror",
                 "-protocol_whitelist", "file,pipe", "-f", "mov", "-i", str(source),
                 "-map", "0:v:0", "-an", "-r", "12", "-c:v", "libx264",
                 "-pix_fmt", "yuv420p", "-threads", "1", "-preset", "ultrafast",
                 "-g", "12", "-keyint_min", "12", "-sc_threshold", "0",
                 "-f", "hls", "-hls_time", "1", "-hls_playlist_type", "vod",
                 "-hls_segment_filename", str(stage / "segment%03d.ts"), str(playlist)])
        text = playlist.read_text(encoding="utf-8")
        files = [line.strip() for line in text.splitlines() if line and not line.startswith("#")]
        if "#EXTM3U" not in text or "#EXT-X-ENDLIST" not in text or not files or not all(
            SEGMENT.fullmatch(f) and (stage / f).stat().st_size > 0 for f in files
        ):
            raise Rejected("invalid_artifacts")
        # Decodifica a playlist inteira antes de publicar o diretório.
        command(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-protocol_whitelist", "file,pipe",
                 "-i", str(playlist), "-map", "0:v:0", "-f", "null", "-"])
        os.rename(stage, root)
        return len(files)


class Pipeline:
    def __init__(self, root):
        self.root = root
        self.rows = {}
        self.lock = Lock()

    @staticmethod
    def public(row):
        return {k: v for k, v in row.items() if k not in ("size", "sha256")}

    def create(self, data):
        if (not isinstance(data, dict) or set(data) != {"size", "sha256"} or
                type(data["size"]) is not int or not 1 <= data["size"] <= MAX_UPLOAD or
                not isinstance(data["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", data["sha256"])):
            return 400, {"error": "invalid_metadata"}
        with self.lock:
            if len(self.rows) >= 20:
                return 429, {"error": "fixture_limit"}
            id = f"teaser-{len(self.rows)+1:04d}"
            self.rows[id] = dict(data, id=id, state="awaiting_upload", upload_path=f"/objects/{id}",
                                 processing_runs=0, ready_transitions=0)
            return 201, self.public(self.rows[id])

    def status(self, id):
        with self.lock:
            row = self.rows.get(id)
            return (200, self.public(row)) if row else (404, {"error": "not_found"})

    def complete(self, id):
        source = self.root / "incoming" / f"{id}.mp4"
        with self.lock:
            row = self.rows.get(id)
            if row is None:
                return 404, {"error": "not_found"}
            if row["state"] in ("ready", "processing", "rejected"):
                return {"ready": 200, "processing": 202, "rejected": 422}[row["state"]], self.public(row)
            if not source.is_file():
                return 409, {"error": "object_missing"}
            row["state"] = "processing"
        try:
            if source.stat().st_size != row["size"]:
                raise Rejected("size_mismatch")
            with source.open("rb") as f:
                if hashlib.file_digest(f, "sha256").hexdigest() != row["sha256"]:
                    raise Rejected("checksum_mismatch")
            validate_media(source)
            with self.lock:
                row["processing_runs"] += 1
            total = package(source, self.root / "published" / id / "v1")
        except (Rejected, subprocess.SubprocessError, OSError) as exc:
            with self.lock:
                row.update(state="rejected", reason=str(exc) if isinstance(exc, Rejected) else "processing_failed")
                return 422, self.public(row)
        with self.lock:
            row.update(state="ready", ready_transitions=1, segments=total,
                       playback=f"/media/{id}/v1/index.m3u8")
            return 200, self.public(row)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, data):
        body = json.dumps(data, separators=(",", ":"), sort_keys=True).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        route = ROUTE.fullmatch(self.path)
        if route and not route[2]:
            return self.reply(*self.server.pipeline.status(route[1]))
        return self.reply(404, {"error": "not_found"})

    def do_POST(self):
        if self.path == "/v1/media":
            if self.headers.get_content_type() != "application/json":
                return self.reply(415, {"error": "expected_json"})
            size = self.headers.get("Content-Length", "")
            if not re.fullmatch(r"[0-9]{1,4}", size) or not 1 <= int(size) <= 1024:
                return self.reply(400, {"error": "invalid_metadata"})
            try:
                data = json.loads(self.rfile.read(int(size)))
            except (ValueError, RecursionError):
                return self.reply(400, {"error": "invalid_metadata"})
            return self.reply(*self.server.pipeline.create(data))
        route = ROUTE.fullmatch(self.path)
        if route and route[2]:
            return self.reply(*self.server.pipeline.complete(route[1]))
        return self.reply(404, {"error": "not_found"})


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", required=True, type=Path)
    p.add_argument("--port", type=int, default=8231)
    args = p.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as srv:
        srv.pipeline = Pipeline(args.root.resolve())
        print(f"PORT={srv.server_port}", flush=True)
        srv.serve_forever()
