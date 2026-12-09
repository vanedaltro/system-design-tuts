"""Loopback-only reservation lab; this is not an authenticated production API."""
import argparse
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import re
import sqlite3

FIRST_ID = 2**53 + 1
ACCOUNT = "local-demo"
ID_RE = re.compile(r"/v1/reservations/([1-9][0-9]{0,18})")
KEY_RE = re.compile(r"[A-Za-z0-9_-]{1,128}")
SEAT_RE = re.compile(r"[A-Z]-[1-9][0-9]{0,3}")


def encoded(value):
    return json.dumps(value, separators=(",", ":")).encode("utf-8")


def no_duplicate_fields(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("duplicate field")
        obj[key] = value
    return obj


def init(path):
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS reservations(
            id INTEGER PRIMARY KEY, account TEXT NOT NULL, seat TEXT NOT NULL,
            UNIQUE(account, seat)
        );
        CREATE TABLE IF NOT EXISTS idempotency(
            account TEXT NOT NULL, key TEXT NOT NULL, seat TEXT NOT NULL,
            status INTEGER NOT NULL, body BLOB NOT NULL, location TEXT,
            PRIMARY KEY(account,key)
        );
        """)


def reserve(path, key, seat):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        prior = db.execute(
            "SELECT seat,status,body,location FROM idempotency WHERE account=? AND key=?",
            (ACCOUNT, key),
        ).fetchone()
        if prior is not None:
            previous_seat, status, body, location = prior
            if previous_seat != seat:
                return 409, encoded({"error": "idempotency_conflict"}), None
            return status, body, location

        taken = db.execute(
            "SELECT 1 FROM reservations WHERE account=? AND seat=?", (ACCOUNT, seat)
        ).fetchone()
        if taken:
            status, body, location = 409, encoded({"error": "seat_taken"}), None
        else:
            rid = db.execute(
                "SELECT coalesce(max(id) + 1, ?) FROM reservations", (FIRST_ID,)
            ).fetchone()[0]
            db.execute(
                "INSERT INTO reservations(id,account,seat) VALUES (?,?,?)", (rid, ACCOUNT, seat)
            )
            status = 201
            body = encoded({"id": str(rid), "seat": seat})
            location = f"/v1/reservations/{rid}"
        db.execute(
            "INSERT INTO idempotency VALUES (?,?,?,?,?,?)",
            (ACCOUNT, key, seat, status, body, location),
        )
        return status, body, location


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def respond(self, status, body, location=None):
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        if location is not None:
            self.send_header("Location", location)
        self.end_headers()
        self.wfile.write(body)

    def error(self, status, reason):
        self.respond(status, encoded({"error": reason}))

    def do_POST(self):
        if self.path != "/v1/reservations":
            return self.error(404, "not_found")
        keys = self.headers.get_all("Idempotency-Key", [])
        if len(keys) != 1 or not KEY_RE.fullmatch(keys[0]):
            return self.error(400, "invalid_idempotency_key")
        if self.headers.get_content_type() != "application/json":
            return self.error(415, "unsupported_media_type")
        lengths = self.headers.get_all("Content-Length", [])
        if (len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,8}", lengths[0])
                or self.headers.get_all("Transfer-Encoding")):
            return self.error(400, "invalid_content_length")
        length = int(lengths[0])
        if length > 4096:
            return self.error(413, "payload_too_large")
        try:
            body = json.loads(self.rfile.read(length).decode("utf-8"), object_pairs_hook=no_duplicate_fields)
            if (not isinstance(body, dict) or set(body) != {"seat"}
                    or not isinstance(body["seat"], str) or not SEAT_RE.fullmatch(body["seat"])):
                raise ValueError("invalid seat")
        except (ValueError, RecursionError):
            return self.error(400, "invalid_body")
        self.respond(*reserve(self.server.database_path, keys[0], body["seat"]))

    def do_GET(self):
        match = ID_RE.fullmatch(self.path)
        if match is None or (rid := int(match[1])) > 2**63 - 1:
            return self.error(404, "not_found")
        with closing(sqlite3.connect(self.server.database_path)) as db:
            row = db.execute(
                "SELECT id,seat FROM reservations WHERE id=? AND account=?", (rid, ACCOUNT)
            ).fetchone()
        if row is None:
            return self.error(404, "not_found")
        return self.respond(200, encoded({"id": str(row[0]), "seat": row[1]}))


def make_server(path, port=8101):
    init(path)
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.database_path = path
    return server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default="reservations.sqlite")
    parser.add_argument("--port", type=int, default=8101)
    args = parser.parse_args()
    with make_server(args.db, args.port) as server:
        print("Backend: http://127.0.0.1:" + str(server.server_port), flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
