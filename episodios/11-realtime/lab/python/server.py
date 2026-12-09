"""Estado de dois shows fictícios; registro retido em memória."""
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import re
from threading import Condition
from time import monotonic
from urllib.parse import urlsplit

START, SEATS, RETENTION = 100, 10, 4
DELTAS = (-1, -1, 1, -1, -1, 1)
LAST = START + len(DELTAS)
ROUTE = re.compile(r"/v1/shows/(a|b)/(snapshot|events)")
CONTROL = re.compile(r"/lab/shows/(a|b)/advance")


class Show:
    def __init__(self):
        self.lock = Condition()
        self.cursor, self.available = START, SEATS
        self.retained = deque(maxlen=RETENTION)

    def snapshot(self):
        with self.lock:
            # As duas leituras pertencem à mesma versão.
            return {"cursor": self.cursor, "available": self.available}

    def advance(self, through):
        if not START <= through <= LAST:
            raise ValueError("cursor fora da fixture")
        with self.lock:
            while self.cursor < through:
                delta = DELTAS[self.cursor - START]
                self.cursor += 1
                self.available += delta
                self.retained.append((self.cursor, delta))
            state = {"cursor": self.cursor, "available": self.available}
            self.lock.notify_all()
            return state

    def read_after(self, cursor, wait=0):
        deadline = monotonic() + wait
        with self.lock:
            while True:
                low = self.retained[0][0] - 1 if self.retained else self.cursor
                if cursor < low:
                    return 410, []
                if cursor > self.cursor:
                    return 409, []
                tail = [item for item in self.retained if item[0] > cursor]
                left = deadline - monotonic()
                if tail or left <= 0:
                    return 200, tail
                self.lock.wait(left)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, value):
        data = json.dumps(value, separators=(",", ":")).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        url = urlsplit(self.path)
        match = ROUTE.fullmatch(url.path)
        if not match:
            return self.reply(404, {"error": "not_found"})
        show = self.server.shows[match[1]]
        if match[2] == "snapshot" and not url.query:
            return self.reply(200, show.snapshot())
        if match[2] != "events":
            return self.reply(400, {"error": "invalid_query"})
        batch = re.fullmatch(r"limit=([1-6])", url.query) if url.query else None
        if url.query and batch is None:
            return self.reply(400, {"error": "invalid_limit"})
        limit = int(batch[1]) if batch is not None else 6
        headers = self.headers.get_all("Last-Event-ID", [])
        if not headers:
            cursor = show.snapshot()["cursor"]
        elif len(headers) == 1 and re.fullmatch(r"[0-9]{1,9}", headers[0]):
            cursor = int(headers[0])
        else:
            return self.reply(400, {"error": "invalid_cursor"})
        status, pending = show.read_after(cursor)
        if status == 410:
            return self.reply(410, {"error": "cursor_expired"})
        if status == 409:
            return self.reply(409, {"error": "cursor_ahead"})

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache, no-transform")
        self.end_headers()
        try:
            self.wfile.write(b": connected\n\n")
            self.wfile.flush()
            while limit:
                for event_id, delta in pending[:limit]:
                    message = f'id: {event_id}\nevent: seat\ndata: {{"delta":{delta}}}\n\n'
                    self.wfile.write(message.encode())
                    self.wfile.flush()
                    cursor, limit = event_id, limit - 1
                if not limit:
                    return
                status, pending = show.read_after(cursor, wait=3)
                # Já houve 200; encerramos e o cliente reconecta para negociar o cursor.
                if status != 200 or not pending:
                    return
        except (BrokenPipeError, ConnectionResetError):
            return

    def do_POST(self):
        url = urlsplit(self.path)
        match = CONTROL.fullmatch(url.path)
        to = re.fullmatch(r"to=([0-9]{3})", url.query)
        if not match:
            return self.reply(404, {"error": "not_found"})
        if not to or not START <= int(to[1]) <= LAST:
            return self.reply(400, {"error": "invalid_fixture"})
        return self.reply(200, self.server.shows[match[1]].advance(int(to[1])))


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", int(os.getenv("PORT", "8221"))), Handler) as srv:
        srv.shows = {name: Show() for name in ("a", "b")}
        print(f"PORT={srv.server_port}", flush=True)
        srv.serve_forever()
