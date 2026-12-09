"""Dois pedidos, duas conexões, um único assento. Use uma base local de testes."""
import os
from pathlib import Path
from queue import Empty, Queue
import subprocess
from threading import Thread
from time import monotonic, sleep
from uuid import uuid4


BASE = ["psql", "-X", "-qAt", "-v", "ON_ERROR_STOP=1"]
SQL = Path(__file__).with_name("reserva.sql").read_text()
SCHEMA = "sd_ep03_" + uuid4().hex


def query(sql):
    return subprocess.check_output(
        [*BASE, "-c", sql], text=True, timeout=12
    ).strip()


class Session:
    """Sessão psql persistente, sem depender de uma biblioteca de driver."""

    def __init__(self, request):
        self.process = subprocess.Popen(
            [*BASE, "-v", f"request={request}"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            encoding="utf-8",
        )
        self.lines = Queue()
        self.reader = Thread(target=self._read, daemon=True)
        self.reader.start()

    def _read(self):
        for line in self.process.stdout:
            self.lines.put(line.rstrip("\n"))
        self.lines.put(None)

    def send(self, sql):
        self.process.stdin.write(sql + "\n")
        self.process.stdin.flush()

    def until(self, marker):
        deadline = monotonic() + 10
        rows = []
        while True:
            try:
                line = self.lines.get(timeout=max(0, deadline - monotonic()))
            except Empty as exc:
                raise RuntimeError(f"Sem confirmação de {marker}") from exc
            if line is None:
                raise RuntimeError("Sessão psql encerrou antes da confirmação")
            if line == marker:
                return rows
            rows.append(line)

    def exchange(self, sql, marker):
        self.send(sql + f"\n\\echo {marker}")
        return self.until(marker)

    def close(self):
        if self.process.poll() is None:
            self.process.terminate()
        self.process.wait(timeout=3)
        self.reader.join(timeout=3)
        self.process.stdin.close()
        self.process.stdout.close()


def main():
    # Os identificadores interpolados são gerados internamente.
    query(f"""
        CREATE SCHEMA {SCHEMA};
        CREATE TABLE {SCHEMA}.seats (
            seat_id integer PRIMARY KEY,
            status text NOT NULL CHECK (status IN ('available', 'reserved')),
            reserved_by text,
            CHECK ((status = 'reserved') = (reserved_by IS NOT NULL))
        );
        INSERT INTO {SCHEMA}.seats VALUES (12, 'available', NULL);
    """)
    sessions = []
    try:
        for label in ("A", "B"):
            sessions.append(Session(label))
        a, b = sessions
        begin = f"""
            SET search_path TO {SCHEMA};
            SET statement_timeout TO '10s';
            BEGIN ISOLATION LEVEL READ COMMITTED;
            SELECT pg_backend_pid();
        """
        pid_a, = a.exchange(begin, "A_READY")
        pid_b, = b.exchange(begin, "B_READY")
        pid_a, pid_b = int(pid_a), int(pid_b)
        if a.exchange(SQL, "A_UPDATED") != ["A"]:
            raise RuntimeError("A deveria atualizar uma linha")
        b.send(SQL + "\n\\echo B_UPDATED")

        # Espera por evidência do bloqueio, não por um sleep de duração arbitrária.
        deadline = monotonic() + 5
        while query(f"SELECT {pid_a} = ANY(pg_blocking_pids({pid_b}))") != "t":
            if monotonic() >= deadline:
                raise RuntimeError("B não apareceu bloqueado por A")
            sleep(0.02)

        print("B ficou bloqueada pela transação A.")
        a.exchange("COMMIT;", "A_COMMITTED")
        if b.until("B_UPDATED"):
            raise RuntimeError("B não deveria atualizar uma linha")
        b.exchange("ROLLBACK;", "B_ROLLED_BACK")
        if query(f"SELECT status || ':' || reserved_by FROM {SCHEMA}.seats") != "reserved:A":
            raise RuntimeError("Estado final inesperado")
        print("A: RETURNING A, COMMIT (sucesso).")
        print("B: RETURNING sem linhas, ROLLBACK (conflito na regra da aplicação).")
        print("Estado final: assento 12 reservado por A.")
    finally:
        for session in sessions:
            session.close()
        query(f"DROP SCHEMA {SCHEMA} CASCADE")


if __name__ == "__main__":
    os.environ.setdefault("PGCONNECT_TIMEOUT", "3")
    main()
