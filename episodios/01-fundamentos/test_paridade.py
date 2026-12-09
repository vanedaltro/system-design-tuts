"""Compile Go e Rust e compare as três CLIs, usando apenas a biblioteca padrão."""

from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent
NUMBERS = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?")

class Paridade(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        go = Path(temp.name) / "escala-go"
        rust = Path(temp.name) / "escala-rust"
        subprocess.run(["go", "build", "-o", str(go), str(ROOT / "go/main.go")], check=True)
        subprocess.run(["rustc", "--edition=2021", str(ROOT / "rust/main.rs"),
                        "-o", str(rust)], check=True)
        cls.cmds = {
            "Python": [sys.executable, str(ROOT / "escala.py")],
            "Go": [str(go)],
            "Rust": [str(rust)],
        }

    def test_cenarios(self):
        cases = (
            ([], (500, 50, 4, 40)),
            (["--usuarios", "50", "--intervalo", "30"], (1.67, 0.17, 2, 40)),
            (["--usuarios", "100000", "--intervalo", "20"], (5000, 500, 26, 40)),
            (["--usuarios", "500", "--intervalo", "5", "--hit-rate", "1",
              "--rps-replica", "80", "--falhas", "2", "--espectadores", "500",
              "--mbps", "3.5"], (100, 0, 4, 1.75)),
        )
        for language, command in self.cmds.items():
            for args, expected in cases:
                with self.subTest(language=language, args=args):
                    run = subprocess.run(command + args, capture_output=True, text=True, check=True)
                    self.assertEqual(tuple(map(float, NUMBERS.findall(run.stdout))), expected)

    def test_entradas_invalidas(self):
        for language, command in self.cmds.items():
            for args in (["--intervalo", "0"], ["--hit-rate", "1.2"], ["--usuarios", "-1"]):
                with self.subTest(language=language, args=args):
                    run = subprocess.run(command + args, capture_output=True)
                    self.assertNotEqual(run.returncode, 0)

if __name__ == "__main__":
    unittest.main(verbosity=2)
