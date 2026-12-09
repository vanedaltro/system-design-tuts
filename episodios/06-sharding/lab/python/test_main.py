import unittest

from main import SHARDS, distribute, owner, reserve


class ShardingTests(unittest.TestCase):
    def test_distributions(self):
        self.assertEqual(distribute(False), [6400, 534, 533, 533])
        self.assertEqual(distribute(True), [1999, 2000, 2001, 2000])

    def test_stable_owner_and_scoped_identity(self):
        for by_seat, shard in ((False, 0), (True, 1)):
            stores = [set() for _ in range(SHARDS)]
            self.assertEqual(owner(0, 13, by_seat), shard)
            self.assertEqual(owner(4, 13, by_seat), shard)
            self.assertEqual(reserve(stores, 0, 13, by_seat), (shard, "aceito"))
            self.assertEqual(reserve(stores, 0, 13, by_seat), (shard, "ocupado"))
            self.assertEqual(reserve(stores, 4, 13, by_seat), (shard, "aceito"))
            self.assertEqual(len(stores[shard]), 2)
