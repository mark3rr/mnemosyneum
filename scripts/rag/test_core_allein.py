"""The Open WebUI container has core.py alone, as rag_core.py (compose/ki/ollama.yml). An import that
only works in the repository makes Open WebUI switch the knowledge filter off, silently: it
happened on 2026-11-23 and again on 2026-12-30.

Run with python3 -B scripts/rag/test_core_allein.py.
"""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class AlleinTest(unittest.TestCase):
    def test_core_laedt_ohne_das_repository(self):
        with tempfile.TemporaryDirectory() as ordner:
            shutil.copy(Path(__file__).resolve().parent / "core.py", Path(ordner) / "rag_core.py")
            r = subprocess.run([sys.executable, "-B", "-c", "import rag_core as c; print(c.mnemo_name.anzeige(), callable(c.search))"],
                               cwd=ordner, capture_output=True, text=True, env={"PATH": "/usr/bin:/bin"})
            self.assertEqual((r.returncode, r.stdout.strip()), (0, "Mnemosyneum True"), r.stderr[-400:])


if __name__ == "__main__":
    unittest.main()
