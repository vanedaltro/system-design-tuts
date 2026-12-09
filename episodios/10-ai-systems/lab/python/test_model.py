import unittest

import numpy as np

from model import Service, Transformer
from server import validate

PREFIX = tuple((i * 7 + 5) % 64 for i in range(96))
SUFFIX = (3, 9, 11, 27)
REV = "modelo-a"


class ModelTests(unittest.TestCase):
    def test_prefix_causal_no_future_attention(self):
        model = Transformer(11)
        prefix, _ = model.forward(PREFIX)
        full, _ = model.forward(PREFIX + SUFFIX)
        np.testing.assert_allclose(prefix, full[:len(PREFIX)], rtol=0, atol=1e-10)

    def test_cold_and_warm_match_no_cache_reference(self):
        engine = Service()
        for revision, model in engine.models.items():
            expected_ids, expected_logits = model.reference(PREFIX, SUFFIX, 6)
            for expected_hit in (False, True):
                out = engine.generate("evento-a", revision, PREFIX, SUFFIX, 6)
                self.assertEqual(out["tokens"], expected_ids)
                np.testing.assert_allclose(out["logits"], expected_logits, rtol=0, atol=1e-10)
                self.assertEqual(out["metrics"]["prefix_hit"], expected_hit)
                self.assertEqual(out["metrics"]["reused_tokens"], 96 if expected_hit else 0)
                self.assertEqual(out["metrics"]["prefill_tokens"], 4 if expected_hit else 100)

    def test_prefix_revision_namespace_key(self):
        engine = Service()
        for namespace, revision, prefix, hit in (
            ("evento-a", REV, PREFIX, False), ("evento-a", REV, PREFIX, True),
            ("evento-a", REV, PREFIX[:-1] + (2,), False),
            ("evento-a", "modelo-b", PREFIX, False),
            ("evento-b", REV, PREFIX, False), ("demo", REV, PREFIX, False),
            ("evento-a", REV, PREFIX, True),
        ):
            out = engine.generate(namespace, revision, prefix, SUFFIX, 6)
            self.assertEqual(out["metrics"]["prefix_hit"], hit)

    def test_each_request_gets_independent_working_cache(self):
        engine = Service()
        saved_1, _ = engine.store.borrow("evento-a", REV, PREFIX, engine.models[REV])
        saved_2, _ = engine.store.borrow("evento-a", REV, PREFIX, engine.models[REV])
        self.assertFalse(np.shares_memory(saved_1.k, saved_2.k))
        self.assertFalse(np.shares_memory(saved_1.v, saved_2.v))
        copy = saved_2.k.copy()
        saved_1.k[:] = 0
        _, longer = engine.models[REV].forward(SUFFIX, saved_1)
        self.assertEqual(longer.k.shape[1], 100)
        saved_3, _ = engine.store.borrow("evento-a", REV, PREFIX, engine.models[REV])
        np.testing.assert_array_equal(saved_3.k, copy)

    def test_bounded_lru(self):
        engine = Service(capacity=1)
        for namespace in ("evento-a", "demo", "evento-a"):
            result = engine.generate(namespace, REV, PREFIX, SUFFIX, 1)
            self.assertFalse(result["metrics"]["prefix_hit"])
            self.assertEqual(len(engine.store.entries), 1)

    def test_payload_limits(self):
        valid = dict(revision=REV, prefix=[3], suffix=[6], new_tokens=1)
        self.assertEqual(validate(valid), (REV, (3,), (6,), 1))
        for patch in (dict(prefix=[True]), dict(prefix=[64]), dict(prefix=[]),
                      dict(suffix=[6] * 256), dict(new_tokens=9),
                      dict(revision="sem-modelo"), dict(namespace="demo")):
            with self.assertRaises(ValueError):
                validate({**valid, **patch})
