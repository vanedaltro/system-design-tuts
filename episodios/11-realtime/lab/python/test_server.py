import threading
import unittest

from server import DELTAS, SEATS, START, Show


class ShowTests(unittest.TestCase):
    def test_snapshot_and_boundaries(self):
        show = Show()
        self.assertEqual(show.snapshot(), {"cursor": 100, "available": 10})
        show.advance(105)
        self.assertEqual(show.snapshot(), {"cursor": 105, "available": 7})
        self.assertEqual(show.read_after(100), (410, []))
        self.assertEqual(show.read_after(101), (200, [(102, -1), (103, 1), (104, -1), (105, -1)]))
        self.assertEqual(show.read_after(106), (409, []))
        show.advance(106)
        self.assertEqual(show.read_after(105), (200, [(106, 1)]))

    def test_publish_wakes_subscriber(self):
        show = Show()
        seen = []
        ready = threading.Event()

        def subscriber():
            ready.set()
            seen.append(show.read_after(100, wait=1))

        reader = threading.Thread(target=subscriber)
        reader.start()
        self.assertTrue(ready.wait(1))
        show.advance(101)
        reader.join(2)
        self.assertFalse(reader.is_alive())
        self.assertEqual(seen, [(200, [(101, -1)])])

    def test_concurrent_snapshot_pairs_match_their_version(self):
        show = Show()
        ready = threading.Barrier(2)
        readings = []

        def publisher():
            for cursor in range(101, 107):
                ready.wait(timeout=2)
                show.advance(cursor)

        writer = threading.Thread(target=publisher)
        writer.start()
        for _ in range(6):
            ready.wait(timeout=2)
            readings.append(show.snapshot())
        writer.join(2)
        self.assertFalse(writer.is_alive())
        for state in readings:
            index = state["cursor"] - START
            self.assertEqual(state["available"], SEATS + sum(DELTAS[:index]))
