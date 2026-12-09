"""Verifica os testes e compara stdout exato dos três executáveis."""

import difflib
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
GO = os.environ.get("GO", "go")
RUSTC = os.environ.get("RUSTC", "rustc")
EXPECTED = """Simulador de sharding | não é benchmark
Janela simulada: 1 s | lote: 8000 escritas | evento 0: 80.00% | limite hipotético: 6000 escritas/s por shard
evento: 6400, 534, 533, 533 | maior shard: 80.00% | pico: 6400 escritas/s | carga/limite: 106.67%
evento | reserva (0,13): shard 0 aceito; repetição: shard 0 ocupado; reserva (1,13): shard 1 aceito
evento+assento: 1999, 2000, 2001, 2000 | maior shard: 25.01% | pico: 2001 escritas/s | carga/limite: 33.35%
evento+assento | reserva (0,13): shard 1 aceito; repetição: shard 1 ocupado; reserva (1,13): shard 2 aceito
""".encode("utf-8")


def run(*cmd, capture=False):
    return subprocess.run(
        cmd, cwd=ROOT, check=True, stdout=subprocess.PIPE if capture else None,
        env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"},
    ).stdout


def main():
    with TemporaryDirectory() as temp:
        binary = str(Path(temp) / "sharding.exe")
        tests = str(Path(temp) / "sharding-tests.exe")
        run(sys.executable, "-m", "unittest", "discover", "-s", "python", "-v")
        run(GO, "test", "-v", "go/main.go", "go/main_test.go")
        run(RUSTC, "--edition", "2021", "--test", "rust/main.rs", "-o", tests)
        run(tests)
        run(RUSTC, "--edition", "2021", "rust/main.rs", "-o", binary)
        for language, cmd in (
            ("Python", (sys.executable, "python/main.py")),
            ("Go", (GO, "run", "go/main.go")),
            ("Rust", (binary,)),
        ):
            out = run(*cmd, capture=True)
            if out != EXPECTED:
                difference = "".join(difflib.unified_diff(
                    EXPECTED.decode().splitlines(keepends=True),
                    out.decode().splitlines(keepends=True),
                ))
                raise SystemExit(f"stdout diferente para {language}:\n{difference}")
    print("OK: 6 testes e stdout idêntico nas três versões.")


if __name__ == "__main__":
    main()
