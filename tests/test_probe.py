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
            self.assertFalse(result["legacy_prefix_size_plausible"])
            self.assertIn(result["class"], ["ELF32", "ELF64"])

    def test_missing(self):
        with self.assertRaises(FileNotFoundError):
            inspect("/nonexistent/library.so")

    def test_function_not_effect(self):
        with tempfile.TemporaryDirectory() as d:
            source = Path(d) / "fixture.c"
            library = Path(d) / "fixture.so"
            source.write_text("void AELI(void) {}")
            subprocess.run(["cc", "-shared", "-fPIC", str(source), "-o", str(library)], check=True)
            self.assertFalse(inspect(library)["legacy_effect_export"])

    def test_plausible_object(self):
        with tempfile.TemporaryDirectory() as d:
            source = Path(d) / "fixture.c"
            library = Path(d) / "fixture.so"
            source.write_text("struct { unsigned tag, version; void *p[5]; } AELI;")
            subprocess.run(["cc", "-shared", "-fPIC", str(source), "-o", str(library)], check=True)
            self.assertTrue(inspect(library)["legacy_prefix_size_plausible"])
