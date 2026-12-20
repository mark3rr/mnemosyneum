"""Offline tests for ADR-0183. Run python3 -IB scripts/jobs/test_studio_manager.py.

Use real temporary files, locks and publication logic. Simulate the video worker
and clock, and run manual jobs inline so failures reach the test process.
"""
import importlib.util
import io
import fcntl
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch


MOV = b"\x00\x00\x00\x18ftypisom" + b"\x00" * 24
WEBM = b"\x1aE\xdf\xa3" + b"\x00" * 24


class Cancelled(Exception):
    """Like the night shift's cancellation signal."""


def inline_thread(*, target, args, **kwargs):
    return SimpleNamespace(start=lambda: target(*args))


class StudioManagerTests(unittest.TestCase):
    def setUp(self):
        private = tempfile.TemporaryDirectory()
        self.addCleanup(private.cleanup)
        self.root = Path(private.name)
        self.folder = self.root / "Kreativstudio"
        self.folder.mkdir(mode=0o700)
        self.source = self.folder / "Take 1.MOV"
        self.source.write_bytes(b"synthetic")
        self.manifest = {"duration": 4.0, "width": 640, "height": 360, "audio": False,
                         "frames": [0.52, 1.853, 3.48], "pauses": [],
                         "short": {"start": 0.0, "end": 4.0}}

        spec = importlib.util.spec_from_file_location(
            "studio_manager", Path(__file__).with_name("studio_manager.py"))
        self.manager = m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        m.ROOT = self.root / "cache"
        m.inbox = Mock(return_value=self.folder)
        m.time = SimpleNamespace(time=lambda: time.time() + 180)
        m.threading = SimpleNamespace(Thread=inline_thread)
        self.original_render = m._render
        m._render = Mock(side_effect=self.render)
        usage = patch.object(m.shutil, "disk_usage", return_value=SimpleNamespace(free=8 * 1024**3))
        self.addCleanup(usage.stop)
        self.space = usage.start()

    def item(self):
        item, = self.manager.listing()["items"]
        return item

    def render(self, jail, source, check):
        self.assertEqual(source.read_bytes(), b"synthetic")
        self.assertFalse(source.samefile(self.source))
        self.assertEqual(source.stat().st_mode & 0o222, 0)
        out = jail / "out"
        self.title = json.loads((out / "request.json").read_text())["title"]
        for name in self.manager.OUTPUTS:
            (out / name).write_bytes(name.encode())
        (out / "result.json").write_text(json.dumps(self.manifest))

    def test_only_settled_regular_sources(self):
        m = self.manager
        m.MAX_BYTES = 10
        for name in ("b.mp4", "c.mkv", "d.WeBm", ".hidden.mov", "bad\nname.mp4", "audio.mp3"):
            (self.folder / name).write_bytes(b"synthetic")
        (self.folder / "empty.mov").touch()
        (self.folder / "large.mp4").write_bytes(b"x" * 11)
        (self.folder / "directory.mp4").mkdir()
        (self.folder / "soft.mov").symlink_to(self.source)
        external = self.root / "outside"
        external.write_bytes(b"test")
        os.link(external, self.folder / "hard.mov")
        os.mkfifo(self.folder / "pipe.mov")
        with patch.object(m, "time", time):
            items = m.listing()["items"]
            self.assertEqual({i["name"] for i in items}, {self.source.name, "b.mp4", "c.mkv", "d.WeBm"})
            self.assertTrue(all(i["status"] == "waiting" for i in items))
            self.assertFalse(m.start(items[0]["id"], ""))
            self.assertTrue(m.night(lambda: None))
            m._render.assert_not_called()
        self.assertTrue(all(i["status"] == "new" for i in m.listing()["items"]))
        m.inbox.return_value = None
        self.assertFalse(m.listing()["ready"])
        self.assertEqual(m.listing()["items"], [])

    def test_source_replaced_by_link_between_scan_and_copy(self):
        m = self.manager
        item = self.item()
        original = self.source.rename(self.root / "original")
        self.source.symlink_to(original)
        with self.assertRaises((OSError, ValueError)):
            m._copy(self.folder, item, self.root / "copy", lambda: None)
        self.assertEqual(original.read_bytes(), b"synthetic")
        self.assertEqual(m.listing()["items"], [])

    def test_manual_title_download_and_no_duplicate(self):
        m = self.manager
        key = self.item()["id"]
        for title in (None, "x" * 73, "x\ny"):
            with self.assertRaises(ValueError):
                m.start(key, title)
        self.assertTrue(m.start(key, "  Drei & vier  "))
        self.assertEqual(self.title, "Drei & vier")
        item = self.item()
        self.assertEqual(item["status"], "ready")
        version = item["version"]
        for name in ("thumb-1.jpg", "thumb-2.jpg", "thumb-3.jpg", "cuts.csv", "short.mp4"):
            with m.download(key, version, name) as file:
                self.assertEqual(file.read(), name.encode())
        for args in ((key, version, "../short.mp4"), (key, version, "request.json"),
                     ("../", version, "short.mp4"), (key, "../", "short.mp4")):
            with self.assertRaises(FileNotFoundError):
                m.download(*args)
        self.assertFalse(m.start(key, "Drei & vier"))
        self.assertTrue(m.night(lambda: None))
        m._render.assert_called_once()
        self.assertEqual(self.source.read_bytes(), b"synthetic")
        self.source.rename(self.folder / "renamed.mov")
        self.assertNotEqual(self.item()["id"], key)
        with self.assertRaises(FileNotFoundError):
            m.download(key, version, "short.mp4")

    def test_night_and_manual_share_the_same_lock(self):
        m = self.manager
        key = self.item()["id"]
        with m._lock():
            self.assertTrue(m.listing()["busy"])
            self.assertFalse(m.start(key, ""))
            self.assertFalse(m.night(lambda: None))
            m._render.assert_not_called()

        def while_running(*args):
            self.assertEqual(self.item()["status"], "running")
            self.assertFalse(m.start(key, "another"))
            self.render(*args)

        m._render.side_effect = while_running
        self.assertTrue(m.night(lambda: None))
        self.assertEqual(self.title, "")
        self.assertFalse(m.listing()["busy"])
        self.assertTrue(m.night(lambda: None))
        self.assertFalse(m.start(key, ""))
        m._render.assert_called_once()

    def test_stale_active_marker_cannot_restart_a_completed_job(self):
        m = self.manager
        self.assertTrue(m.night(lambda: None))
        item = self.item()
        # Simulate a crash after committing metadata but before removing the marker.
        (m.ROOT / "active.json").write_text(json.dumps({"id": item["id"]}))
        self.assertFalse(m.start(item["id"], ""))
        self.assertEqual(self.item(), item)
        m._render.assert_called_once()

    def test_cancellation_stops_unit_without_publishing(self):
        m = self.manager
        m._render = self.original_render
        process = Mock()
        process.wait.side_effect = subprocess.TimeoutExpired("worker", 2)
        process.poll.return_value = None

        def check():
            if process.wait.called:
                raise Cancelled

        with patch.object(subprocess, "Popen") as launch, patch.object(subprocess, "run") as stop:
            launch.return_value.__enter__.return_value = process
            with self.assertRaises(Cancelled):
                m.night(check)
            unit = next(a.split("=", 1)[1] for a in launch.call_args.args[0] if a.startswith("--unit="))
            stop.assert_called_once()
            self.assertEqual(stop.call_args.args[0], ["systemctl", "stop", unit])
        self.assertFalse(m.listing()["busy"])
        self.assertEqual(self.item()["status"], "new")
        self.assertEqual({p.name for p in m.ROOT.iterdir()}, {"lock"})

    def test_failed_rerender_keeps_last_version_until_manual_retry(self):
        m = self.manager
        self.assertTrue(m.night(lambda: None))
        item = self.item()
        key, version = item["id"], item["version"]
        m._render.side_effect = ValueError("worker")
        self.assertTrue(m.start(key, "new"))
        self.assertEqual(self.item()["status"], "error")
        with m.download(key, version, "cuts.csv") as data:
            self.assertEqual(data.read(), b"cuts.csv")
        self.assertTrue(m.night(lambda: None))
        self.assertEqual(m._render.call_count, 2)
        m._render.side_effect = self.render
        self.assertTrue(m.start(key, "new"))
        self.assertEqual(self.item()["status"], "ready")
        self.assertNotEqual(self.item()["version"], version)
        with self.assertRaises(FileNotFoundError):
            m.download(key, version, "cuts.csv")
        self.assertFalse((m.ROOT / (key + "-" + version)).exists())

    def test_worker_links_and_oversize_outputs_never_published(self):
        m = self.manager
        key = self.item()["id"]
        for kind in ("symlink", "hardlink", "oversize"):
            def unsafe(jail, source, check):
                self.render(jail, source, check)
                path = jail / "out" / "cuts.csv"
                path.unlink()
                if kind == "symlink":
                    path.symlink_to(source)
                elif kind == "hardlink":
                    os.link(source, path)
                else:
                    with path.open("wb") as file:
                        file.truncate(1024**2 + 1)

            with self.subTest(kind=kind):
                m._render.side_effect = unsafe
                self.assertTrue(m.start(key, ""))
                self.assertEqual(self.item()["status"], "error")
                self.assertNotIn("version", self.item())
                self.assertFalse(any(p.is_dir() for p in m.ROOT.iterdir()))

    def test_invalid_manifests_never_published(self):
        m = self.manager
        key = self.item()["id"]
        valid = self.manifest
        many_pauses = [{"start": i * 2.0, "end": i * 2.0 + 1.5} for i in range(2001)]
        invalid = {
            "extra field": {"private": "do not publish"},
            "negative duration": {"duration": -1},
            "non-finite": {"duration": float("nan")},
            "width": {"width": 8193},
            "audio type": {"audio": 1},
            "frame count": {"frames": [0.52]},
            "frame time": {"frames": [0.52, 1.853, 5.0]},
            "pause time": {"audio": True, "pauses": [{"start": 3.0, "end": 5.0}]},
            "pause count": {"audio": True, "duration": 4100.0, "pauses": many_pauses},
            "backwards clip": {"short": {"start": 3.0, "end": 2.0}},
            "clip length": {"duration": 40.0, "short": {"start": 0.0, "end": 31.0}},
        }
        for case, changes in invalid.items():
            with self.subTest(case=case), patch.object(m, "ROOT", self.root / case):
                self.manifest = {**valid, **changes}
                self.assertTrue(m.start(key, ""))
                self.assertEqual(self.item()["status"], "error")
                self.assertNotIn("version", self.item())
                self.assertFalse(any(p.is_dir() for p in m.ROOT.iterdir()))
        # A clip ending at the last frame can round up to the next millisecond.
        self.manifest = {**valid, "audio": True, "duration": 40.03375,
                         "frames": [5.204, 21.485, 34.83], "pauses": [{"start": 0.8, "end": 2.6}],
                         "short": {"start": 10.034, "end": 40.034}}
        self.assertTrue(m.start(key, ""))
        self.assertEqual(self.item()["result"], self.manifest)

    def test_rename_during_render_invalidates_result(self):
        m = self.manager
        key = self.item()["id"]

        def rename(*args):
            self.render(*args)
            self.source.rename(self.folder / "other.mov")

        m._render.side_effect = rename
        self.assertFalse(m.night(lambda: None))
        self.assertNotEqual(self.item()["id"], key)
        self.assertEqual(self.item()["status"], "new")
        self.assertFalse(any(p.is_dir() for p in m.ROOT.iterdir()))

    def test_space_check_precedes_worker(self):
        self.space.return_value.free = 0
        self.assertFalse(self.manager.night(lambda: None))
        self.manager._render.assert_not_called()
        self.assertEqual(self.item()["status"], "error")

    def test_orphans_detected_previewed_and_deleted(self):
        m = self.manager
        key = self.item()["id"]
        self.assertTrue(m.start(key, "Titel"))
        version = self.item()["version"]
        # A draft with its source still in the inbox is never orphaned.
        self.assertEqual(m.orphans(), {"ready": True, "items": []})
        # The source leaves the inbox -> the draft becomes orphaned.
        self.source.rename(self.folder / "renamed.mov")
        self.assertNotEqual(self.item()["id"], key)
        items = m.orphans()["items"]
        self.assertEqual(len(items), 1)
        orphan = items[0]
        self.assertEqual((orphan["id"], orphan["version"], orphan["title"]), (key, version, "Titel"))
        self.assertGreater(orphan["size"], 0)
        # The preview sees the orphan even though a normal download no longer does.
        with m.orphan_preview(key, version, "thumb-1.jpg") as file:
            self.assertEqual(file.read(), b"thumb-1.jpg")
        with self.assertRaises(FileNotFoundError):
            m.download(key, version, "short.mp4")
        # Delete on the owner's explicit request.
        self.assertEqual(m.forget(key), {"removed": 1})
        self.assertEqual(m.orphans()["items"], [])
        self.assertFalse((m.ROOT / (key + ".json")).exists())
        self.assertFalse((m.ROOT / (key + "-" + version)).exists())

    def test_forget_refuses_present_offline_and_active(self):
        m = self.manager
        key = self.item()["id"]
        self.assertTrue(m.start(key, ""))
        # Still a source in the inbox -> refuse.
        with self.assertRaises(ValueError):
            m.forget(key)
        self.source.rename(self.folder / "renamed.mov")
        # Inbox unreadable -> never guess an orphan, never delete.
        m.inbox.return_value = None
        self.assertEqual(m.orphans(), {"ready": False, "items": []})
        with self.assertRaises(ValueError):
            m.forget(key)
        m.inbox.return_value = self.folder
        # A render of this key in flight (lock held, marker set) -> refuse.
        with m._lock():
            (m.ROOT / "active.json").write_text(json.dumps({"id": key}))
            with self.assertRaises(ValueError):
                m.forget(key)
        (m.ROOT / "active.json").unlink()
        self.assertEqual(m.forget(key)["removed"], 1)

    def test_stray_version_directory_without_metadata(self):
        m = self.manager
        m.ROOT.mkdir(parents=True, exist_ok=True)
        stray = m.ROOT / ("a" * 32 + "-" + "b" * 16)
        stray.mkdir()
        (stray / "thumb-1.jpg").write_bytes(b"x")
        items = m.orphans()["items"]
        self.assertEqual([(i["id"], i["status"]) for i in items], [("a" * 32, "stray")])
        self.assertEqual(m.forget("a" * 32), {"removed": 1})
        self.assertFalse(stray.exists())

    def test_settling_and_replacement(self):
        m = self.manager
        m.time = time
        item = m.receive("Süden.mp4", io.BytesIO(MOV).read, len(MOV))
        rows = {r["name"]: r for r in m.listing()["items"]}
        self.assertEqual(rows[item["name"]]["status"], "new")
        path = self.folder / item["name"]
        path.write_bytes(MOV + b"edited")
        self.assertEqual(next(x for x in m.listing()["items"] if x["name"] == item["name"])["status"], "waiting")
        path.unlink()
        self.assertEqual(m.orphans()["items"], [])

    def test_upload_does_not_replace_link_or_partial(self):
        m = self.manager
        name = "clip.mp4"
        (self.folder / name).symlink_to(self.source)
        body = MOV + b"x" * (m.CHUNK+2)
        source = io.BytesIO(body)
        def read(n):
            self.assertLessEqual(n, m.CHUNK)
            self.assertEqual(len(m.listing()["items"]), 1)
            return source.read(n)
        result = m.receive(name, read, len(body))
        self.assertEqual(result["name"], "clip (2).mp4")
        self.assertTrue((self.folder / name).is_symlink())
        self.assertEqual((self.folder / result["name"]).read_bytes(), body)

    def test_busy_space_type_and_disconnect(self):
        m = self.manager
        fd = os.open(self.folder, os.O_DIRECTORY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            with self.assertRaisesRegex(ValueError, "busy"):
                m.receive("a.mp4", io.BytesIO(MOV).read, len(MOV))
        finally:
            os.close(fd)
        with patch.object(m, "RESERVE", 2**64), self.assertRaisesRegex(ValueError, "space"):
            m.receive("a.mp4", io.BytesIO(MOV).read, len(MOV))
        with self.assertRaisesRegex(ValueError, "format"):
            m.receive("a.mp4", io.BytesIO(WEBM).read, len(WEBM))
        with self.assertRaises(ConnectionResetError):
            m.receive("a.mp4", Mock(side_effect=[MOV, ConnectionResetError()]), len(MOV)+1)
        self.assertEqual(list(self.folder.iterdir()), [self.source])

    def test_upload_stores_a_video_as_a_source(self):
        m = self.manager
        data = MOV + b"synthetic-upload" * 32
        result = m.receive("Clip 2.mp4", io.BytesIO(data).read, len(data))
        self.assertEqual(result["name"], "Clip 2.mp4")
        self.assertRegex(result["id"], "^[0-9a-f]{32}$")
        stored = self.folder / "Clip 2.mp4"
        self.assertEqual(stored.read_bytes(), data)
        self.assertEqual(stored.stat().st_mode & 0o777, 0o600)
        self.assertIn("Clip 2.mp4", {i["name"] for i in m.listing()["items"]})
        self.assertFalse(any(n.name.startswith(".upload-") for n in self.folder.iterdir()))

    def test_upload_basenames_paths_and_never_escapes(self):
        m = self.manager
        self.assertEqual(m.receive("../escape.mov", io.BytesIO(MOV).read, len(MOV))["name"], "escape.mov")
        self.assertEqual(m.receive("sub/clip.mkv", io.BytesIO(WEBM).read, len(WEBM))["name"], "clip.mkv")
        self.assertTrue((self.folder / "escape.mov").exists())
        self.assertFalse((self.folder.parent / "escape.mov").exists())

    def test_upload_rejects_bad_name_type_and_size(self):
        m = self.manager
        for name in (".hidden.mp4", "note.txt", "no-ext", "x" * 118 + ".mp4", "line\nbreak.mp4", "", "only/"):
            with self.assertRaises(ValueError):
                m.receive(name, io.BytesIO(b"x").read, 1)
        for length in (0, -1, m.UPLOAD_MAX + 1):
            with self.assertRaises(ValueError):
                m.receive("ok.mp4", io.BytesIO(b"x").read, length)
        self.assertEqual(list(self.folder.iterdir()), [self.source])

    def test_upload_offline_short_read_and_collision(self):
        m = self.manager
        m.inbox.return_value = None
        with self.assertRaises(ValueError):
            m.receive("ok.mp4", io.BytesIO(b"x").read, 1)
        m.inbox.return_value = self.folder
        # A body shorter than the declared size fails and leaves nothing behind.
        with self.assertRaises(ValueError):
            m.receive("ok.mp4", io.BytesIO(b"ab").read, 5)
        self.assertFalse((self.folder / "ok.mp4").exists())
        self.assertFalse(any(n.name.startswith(".upload-") for n in self.folder.iterdir()))
        # A name that already exists is stored under a distinct name.
        (self.folder / "dup.mp4").write_bytes(b"first")
        stored = m.receive("dup.mp4", io.BytesIO(MOV).read, len(MOV))["name"]
        self.assertTrue(stored.startswith("dup (") and stored.endswith(").mp4"))
        self.assertEqual((self.folder / stored).read_bytes(), MOV)
        self.assertEqual((self.folder / "dup.mp4").read_bytes(), b"first")


if __name__ == "__main__":
    unittest.main()
