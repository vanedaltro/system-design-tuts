"""Microcasos locais. Não são serviços nem implementações distribuídas."""
from urllib.parse import urlsplit


def alias_add(store, key, url):
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("destino inválido")
    if key in store and store[key] != url:
        return False  # Colisão: não sobrescrever outro destino.
    store[key] = url
    return True


def history_after(log, cursor, page_size):
    # Sequência já atribuída e única na sala. Cursor exclui a última lida.
    return [msg for msg in sorted(log) if msg[0] > cursor][:page_size]


def assign(available, driver, ride):
    # Uma decisão serial, em memória. Não oferece atomicidade entre máquinas.
    if available.get(driver) != "livre":
        return False
    available[driver] = ride
    return True


if __name__ == "__main__":
    aliases = {}
    assert alias_add(aliases, "a7", "https://example.org/artigo")
    assert alias_add(aliases, "a7", "https://example.org/artigo")
    assert not alias_add(aliases, "a7", "https://example.org/outro")
    assert aliases["a7"] == "https://example.org/artigo"

    rows = [(3, "oi novamente"), (1, "oi"), (2, "olá")]
    assert history_after(rows, 1, 1) == [(2, "olá")]
    assert history_after(rows, 2, 1) == [(3, "oi novamente")]
    assert history_after(rows, 3, 1) == []

    drivers = {"d1": "livre"}
    assert assign(drivers, "d1", "corrida-A")
    assert not assign(drivers, "d1", "corrida-B")
    assert drivers == {"d1": "corrida-A"}
    print("Microcasos: colisão de alias, cursor por sala e atribuição exclusiva aprovados.")
