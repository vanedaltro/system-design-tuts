import sqlite3
import tempfile
import unittest

from demo import Lab, SimulatedCrash


class OutboxTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.lab = Lab(self.directory.name)

    def restart(self):
        self.lab = Lab(self.directory.name)

    def test_atomic_producer_rollback(self):
        with self.assertRaises(SimulatedCrash):
            self.lab.reserve("R-1", "A-1", crash=True)
        self.restart()
        self.assertEqual(self.lab.counts()["reservations"], 0)
        self.assertEqual(self.lab.counts()["pending_outbox"], 0)
        self.assertFalse(self.lab.dispatch_one())

    def test_seat_conflict_creates_no_extra_event(self):
        self.lab.reserve("R-1", "A-1")
        with self.assertRaises(sqlite3.IntegrityError):
            self.lab.reserve("R-2", "A-1")
        self.assertEqual(self.lab.counts()["pending_outbox"], 1)

    def test_durable_dedup_after_duplicate_publish_and_redelivery(self):
        self.lab.reserve("R-1", "A-1")
        with self.assertRaises(SimulatedCrash):
            self.lab.dispatch_one(crash=True)
        self.assertEqual(self.lab.counts()["pending_outbox"], 1)
        self.restart()
        self.assertTrue(self.lab.dispatch_one())
        self.assertFalse(self.lab.dispatch_one())
        self.assertEqual(self.lab.counts()["deliveries"], 2)
        with self.assertRaises(SimulatedCrash):
            self.lab.consume_one(crash_before_ack=True)
        self.assertEqual(self.lab.counts()["tickets"], 1)
        self.assertEqual(self.lab.counts()["pending_deliveries"], 2)
        self.restart()
        self.assertTrue(self.lab.consume_one())
        self.assertTrue(self.lab.consume_one())
        self.assertFalse(self.lab.consume_one())
        counts = self.lab.counts()
        self.assertEqual(counts["pending_deliveries"], 0)
        self.assertEqual(counts["seen_events"], 1)
        self.assertEqual(counts["tickets"], 1)

    def test_consumer_failure_rolls_back_seen_and_ticket(self):
        self.lab.reserve("R-1", "A-1")
        self.lab.dispatch_one()
        with self.assertRaises(SimulatedCrash):
            self.lab.consume_one(crash_before_commit=True)
        self.restart()
        self.assertEqual(self.lab.counts()["seen_events"], 0)
        self.assertEqual(self.lab.counts()["tickets"], 0)
        self.assertEqual(self.lab.counts()["pending_deliveries"], 1)
        self.assertTrue(self.lab.consume_one())
        self.assertEqual(self.lab.counts()["tickets"], 1)
