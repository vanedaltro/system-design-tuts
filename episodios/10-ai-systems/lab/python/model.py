"""Mini-Transformer causal de um bloco. Pesos sintéticos, não treinados."""
from collections import OrderedDict
from dataclasses import dataclass
import math
import threading
from time import perf_counter_ns

import numpy as np

VOCAB = 64
MAX_CONTEXT = 256
TOKEN_SCHEMA = "ids-v1"
REVISIONS = {"modelo-a": 11, "modelo-b": 23}


@dataclass(frozen=True)
class KV:
    k: np.ndarray
    v: np.ndarray

    def fork(self):
        # A geração de uma requisição nunca modifica o snapshot compartilhado.
        return KV(self.k.copy(), self.v.copy())


def layer_norm(x):
    center = x - x.mean(axis=-1, keepdims=True)
    return center / np.sqrt((center * center).mean(axis=-1, keepdims=True) + 1e-5)


class Transformer:
    def __init__(self, seed):
        rng = np.random.default_rng(seed)
        self.d, self.heads = 32, 4
        self.h = self.d // self.heads

        def weight(a, b):
            return rng.normal(0, 1 / math.sqrt(a), (a, b))

        self.embedding = rng.normal(0, 0.4, (VOCAB, self.d))
        self.position = rng.normal(0, 0.2, (MAX_CONTEXT, self.d))
        self.wq, self.wk, self.wv, self.wo = [weight(self.d, self.d) for _ in range(4)]
        self.w1, self.w2 = weight(self.d, 48), weight(48, self.d)
        self.readout = weight(self.d, VOCAB)

    def forward(self, tokens, previous=None):
        start = 0 if previous is None else previous.k.shape[1]
        pos = np.arange(start, start + len(tokens))
        x = self.embedding[list(tokens)] + self.position[pos]
        xn = layer_norm(x)

        def heads(w):
            return (xn @ w).reshape(len(tokens), self.heads, self.h).transpose(1, 0, 2)

        q, k, v = heads(self.wq), heads(self.wk), heads(self.wv)
        if previous is not None:
            k = np.concatenate((previous.k, k), axis=1)
            v = np.concatenate((previous.v, v), axis=1)

        scores = (q @ k.transpose(0, 2, 1)) / math.sqrt(self.h)
        causal = np.arange(k.shape[1])[None, :] <= pos[:, None]
        scores = np.where(causal[None, :, :], scores, -np.inf)
        weights = np.exp(scores - scores.max(axis=-1, keepdims=True))
        weights /= weights.sum(axis=-1, keepdims=True)
        attention = (weights @ v).transpose(1, 0, 2).reshape(len(tokens), self.d)
        y = x + attention @ self.wo
        y = y + np.tanh(layer_norm(y) @ self.w1) @ self.w2
        return layer_norm(y) @ self.readout, KV(k, v)

    def steps(self, last_logits, state, count):
        ids, all_logits = [], []
        for i in range(count):
            ids.append(int(np.argmax(last_logits)))
            all_logits.append(last_logits.tolist())
            if i + 1 < count:
                logits, state = self.forward([ids[-1]], state)
                last_logits = logits[-1]
        return ids, all_logits

    def reference(self, prefix, suffix, count):
        # Oráculo de teste: recomputa todos os tokens da sequência a cada passo.
        sequence = list(prefix + suffix)
        ids, all_logits = [], []
        for _ in range(count):
            logits, _ = self.forward(sequence)
            ids.append(int(np.argmax(logits[-1])))
            all_logits.append(logits[-1].tolist())
            sequence.append(ids[-1])
        return ids, all_logits


class PrefixStore:
    def __init__(self, capacity=8):
        self.capacity = capacity
        self.entries = OrderedDict()
        self.lock = threading.Lock()

    def borrow(self, namespace, revision, prefix, model):
        key = (namespace, revision, TOKEN_SCHEMA, prefix)
        with self.lock:
            saved = self.entries.get(key)
            hit = saved is not None
            if not hit:
                _, saved = model.forward(prefix)
                saved.k.flags.writeable = saved.v.flags.writeable = False
                self.entries[key] = saved
                if len(self.entries) > self.capacity:
                    self.entries.popitem(last=False)
            self.entries.move_to_end(key)
            return saved.fork(), hit


class Service:
    def __init__(self, capacity=8):
        self.models = {name: Transformer(seed) for name, seed in REVISIONS.items()}
        self.store = PrefixStore(capacity)

    def generate(self, namespace, revision, prefix, suffix, count):
        model = self.models[revision]
        started = perf_counter_ns()
        state, hit = self.store.borrow(namespace, revision, prefix, model)
        initial_length = state.k.shape[1]
        logits, state = model.forward(suffix, state)
        first_token = int(np.argmax(logits[-1]))
        first_done = perf_counter_ns()
        ids, all_logits = [first_token], [logits[-1].tolist()]
        if count > 1:
            remaining, state = model.forward([first_token], state)
            later_ids, later_logits = model.steps(remaining[-1], state, count - 1)
            ids.extend(later_ids)
            all_logits.extend(later_logits)
        finished = perf_counter_ns()
        return {
            "tokens": ids, "logits": all_logits,
            "metrics": {
                "prefix_hit": hit,
                "reused_tokens": len(prefix) if hit else 0,
                "prefill_tokens": len(suffix) if hit else len(prefix) + len(suffix),
                "initial_kv_tokens": initial_length,
                "decode_steps": count - 1,
                "prefill_us": (first_done - started) / 1000,
                "decode_us": (finished - first_done) / 1000,
            },
        }
