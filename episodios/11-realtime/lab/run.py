"""Testa a fonte Python, o gateway SSE Go e o cliente Rust em 127.0.0.1."""
import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import queue
import subprocess
import sys
from tempfile import TemporaryDirectory
import threading

ROOT = Path(__file__).resolve().parent


@contextmanager
def server(command, cwd, env):
    proc = subprocess.Popen(command, cwd=cwd, env=env, stdout=subprocess.PIPE, text=True)
    lines = queue.Queue()
    threading.Thread(target=lambda: lines.put(proc.stdout.readline()), daemon=True).start()
    try:
        line = lines.get(timeout=10)
        name, _, port = line.strip().partition("=")
        if name != "PORT" or not port.isdecimal():
            raise RuntimeError("servidor não anunciou a porta local")
        yield port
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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--test", action="store_true")
    args = parser.parse_args()
    go, cargo = os.getenv("GO", "go"), os.getenv("CARGO", "cargo")
    env = {**os.environ, "PORT": "0", "PYTHONDONTWRITEBYTECODE": "1"}
    if args.test:
        subprocess.run([sys.executable, "-m", "unittest", "-v"], cwd=ROOT / "python",
                       env=env, check=True)
        subprocess.run([go, "vet", "go/main.go"], cwd=ROOT, check=True)
    ext = ".exe" if os.name == "nt" else ""
    with TemporaryDirectory(prefix="sd-ep11-") as tmp:
        tmp = Path(tmp)
        proxy = tmp / ("gateway" + ext)
        target = tmp / "rust-target"
        subprocess.run([go, "build", "-o", proxy, "go/main.go"], cwd=ROOT, check=True)
        if args.test:
            subprocess.run([cargo, "test", "--locked", "--quiet"], cwd=ROOT / "rust", check=True,
                           env={**env, "CARGO_TARGET_DIR": str(target)})
        subprocess.run([cargo, "build", "--locked", "--quiet"], cwd=ROOT / "rust", check=True,
                       env={**env, "CARGO_TARGET_DIR": str(target)})
        client = target / "debug" / ("sd-sse-client" + ext)
        with server([sys.executable, "server.py"], ROOT / "python", env) as upstream:
            with server([proxy, "-port", "0", "-upstream-port", upstream], ROOT, env) as gateway:
                subprocess.run([client, gateway, upstream], cwd=ROOT, check=True)


if __name__ == "__main__":
    main()
