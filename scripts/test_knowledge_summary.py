"""Exercise the diagnostic CLI on isolated synthetic files. Requires python3-jsonschema."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


class SummaryTests(unittest.TestCase):
    def setUp(self):
        project = Path(__file__).resolve().parents[1]
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.root = root / "knowledge"
        self.script = root / "scripts" / "validate-knowledge-object.py"
        self.script.parent.mkdir()
        shutil.copyfile(project / "scripts" / self.script.name, self.script)
        self.schemas = root / "docs/knowledge/schema"
        shutil.copytree(project / "docs/knowledge/schema", self.schemas)
        for name in ("sources", "topics", "curators", "general"):
            (self.root / name).mkdir(parents=True)

    def check_cli(self, code, *args):
        result = subprocess.run([sys.executable, "-IB", self.script, "--summary", *args],
                                capture_output=True, timeout=15)
        self.assertEqual(result.returncode, code)
        self.assertNotIn(b"secret", result.stdout + result.stderr)
        if code == 2:
            self.assertEqual(result.stdout, b"")
            self.assertIn(result.stderr, [b"ERROR: incomplete knowledge check\n",
                                          b"ERROR: use --summary with --all only\n"])
            return
        self.assertEqual(result.stderr, b"")
        lines = result.stdout.decode().splitlines()
        labels = ["knowledge-object", "knowledge-source", "topic", "curator", "total"]
        self.assertEqual(len(lines), len(labels))
        for line, label in zip(lines, labels):
            self.assertRegex(line, rf"^{label} checked=\d+ invalid=\d+$")
        return lines

    def test_empty(self):
        self.assertEqual(self.check_cli(0, "--all")[-1], "total checked=0 invalid=0")

    def test_count_files_once_across_schemas_and_hide_values(self):
        (self.root / "sources/secret.json").write_text(json.dumps({"title": "secret"}))
        (self.root / "topics/secret.json").write_bytes(b"\xff")
        (self.root / "curators/secret.json").write_text("{")
        (self.root / "general/secret.json").symlink_to("missing")
        result = self.check_cli(1, "--all")
        self.assertEqual(result[-1], "total checked=4 invalid=4")
        self.assertTrue(all(line.endswith("checked=1 invalid=1") for line in result[:-1]))

    def test_no_partial_success_or_echo_of_arguments(self):
        self.check_cli(2, "--all", "secret.json")
        self.root.rename(self.root.with_name("secret"))
        self.check_cli(2, "--all")


if __name__ == "__main__":
    unittest.main()
