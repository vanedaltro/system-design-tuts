"""Um comando compila os dois executáveis, verifica paridade e roda os demais casos."""
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile

from oracle import run


ROOT = Path(__file__).resolve().parent


def seeded_fixture(seed):
    rng = random.Random(seed)
    viewers = [f"u{i}" for i in range(8)]
    authors = viewers[:5]
    rows = []
    for viewer in viewers:
        for author in authors:
            if rng.random() < 0.5:
                edge = f"F {viewer} {author}"
                rows += [edge] * rng.randint(1, 2)
    for i in range(30):
        post = f"P p{i:02d} {rng.choice(authors)} {rng.randrange(4)} {rng.choice(('public', 'private'))}"
        rows += [post] * rng.randint(1, 2)
    rng.shuffle(rows)
    rows += [f"Q {viewer} {k}" for viewer in viewers for k in (0, 1, 3, 40)]
    return rows


def check(rows, binaries, expected=None):
    want = list(run(rows))
    if expected is not None and want != expected:
        raise AssertionError((want, expected))
    for path in binaries:
        resp = subprocess.run([path], input="\n".join(rows) + "\n", text=True,
                              capture_output=True, check=True, timeout=5)
        got = resp.stdout.splitlines()
        if got != want:
            raise AssertionError((path.name, want, got))


def main():
    with tempfile.TemporaryDirectory(prefix="sd13-") as work:
        suffix = ".exe" if os.name == "nt" else ""
        go, rust = [Path(work, name + suffix) for name in ("push", "hybrid")]
        subprocess.run([os.getenv("GO", "go"), "build", "-o", go, ROOT / "push.go"],
                       check=True, timeout=180)
        subprocess.run([os.getenv("RUSTC", "rustc"), "--edition=2021", "-D", "warnings",
                        ROOT / "hybrid.rs", "-o", rust], check=True, timeout=120)
        binaries = (go, rust)
        check((ROOT / "feed.txt").read_text().splitlines(), binaries, [
            "ana|p5,p4,p1,p2", "bia|p4,p1,p2,p6", "cai|p2,p6",
            "pop|p3,p2,p6", "staff|", "outsider|p7", "ana|",
        ])
        for binary, stats in zip(binaries, ("push=10 pull=0", "push=4 pull=2")):
            resp = subprocess.run([binary], input=(ROOT / "feed.txt").read_text(), text=True,
                                  env={**os.environ, "FEED_STATS": "1"}, capture_output=True,
                                  check=True, timeout=5)
            if resp.stderr.strip() != stats:
                raise AssertionError((binary.name, stats, resp.stderr))
        for seed in range(100):
            check(seeded_fixture(seed), binaries)
        invalid = "P abc ana 1 public\nP abc ana 1 private\nQ ana 1\n"
        for command in ([sys.executable, ROOT / "oracle.py"], [go], [rust]):
            p = subprocess.run(command, input=invalid, text=True, capture_output=True, timeout=5)
            if p.returncode == 0 or p.stdout:
                raise AssertionError("aceitou ID incompatível")
    subprocess.run([sys.executable, ROOT / "microcasos.py"], check=True)
    print("Feed: 101 fixtures, 3.207 consultas, paridade Python/Go/Rust mais contadores de caminhos e conflito de ID.")


if __name__ == "__main__":
    main()
