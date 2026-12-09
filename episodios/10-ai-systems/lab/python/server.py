"""API experimental: ID de evento fica no servidor, não no JSON."""
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from model import MAX_CONTEXT, REVISIONS, VOCAB, Service

ROUTE = "/v1/tickets/generate"
# Tokens propositalmente públicos, só para o isolamento de fixtures locais.
IDENTITIES = {"lab-event-a": "evento-a", "lab-event-b": "evento-b", "lab-demo": "demo"}


def validate(obj):
    if not isinstance(obj, dict) or set(obj) != {"revision", "prefix", "suffix", "new_tokens"}:
        raise ValueError
    revision = obj["revision"]
    prefix, suffix, count = obj["prefix"], obj["suffix"], obj["new_tokens"]
    if not isinstance(revision, str) or revision not in REVISIONS:
        raise ValueError
    if type(count) is not int or not 1 <= count <= 8:
        raise ValueError
    for seq in (prefix, suffix):
        if not isinstance(seq, list) or not seq or any(type(x) is not int or not 0 <= x < VOCAB for x in seq):
            raise ValueError
    if len(prefix) + len(suffix) + count - 1 > MAX_CONTEXT:
        raise ValueError
    return revision, tuple(prefix), tuple(suffix), count


def reject_duplicate_fields(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError
        result[k] = v
    return result


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # Não registrar tokens, prompts ou logits.

    def reply(self, status, obj):
        body = json.dumps(obj, separators=(",", ":"), allow_nan=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        if status == 401:
            self.send_header("WWW-Authenticate", 'Bearer realm="lab"')
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path != ROUTE:
            return self.reply(404, {"error": "not_found"})
        values = self.headers.get_all("Authorization", [])
        parts = values[0].split() if len(values) == 1 else []
        namespace = IDENTITIES.get(parts[1]) if len(parts) == 2 and parts[0].lower() == "bearer" else None
        if namespace is None:
            return self.reply(401, {"error": "unauthenticated"})
        if self.headers.get_content_type() != "application/json":
            return self.reply(415, {"error": "unsupported_media_type"})
        lengths = self.headers.get_all("Content-Length", [])
        if len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdecimal() or len(lengths[0]) > 6:
            return self.reply(400, {"error": "invalid_length"})
        size = int(lengths[0])
        if size > 16 * 1024:
            return self.reply(413, {"error": "too_large"})
        try:
            parsed = json.loads(self.rfile.read(size), object_pairs_hook=reject_duplicate_fields)
            args = validate(parsed)
        except (ValueError, RecursionError):
            return self.reply(400, {"error": "invalid_payload"})
        return self.reply(200, self.server.engine.generate(namespace, *args))


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", int(os.getenv("PORT", "8211"))), Handler) as srv:
        srv.engine = Service()
        print(f"PORT={srv.server_port}", flush=True)
        srv.serve_forever()
