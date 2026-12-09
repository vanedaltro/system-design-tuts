"""Matriz única contra três APIs HTTP locais em portas efêmeras."""
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
from tempfile import TemporaryDirectory
import threading

ROOT = Path(__file__).resolve().parent
REALM = 'Bearer realm="lab"'
SCOPE = REALM + ', error="insufficient_scope", scope="reservation:read"'
CASES = [
    ("sem autenticação", "r-1", [], 401, {"error": "unauthenticated"}, REALM),
    ("credencial não reconhecida", "r-1", ["Bearer lab-invalid"], 401, {"error": "unauthenticated"}, REALM),
    ("dona com escopo", "r-1", ["Bearer lab-alice-read"], 200, {"id": "r-1", "seat": "A-12"}, None),
    ("outro dono", "r-1", ["Bearer lab-bob-read"], 404, {"error": "not_found"}, None),
    ("objeto inexistente", "r-9", ["Bearer lab-bob-read"], 404, {"error": "not_found"}, None),
    ("sem escopo de leitura", "r-1", ["Bearer lab-alice-write"], 403, {"error": "forbidden"}, SCOPE),
    ("sem escopo, objeto inexistente", "r-9", ["Bearer lab-alice-write"], 403, {"error": "forbidden"}, SCOPE),
    ("permissão desconhecida", "r-1", ["Bearer lab-alice-unknown"], 403, {"error": "forbidden"}, SCOPE),
    ("credencial ambígua", "r-1", ["Bearer lab-alice-read", "Bearer lab-bob-read"], 401, {"error": "unauthenticated"}, REALM),
]


def send(port, rid, auth):
    conn = HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        conn.putrequest("GET", "/v1/reservations/" + rid)
        for value in auth:
            conn.putheader("Authorization", value)
        conn.endheaders()
        response = conn.getresponse()
        raw = response.read()
        if response.getheader("Content-Type", "").split(";")[0] != "application/json":
            raise RuntimeError("a resposta não tem Content-Type JSON")
        return response.status, json.loads(raw), response.getheader("WWW-Authenticate"), response.getheader("Cache-Control")
    finally:
        conn.close()


def smoke(name, command):
    proc = subprocess.Popen(
        command, cwd=ROOT, env={**os.environ, "PORT": "0"},
        stdout=subprocess.PIPE, text=True,
    )
    lines = queue.Queue()
    threading.Thread(target=lambda: lines.put(proc.stdout.readline()), daemon=True).start()
    try:
        line = lines.get(timeout=10)
        key, _, port = line.strip().partition("=")
        if key != "PORT" or not port.isdecimal():
            raise RuntimeError(f"{name}: servidor não anunciou a porta")
        outcomes = []
        for label, rid, auth, status, payload, challenge in CASES:
            seen = send(int(port), rid, auth)
            expected = status, payload, challenge, "no-store"
            if seen != expected:
                raise RuntimeError(f"{name} / {label}: {seen!r} != {expected!r}")
            outcomes.append(status)
        print(f"{name}: {' '.join(map(str, outcomes))} | {len(outcomes)} casos OK")
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=3)
        proc.stdout.close()


def main():
    go = os.getenv("GO", "go")
    cargo = os.getenv("CARGO", "cargo")
    ext = ".exe" if os.name == "nt" else ""
    with TemporaryDirectory(prefix="sd-ep09-") as tmp:
        go_api = Path(tmp) / ("go-api" + ext)
        target = Path(tmp) / "rust-target"
        subprocess.run([go, "build", "-o", go_api, "go/main.go"], cwd=ROOT, check=True)
        subprocess.run([cargo, "build", "--locked", "--quiet"], cwd=ROOT / "rust", check=True,
                       env={**os.environ, "CARGO_TARGET_DIR": str(target)})
        smoke("Python", [sys.executable, "python/main.py"])
        smoke("Go", [go_api])
        smoke("Rust", [target / "debug" / ("sd-authz-lab" + ext)])
    print(f"Total: {len(CASES)*3} verificações HTTP locais.")


if __name__ == "__main__":
    main()
