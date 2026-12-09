"""Passe a URL do gateway local. Use um banco de laboratório, não produção."""
import json
import sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4


def call(base, route, *, seat=None, key=None):
    body = json.dumps({"seat": seat}).encode() if seat is not None else None
    headers = {"Content-Type": "application/json"} if body else {}
    if key is not None:
        headers["Idempotency-Key"] = key
    try:
        response = urlopen(Request(base + route, body, headers), timeout=5)
    except HTTPError as error:
        response = error
    with response:
        return response.status, response.headers, response.read()


def main():
    base = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:8100"
    key = uuid4().hex
    # A mesma rodada usa um banco limpo ou um assento ainda livre.
    seat = sys.argv[2] if len(sys.argv) > 2 else "A-12"
    route = "/v1/reservations"
    status, headers, body = call(base, route, seat=seat, key=key)
    assert status == 201, (status, body)
    obj = json.loads(body)
    assert obj["seat"] == seat and isinstance(obj["id"], str) and int(obj["id"]) > 2**53
    path = headers["Location"]
    assert path == f"{route}/{obj['id']}", path
    s2, h2, b2 = call(base, route, seat=seat, key=key)
    assert (s2, h2["Location"], b2) == (201, path, body)
    s3, _, b3 = call(base, path)
    assert s3 == 200 and json.loads(b3) == obj
    s4, _, b4 = call(base, route, seat="B-9", key=key)
    assert s4 == 409 and json.loads(b4)["error"] == "idempotency_conflict"
    s5, _, b5 = call(base, route, seat=seat, key=uuid4().hex)
    assert s5 == 409 and json.loads(b5)["error"] == "seat_taken"
    print("OK: 5 chamadas via gateway, um único ID e dois tipos de conflito")


if __name__ == "__main__":
    main()
