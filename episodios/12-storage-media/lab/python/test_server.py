import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch

from server import MAX_UPLOAD, Pipeline


class PipelineTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "incoming").mkdir()
        self.p = Pipeline(self.root)
        self.body = b"fixture-binaria"
        self.body_sha = hashlib.sha256(self.body).hexdigest()

    def add(self, size=None, sha=None):
        status, value = self.p.create({"size": size or len(self.body), "sha256": sha or self.body_sha})
        self.assertEqual(status, 201)
        return value["id"]

    def upload(self, id):
        (self.root / "incoming" / f"{id}.mp4").write_bytes(self.body)

    def test_invalid_size_metadata(self):
        status, _ = self.p.create({"size": MAX_UPLOAD + 1, "sha256": self.body_sha})
        self.assertEqual(status, 400)
        self.assertEqual(len(self.p.rows), 0)

    def test_missing_size_and_checksum_never_process(self):
        with patch("server.validate_media") as validated:
            id = self.add()
            self.assertEqual(self.p.complete(id), (409, {"error": "object_missing"}))
            for other, reason in ((self.add(size=1), "size_mismatch"),
                                  (self.add(sha="0"*64), "checksum_mismatch")):
                self.upload(other)
                status, value = self.p.complete(other)
                self.assertEqual((status, value["state"], value["reason"]), (422, "rejected", reason))
                self.assertNotIn("playback", value)
            validated.assert_not_called()

    def test_duplicate_while_processing_causes_one_publish(self):
        id = self.add()
        self.upload(id)
        entered, release = threading.Event(), threading.Event()
        results = []

        def pack(*_):
            entered.set()
            if not release.wait(timeout=2):
                raise RuntimeError("barreira do teste não foi liberada")
            return 3

        with patch("server.validate_media"), patch("server.package", side_effect=pack) as packaged:
            t = threading.Thread(target=lambda: results.append(self.p.complete(id)))
            t.start()
            try:
                self.assertTrue(entered.wait(timeout=2))
                status, value = self.p.complete(id)
                self.assertEqual((status, value["state"]), (202, "processing"))
                self.assertNotIn("playback", value)
            finally:
                release.set()
                t.join(timeout=3)
            self.assertFalse(t.is_alive())
            self.assertEqual(self.p.complete(id), results[0])
            self.assertEqual(results[0][1]["ready_transitions"], 1)
            packaged.assert_called_once()
