from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
import json
from pathlib import Path
import tempfile
import threading
import unittest

from server import make_server


class HTTPTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "test.sqlite"
        self.start()
        self.addCleanup(self.stop)

    def start(self):
        self.server = make_server(self.db, 0)
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": .01})
        self.thread.start()

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def request(self, method, path, body=None, headers=None):
        conn = HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        try:
            conn.request(method, path, body=body, headers=headers or {})
            response = conn.getresponse()
            return response.status, response.read(), response.getheader("Location")
        finally:
            conn.close()

    def post(self, key, body=b'{"seat":"A-12"}'):
        return self.request("POST", "/v1/reservations", body, {
            "Content-Type": "application/json", "Idempotency-Key": key,
        })

    def test_persistent_exact_replay_and_decimal_id(self):
        first = self.post("sample")
        self.stop()
        self.start()
        self.assertEqual(first, self.post("sample", b'{ "seat": "A-12" }'))
        status, body, location = first
        self.assertEqual(status, 201)
        self.assertEqual(json.loads(body), {"id": "9007199254740993", "seat": "A-12"})
        self.assertEqual(location, "/v1/reservations/9007199254740993")
        self.assertEqual(self.request("GET", location)[:2], (200, body))
        self.assertEqual(self.request("GET", "/v1/reservations/9007199254740992")[0], 404)

    def test_same_key_different_intent(self):
        self.post("same-key")
        status, body, location = self.post("same-key", b'{"seat":"A-13"}')
        self.assertEqual((status, json.loads(body), location), (409, {"error": "idempotency_conflict"}, None))
        self.assertEqual(self.post("fresh", b'{"seat":"A-13"}')[0], 201)

    def test_same_seat_different_keys(self):
        self.assertEqual(self.post("first")[0], 201)
        conflict = self.post("second")
        self.assertEqual(conflict, self.post("second"))
        self.assertEqual(json.loads(conflict[1]), {"error": "seat_taken"})

    def test_concurrent_same_key_replays_one_result(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: self.post("same"), range(4)))
        self.assertEqual(len(set(results)), 1)
        self.assertEqual(results[0][0], 201)
        nxt = self.post("different", b'{"seat":"A-13"}')
        self.assertEqual(json.loads(nxt[1])["id"], "9007199254740994")

    def test_validation_errors_do_not_claim_key(self):
        self.assertEqual(self.post("key", b'{"seat":"A-12","seat":"A-13"}')[0], 400)
        self.assertEqual(self.post("key", b'{"seat":"A-12","account":"other"}')[0], 400)
        self.assertEqual(self.post("bad key")[0], 400)
        self.assertEqual(self.post("key")[0], 201)
