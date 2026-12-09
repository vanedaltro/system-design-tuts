"""API de autorização de brinquedo, exclusivamente local; sem credenciais reais."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
import re

READ = "reservation:read"
CHALLENGE = 'Bearer realm="lab"'
DENIED_SCOPE = CHALLENGE + ', error="insufficient_scope", scope="reservation:read"'
TOKENS = {
    "lab-alice-read": ("alice", READ),
    "lab-bob-read": ("bob", READ),
    "lab-alice-write": ("alice", "reservation:write"),
    "lab-alice-unknown": ("alice", "reservation:unknown"),
}
RESERVATIONS = {"r-1": ("alice", "A-12"), "r-2": ("bob", "B-2")}


def principal(headers):
    values = headers.get_all("Authorization", [])
    if len(values) != 1 or not values[0].isascii():
        return None
    fields = values[0].split()
    if len(fields) != 2 or fields[0].lower() != "bearer":
        return None
    return TOKENS.get(fields[1])


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # Não registrar a credencial nem dados da reserva.

    def reply(self, status, payload, challenge=None):
        body = json.dumps(payload, separators=(",", ":")).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        if challenge:
            self.send_header("WWW-Authenticate", challenge)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        match = re.fullmatch(r"/v1/reservations/([^/?]+)", self.path.split("?", 1)[0])
        if match is None:
            return self.reply(404, {"error": "not_found"})
        p = principal(self.headers)
        if p is None:
            return self.reply(401, {"error": "unauthenticated"}, CHALLENGE)
        subject, scope = p
        if scope != READ:
            return self.reply(403, {"error": "forbidden"}, DENIED_SCOPE)
        rid = match[1]
        row = RESERVATIONS.get(rid)  # Só após autenticação e escopo.
        if row is None or row[0] != subject:
            return self.reply(404, {"error": "not_found"})
        return self.reply(200, {"id": rid, "seat": row[1]})


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", int(os.getenv("PORT", "8201"))), Handler) as srv:
        print(f"PORT={srv.server_port}", flush=True)
        srv.serve_forever()
