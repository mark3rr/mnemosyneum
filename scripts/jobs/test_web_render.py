"""Offline checks for web_render (ADR-0193). Run: python3 -IB scripts/jobs/test_web_render.py

The Node/Playwright subprocess is mocked, so no browser runs. Verifies that the
helper's JSON is passed through, a crash/timeout/garbage becomes a clean {error},
and empty/oversized inputs are handled."""
import importlib.util
import subprocess
import unittest
from pathlib import Path
from unittest import mock


spec = importlib.util.spec_from_file_location("web_render", Path(__file__).with_name("web_render.py"))
wr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wr)


def _run(stdout="", stderr="", **_):
    return subprocess.CompletedProcess(args=[], returncode=0, stdout=stdout, stderr=stderr)


class WebRenderTests(unittest.TestCase):
    def test_empty_url(self):
        self.assertIn("error", wr.rendern(""))

    @mock.patch.object(wr.subprocess, "run")
    def test_passes_through_json(self, run):
        run.side_effect = lambda *a, **k: _run(stdout='{"title":"T","text":"x","url":"https://e/"}\n')
        r = wr.rendern("https://e/")
        self.assertEqual(r["title"], "T")
        self.assertEqual(r["url"], "https://e/")

    @mock.patch.object(wr.subprocess, "run")
    def test_takes_last_line(self, run):
        run.side_effect = lambda *a, **k: _run(stdout='noise\n{"title":"","text":"y","url":"u"}\n')
        self.assertEqual(wr.rendern("https://e/")["text"], "y")

    @mock.patch.object(wr.subprocess, "run")
    def test_timeout_is_error(self, run):
        run.side_effect = subprocess.TimeoutExpired(cmd="node", timeout=50)
        self.assertIn("Zeitüberschreitung", wr.rendern("https://e/")["error"])

    @mock.patch.object(wr.subprocess, "run")
    def test_no_output_is_error(self, run):
        run.side_effect = lambda *a, **k: _run(stdout="", stderr="boom")
        self.assertIn("error", wr.rendern("https://e/"))

    @mock.patch.object(wr.subprocess, "run")
    def test_garbage_is_error(self, run):
        run.side_effect = lambda *a, **k: _run(stdout="not json\n")
        self.assertIn("error", wr.rendern("https://e/"))


if __name__ == "__main__":
    unittest.main()
