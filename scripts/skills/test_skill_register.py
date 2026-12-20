"""Offline checks for the skill register (ADR-0189).
Run: python3 -IB scripts/skills/test_skill_register.py

No network: skills are added from local folders. The register's paths are
redirected into a temp dir, so nothing touches the real tree."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


spec = importlib.util.spec_from_file_location("skill_register", Path(__file__).with_name("skill_register.py"))
sr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sr)


def make_skill(root: Path, name: str, **manifest) -> Path:
    """Write a minimal skill folder with a skill.json and return its path."""
    folder = root / name
    folder.mkdir(parents=True)
    m = {"name": name, "version": "0.1.0", "title": name.title()}
    m.update(manifest)
    (folder / "skill.json").write_text(json.dumps(m), encoding="utf-8")
    return folder


class SkillRegisterTests(unittest.TestCase):
    def setUp(self):
        # Redirect every path the register writes to into an isolated temp dir.
        self.tmp = Path(tempfile.mkdtemp())
        self.src = self.tmp / "sources"
        self.src.mkdir()
        sr.SKILLS_DIR = self.tmp / "gen" / "mnemo-skills"
        sr.QUARANTINE = sr.SKILLS_DIR / "quarantine"
        sr.REGISTRY = sr.SKILLS_DIR / "registry.json"
        sr.TILES_JS = self.tmp / "dashboard" / "dashboard-skills.js"

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    # --- adding and the review gate -----------------------------------------
    def test_add_tile_is_pending_not_active(self):
        make_skill(self.src, "wetter", kind="dashboard-tile",
                   tile={"url": "https://example.com", "icon": "🌦"})
        entry = sr.add(str(self.src / "wetter"))
        self.assertEqual(entry["state"], "pending")        # review-before-act
        self.assertFalse(sr.TILES_JS.exists())             # nothing rendered yet
        self.assertEqual(sr.list_skills()[0]["name"], "wetter")

    def test_enable_tile_renders_escaped_js(self):
        make_skill(self.src, "wetter", kind="dashboard-tile", title='A"B',
                   tile={"url": "https://example.com/x", "icon": "🌦"})
        sr.add(str(self.src / "wetter"))
        sr.enable("wetter")
        js = sr.TILES_JS.read_text(encoding="utf-8")
        self.assertIn("https://example.com/x", js)
        self.assertIn("DASHBOARD_CONFIG", js)
        # The quote in the title must be JSON-escaped, not break the JS string.
        self.assertIn('A\\"B', js)

    def test_disable_and_remove_update_tiles(self):
        make_skill(self.src, "wetter", kind="dashboard-tile",
                   tile={"url": "https://example.com"})
        sr.add(str(self.src / "wetter"))
        sr.enable("wetter")
        self.assertIn("example.com", sr.TILES_JS.read_text())
        sr.disable("wetter")
        self.assertNotIn("example.com", sr.TILES_JS.read_text())   # tile gone
        sr.remove("wetter")
        self.assertEqual(sr.list_skills(), [])
        self.assertFalse((sr.QUARANTINE / "wetter").exists())      # quarantine wiped

    # --- openwebui-tool: code stays in quarantine ---------------------------
    def test_enable_tool_does_not_copy_code(self):
        folder = make_skill(self.src, "pdftool", kind="openwebui-tool",
                            entry="tool.py", requirements=["pypdf"],
                            network=["api.example.com"])
        (folder / "tool.py").write_text("# tool code\n", encoding="utf-8")
        sr.add(str(self.src / "pdftool"))
        info = sr.show("pdftool")
        self.assertIn("tool.py", info["files"])
        sr.enable("pdftool")
        # The code lives only in the quarantine, never rendered as a tile.
        self.assertFalse(sr.TILES_JS.exists())
        self.assertTrue((sr.QUARANTINE / "pdftool" / "tool.py").is_file())

    # --- validation rejects bad manifests -----------------------------------
    def test_rejects_bad_name_kind_url_and_entry(self):
        bad = [
            dict(name="Bad Name", kind="dashboard-tile", tile={"url": "https://x"}),
            dict(name="x", kind="unknown"),
            dict(name="x", kind="dashboard-tile", tile={"url": "javascript:alert(1)"}),
            dict(name="x", kind="openwebui-tool", entry="../escape.py"),
            dict(name="x", kind="dashboard-tile"),                 # no tile
        ]
        for i, m in enumerate(bad):
            with self.subTest(case=i):
                with self.assertRaises(sr.SkillError):
                    sr.validate_manifest(m)

    def test_unknown_skill_errors(self):
        with self.assertRaises(sr.SkillError):
            sr.show("nope")
        with self.assertRaises(sr.SkillError):
            sr.enable("nope")

    def test_add_without_manifest_fails_and_leaves_nothing(self):
        (self.src / "empty").mkdir()
        with self.assertRaises(sr.SkillError):
            sr.add(str(self.src / "empty"))
        self.assertFalse((sr.QUARANTINE / "_staging").exists())    # staging cleaned


if __name__ == "__main__":
    unittest.main()
