"""Compare o HTTP real e o OpenAPI publicado nos runtimes locais."""
import json
import sys
from urllib.error import HTTPError
from urllib.request import urlopen

CASES = [
    ("/healthz", 200, {"status": "ok"}),
    ("/v1/seats/12", 200, {"seat_id": "12", "available": True}),
    ("/v1/seats/99", 404, {"error": "seat_not_found"}),
]


def request(base, path):
    try:
        response = urlopen(base.rstrip("/") + path, timeout=5)
    except HTTPError as error:
        response = error
    with response:
        media_type = response.headers.get_content_type()
        assert media_type == "application/json" or (
            path == "/openapi.json" and media_type in {"application/vnd.oai.openapi+json"}
        ), (base, path, media_type)
        return response.status, json.load(response)


def check(base):
    for path, status, expected in CASES:
        assert request(base, path) == (status, expected), (base, path)
    status, document = request(base, "/openapi.json")
    assert status == 200 and document["openapi"].startswith("3."), base
    paths = document["paths"]
    assert "200" in paths["/healthz"]["get"]["responses"], base
    seat_routes = [p for p in paths if p.startswith("/v1/seats/{") and p.endswith("}")]
    assert len(seat_routes) == 1, (base, seat_routes)
    operation = paths[seat_routes[0]]["get"]
    assert {"200", "404"} <= operation["responses"].keys(), base
    path_params = operation.get("parameters", []) + paths[seat_routes[0]].get("parameters", [])
    assert any(p.get("in") == "path" and p.get("required") and
               p.get("schema", {}).get("type") == "string" for p in path_params), base


if __name__ == "__main__":
    defaults = [f"http://127.0.0.1:{port}" for port in (8001, 8002, 8003)]
    for base in sys.argv[1:] or defaults:
        check(base)
        print(f"OK: {base} (3 casos HTTP + contrato OpenAPI)")
