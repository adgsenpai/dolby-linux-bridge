import subprocess
import tempfile
import unittest
from pathlib import Path
from tools.probe import inspect

class ProbeTest(unittest.TestCase):
    def test_fixture(self):
        with tempfile.TemporaryDirectory() as d:
            source = Path(d) / "fixture.c"
            library = Path(d) / "fixture.so"
            source.write_text("int AELI = 1;")
            subprocess.run(["cc", "-shared", "-fPIC", str(source), "-o", str(library)], check=True)
            result = inspect(library)
            self.assertTrue(result["legacy_effect_export"])
            self.assertIn(result["class"], ["ELF32", "ELF64"])

    def test_missing(self):
        with self.assertRaises(FileNotFoundError):
            inspect("/nonexistent/library.so")
