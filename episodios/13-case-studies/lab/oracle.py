"""Oráculo de feed: filtra todos os posts por consulta, depois ordena."""
import sys


def parse(lines):
    follows, posts, queries = set(), {}, []
    for line in lines:
        match line.split():
            case ["F", viewer, author]:
                follows.add((viewer, author))
            case ["P", event, author, timestamp, visibility]:
                post = (author, int(timestamp), visibility)
                if visibility not in {"public", "private"}:
                    raise ValueError("visibilidade inválida")
                if posts.setdefault(event, post) != post:
                    raise ValueError("mesmo ID com conteúdo diferente")
            case ["Q", viewer, k]:
                queries.append((viewer, int(k)))
            case _:
                raise ValueError(f"linha inválida: {line!r}")
    return follows, posts, queries


def run(lines):
    follows, posts, queries = parse(lines)
    for viewer, k in queries:
        visible = [
            (-timestamp, event)
            for event, (author, timestamp, visibility) in posts.items()
            if viewer == author or (
                visibility == "public" and (viewer, author) in follows
            )
        ]
        yield f"{viewer}|{','.join(event for _, event in sorted(visible)[:k])}"


if __name__ == "__main__":
    for row in run(sys.stdin):
        print(row)
