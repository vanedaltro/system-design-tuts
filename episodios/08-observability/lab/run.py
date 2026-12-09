"""Executa o cliente Rust, o gateway Go e o backend SQLite apenas localmente."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import queue
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import threading

# Importa a implementação do episódio 5 e a subclasse com o ponto de falha.
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "backend"))
from fault_backend import make_server  # noqa: E402


def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)


class Lines:
    def __init__(self, pipe):
        self.queue = queue.Queue()

        def read():
            for line in pipe:
                self.queue.put(line.rstrip("\n"))
            self.queue.put(None)

        threading.Thread(target=read, daemon=True).start()

    def next(self):
        line = self.queue.get(timeout=15)
        require(line is not None, "processo terminou antes da resposta esperada")
        return line

    def result(self, phase, status):
        row = json.loads(self.next())
        require((row["phase"], row["status"]) == (phase, status), f"resposta inesperada: {row}")
        return row


def snapshot(db_path):
    # Conexão nova: lê somente o resultado que ficou visível depois do commit.
    with closing(sqlite3.connect(db_path)) as db:
        count = db.execute("SELECT count(*) FROM reservations").fetchone()[0]
        stored = db.execute("SELECT status,body,location FROM idempotency WHERE status=201").fetchall()
    return count, stored


def stop(proc):
    if proc is not None and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=3)


def build(tmp, test):
    go = os.environ.get("GO", "go")
    cargo = os.environ.get("CARGO", "cargo")
    cargo_env = {**os.environ, "CARGO_TARGET_DIR": str(tmp / "rust-target")}
    if test:
        subprocess.run(
            [sys.executable, "-m", "unittest", "-v"], cwd=ROOT / "backend",
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}, check=True,
        )
        subprocess.run([go, "test", "-v", "main.go", "main_test.go"], cwd=ROOT / "gateway", check=True)
        subprocess.run([cargo, "test", "--locked"], cwd=ROOT / "rust-client", env=cargo_env, check=True)
    gateway = tmp / "gateway"
    subprocess.run([go, "build", "-o", gateway, "main.go"], cwd=ROOT / "gateway", check=True)
    subprocess.run([cargo, "build", "--locked", "--quiet"], cwd=ROOT / "rust-client", env=cargo_env, check=True)
    return gateway, tmp / "rust-target" / "debug" / "sd-reliability-client"


def experiment(tmp, gateway, client):
    db = tmp / "reservas.sqlite3"
    rust = proxy = None
    with make_server(db) as backend:
        backend_thread = threading.Thread(target=backend.serve_forever, daemon=True)
        backend_thread.start()
        try:
            proxy = subprocess.Popen(
                [gateway, "-listen-port", "0", "-upstream",
                 f"http://127.0.0.1:{backend.server_port}", "-timeout", "1s"],
                stdout=subprocess.PIPE, text=True, encoding="utf-8",
            )
            prefix, sep, port = Lines(proxy.stdout).next().partition("=")
            require((prefix, sep) == ("GATEWAY_PORT", "=") and port.isdecimal(), "porta do gateway ausente")
            rust = subprocess.Popen(
                [client, port], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                text=True, encoding="utf-8",
            )
            results = Lines(rust.stdout)
            require(backend.barrier.first_ready.wait(timeout=12), "backend não chegou à barreira após o commit")
            before_count, stored = snapshot(db)
            require(before_count == 1 and len(stored) == 1, "commit inicial não encontrado")
            status, body, location = stored[0]
            timeout = results.result("timeout", 504)
            require(status == 201 and timeout["location"] is None, "metadados iniciais inesperados")
            require(not backend.barrier.release.is_set(), "barreira liberada antes do timeout")
            print(f"Commit visível com resposta ainda retida: {before_count} reserva, status armazenado {status}.")
            print(f"Tentativa original: {timeout['request_id']} -> HTTP {timeout['status']}.")

            rust.stdin.write("retry\n")
            rust.stdin.flush()
            replay = results.result("replay", 201)
            fresh = results.result("fresh", 409)
            require(rust.wait(timeout=10) == 0, "cliente Rust falhou")
            require((replay["status"], replay["body"].encode(), replay["location"]) ==
                    (status, body, location), "replay diverge da resposta persistida")
            after_count, after_stored = snapshot(db)
            require(before_count == after_count == 1 and after_stored == stored, "houve outra reserva 201")
            ids = [row["request_id"] for row in (timeout, replay, fresh)]
            require(len(set(ids)) == 3, "ID de tentativa repetido")
            expected_audit = [(ids[0], 201, True), (ids[1], 201, False), (ids[2], 409, False)]
            with backend.barrier.log_lock:
                require(backend.barrier.ready_responses == expected_audit, "IDs não correspondem no backend")
            require(not backend.barrier.release.is_set(), "resposta inicial deveria continuar retida")
            print(f"Mesma chave e intenção: {ids[1]} -> HTTP {replay['status']}; corpo e Location idênticos.")
            print(f"Location: {location}")
            print(f"Nova chave, mesmo assento: {ids[2]} -> HTTP {fresh['status']} seat_taken.")
            print(f"Reservas após as três tentativas: {after_count}. IDs distintos correlacionados no backend.")
        finally:
            backend.barrier.release.set()
            stop(rust)
            stop(proxy)
            backend.shutdown()
            backend_thread.join(timeout=5)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--test", action="store_true", help="roda também testes Python, Go e Rust")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="sd-ep08-") as path:
        tmp = Path(path)
        experiment(tmp, *build(tmp, args.test))


if __name__ == "__main__":
    main()
