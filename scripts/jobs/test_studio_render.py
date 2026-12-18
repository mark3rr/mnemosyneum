#!/usr/bin/env python3
"""Offline studio tests (ADR-0183). Run python3 -IB scripts/jobs/test_studio_render.py.

Debian tests use FFmpeg, FFprobe, Pillow and synthetic media only. No account,
network, supervisor, GPU, archive, database or production mount is used.
"""
import csv
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest

from PIL import Image


WORKER = Path(__file__).with_name("studio_render.py").resolve()
TOOLS = all(shutil.which(name, path=os.defpath) for name in ("ffmpeg", "ffprobe"))


class StudioTests(unittest.TestCase):
    def setUp(self):
        private = tempfile.TemporaryDirectory()
        self.addCleanup(private.cleanup)
        self.root = Path(private.name)
        self.out = self.root / "output"
        self.out.mkdir()

    def worker(self, source, expected=0):
        digest = hashlib.sha256(source.read_bytes()).digest()
        result = subprocess.run([sys.executable, "-IB", WORKER, source, self.out],
                                cwd=self.root, timeout=100, capture_output=True)
        self.assertEqual(result.returncode, expected)
        self.assertEqual(result.stdout + result.stderr, b"")
        self.assertEqual(hashlib.sha256(source.read_bytes()).digest(), digest)
        if expected:
            self.assertFalse((self.out / "result.json").exists())
            return
        data = json.loads((self.out / "result.json").read_text())
        self.assertEqual(len(data["frames"]), 3)
        self.assertTrue(all(0 <= t <= data["duration"] for t in data["frames"]))
        for i in range(1, 4):
            with Image.open(self.out / f"thumb-{i}.jpg") as frame:
                self.assertEqual((frame.format, frame.size), ("JPEG", (1280, 720)))
                frame.verify()
        details = json.loads(subprocess.check_output([
            "ffprobe", "-v", "error", "-of", "json", "-show_entries",
            "stream=codec_name,width,height:format=duration:format_tags=title",
            str(self.out / "short.mp4"),
        ], timeout=15))
        streams = details["streams"]
        self.assertEqual(streams[0]["codec_name"], "h264")
        self.assertEqual([streams[0]["width"], streams[0]["height"]], [720, 1280])
        self.assertEqual(any(s["codec_name"] == "aac" for s in streams), data["audio"])
        self.assertNotIn("Synthetic private tag", json.dumps(details))
        self.assertAlmostEqual(float(details["format"]["duration"]),
                               data["short"]["end"] - data["short"]["start"], delta=0.15)
        return data

    def fixture(self, name, size, duration, audio):
        source = self.root / name
        args = ["ffmpeg", "-v", "error", "-nostdin", "-f", "lavfi", "-i",
                f"testsrc2=size={size}:rate=15:duration={duration}"]
        if audio:
            args += ["-f", "lavfi", "-i", f"sine=frequency=550:duration={duration}",
                     "-af", "volume=0:enable='between(t,0.8,2.6)'", "-c:a", "aac"]
        args += ["-c:v", "libx264", "-threads", "2", "-preset", "ultrafast",
                 "-metadata", "title=Synthetic private tag", str(source)]
        subprocess.run(args, check=True, timeout=20)
        return source

    @unittest.skipUnless(TOOLS, "Requires FFmpeg and FFprobe")
    def test_audio_thumbnail_titles_and_silence_markers(self):
        source = self.fixture("clip.mp4", "480x270", 4, True)
        (self.out / "request.json").write_text(json.dumps({"title": "Einführung & Test ' : ; [42]"}))
        data = self.worker(source)
        self.assertTrue(data["audio"])
        self.assertEqual([data["width"], data["height"]], [480, 270])
        self.assertEqual(len(data["pauses"]), 1)
        self.assertAlmostEqual(data["pauses"][0]["start"], 0.8, delta=0.1)
        self.assertAlmostEqual(data["pauses"][0]["end"], 2.6, delta=0.1)
        rows = list(csv.DictReader((self.out / "cuts.csv").read_text().splitlines()))
        self.assertEqual([r["reason"] for r in rows], ["silence"])
        self.assertEqual(len({p.read_bytes() for p in self.out.glob("thumb-*.jpg")}), 3)

    @unittest.skipUnless(TOOLS, "Requires FFmpeg and FFprobe")
    def test_short_portrait_without_audio_or_title(self):
        data = self.worker(self.fixture("clip.mkv", "180x320", 0.5, False))
        self.assertFalse(data["audio"])
        self.assertEqual(data["pauses"], [])
        self.assertEqual(len((self.out / "cuts.csv").read_text().splitlines()), 1)

    def test_window_avoids_long_silence(self):
        choose = runpy.run_path(str(WORKER))["choose_window"]
        frames = [(40, 10, None), (43, 45, None), (30, 75, None)]
        start, end = choose(90, frames, [{"start": 29, "end": 65}])
        self.assertEqual((start, end), (0, 29))

    def test_empty_title_and_long_words(self):
        worker = runpy.run_path(str(WORKER))
        image = Image.new("RGB", (480, 270), "black")
        bare = worker["cover"](image, 0, "")
        self.assertIsNone(bare.getbbox())
        for index in range(3):
            frame = worker["cover"](image, index, "W" * 72)
            self.assertIsNotNone(frame.getbbox())

    def test_rejects_playlists_and_existing_outputs(self):
        source = self.root / "input.mp4"
        source.write_bytes(b"#EXTM3U\n")
        self.worker(source, expected=1)
        self.assertFalse(list(self.out.iterdir()))
        preexisting = self.out / "short.mp4"
        preexisting.write_bytes(b"untouched")
        self.worker(source, expected=1)
        self.assertEqual(preexisting.read_bytes(), b"untouched")


if __name__ == "__main__":
    unittest.main()
