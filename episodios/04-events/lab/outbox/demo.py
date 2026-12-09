"""Outbox transacional com três armazenamentos SQLite independentes."""
import json
import sqlite3
import tempfile
from contextlib import closing, contextmanager
from pathlib import Path


@contextmanager
def transaction(path):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        yield db


class SimulatedCrash(RuntimeError):
    pass


class Lab:
    def __init__(self, directory):
        self.producer, self.broker, self.consumer = (
            Path(directory) / name for name in
            ("producer.db", "broker.db", "consumer.db")
        )
        schemas = (
            (self.producer, """CREATE TABLE IF NOT EXISTS reservations(
                id TEXT PRIMARY KEY, seat TEXT NOT NULL UNIQUE);
                CREATE TABLE IF NOT EXISTS outbox(
                id TEXT PRIMARY KEY, payload TEXT NOT NULL,
                sent INTEGER NOT NULL DEFAULT 0);"""),
            (self.broker, """CREATE TABLE IF NOT EXISTS queue(
                delivery INTEGER PRIMARY KEY AUTOINCREMENT, event TEXT NOT NULL,
                payload TEXT NOT NULL, ack INTEGER NOT NULL DEFAULT 0);"""),
            (self.consumer, """CREATE TABLE IF NOT EXISTS seen(id TEXT PRIMARY KEY);
                CREATE TABLE IF NOT EXISTS tickets(
                reservation TEXT PRIMARY KEY, seat TEXT NOT NULL UNIQUE);"""),
        )
        for path, schema in schemas:
            with closing(sqlite3.connect(path)) as db:
                db.executescript(schema)

    def reserve(self, rid, seat, *, crash=False):
        eid = f"reservation.confirmed:{rid}"
        with transaction(self.producer) as db:
            db.execute("INSERT INTO reservations VALUES (?, ?)", (rid, seat))
            if crash:
                raise SimulatedCrash("Antes de gravar o evento")
            db.execute("INSERT INTO outbox(id,payload) VALUES (?, ?)",
                       (eid, json.dumps({"reservation": rid, "seat": seat})))
        return eid

    def dispatch_one(self, *, crash=False):
        # Um publicador neste laboratório. O broker não deduplica eventos.
        with closing(sqlite3.connect(self.producer)) as db:
            row = db.execute("SELECT id, payload FROM outbox WHERE sent=0 ORDER BY rowid LIMIT 1").fetchone()
        if row is None:
            return False
        with transaction(self.broker) as db:
            db.execute("INSERT INTO queue(event,payload) VALUES (?, ?)", row)
        # Confirmação representa o COMMIT do broker simulado.
        if crash:
            raise SimulatedCrash("Publicação confirmada, outbox ainda pendente")
        with transaction(self.producer) as db:
            db.execute("UPDATE outbox SET sent=1 WHERE id=?", (row[0],))
        return True

    def consume_one(self, *, crash_before_commit=False, crash_before_ack=False):
        with closing(sqlite3.connect(self.broker)) as db:
            row = db.execute(
                "SELECT delivery,event,payload FROM queue WHERE ack=0 ORDER BY delivery LIMIT 1"
            ).fetchone()
        if row is None:
            return False
        delivery, eid, payload = row
        message = json.loads(payload)
        with transaction(self.consumer) as db:
            inserted = db.execute(
                "INSERT INTO seen(id) VALUES (?) ON CONFLICT(id) DO NOTHING", (eid,)
            ).rowcount
            if inserted:
                db.execute("INSERT INTO tickets VALUES (?, ?)",
                           (message["reservation"], message["seat"]))
                if crash_before_commit:
                    raise SimulatedCrash("Antes do commit da emissão")
        if crash_before_ack:
            raise SimulatedCrash("Ingresso emitido, entrega ainda sem ACK")
        with transaction(self.broker) as db:
            db.execute("UPDATE queue SET ack=1 WHERE delivery=?", (delivery,))
        return True

    def counts(self):
        queries = {
            "reservations": (self.producer, "SELECT count(*) FROM reservations"),
            "pending_outbox": (self.producer, "SELECT count(*) FROM outbox WHERE sent=0"),
            "deliveries": (self.broker, "SELECT count(*) FROM queue"),
            "pending_deliveries": (self.broker, "SELECT count(*) FROM queue WHERE ack=0"),
            "seen_events": (self.consumer, "SELECT count(*) FROM seen"),
            "tickets": (self.consumer, "SELECT count(*) FROM tickets"),
        }
        result = {}
        for key, (path, query) in queries.items():
            with closing(sqlite3.connect(path)) as db:
                result[key] = db.execute(query).fetchone()[0]
        return result


def main():
    with tempfile.TemporaryDirectory() as directory:
        lab = Lab(directory)
        lab.reserve("R-100", "A-12")
        try:
            lab.dispatch_one(crash=True)
        except SimulatedCrash as error:
            print(f"Falha simulada: {error}")
        print("Após publicação:", lab.counts())
        lab = Lab(directory)
        lab.dispatch_one()
        try:
            lab.consume_one(crash_before_ack=True)
        except SimulatedCrash as error:
            print(f"Falha simulada: {error}")
        print("Após emissão:", lab.counts())
        lab = Lab(directory)
        while lab.consume_one():
            pass
        print("Após reentregas:", lab.counts())


if __name__ == "__main__":
    main()
