"""Offline regressions for knowledge records (ADR-0014, ADR-0016, ADR-0018).

Run python3 -B scripts/test_knowledge_generators.py. Standard library only.
All records are synthetic. Replace service clients and security modules
before importing the writers so the tests never contact a live service.
"""
import importlib.util
import json
import sys
import unittest
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch


def load(relative):
    path = Path(__file__).resolve().parent / relative
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class GeneratorTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.http = Mock()
        core = SimpleNamespace(SAMMLUNGEN=["it"], QDRANT_URL="mock://unused",
                               chunk_text=lambda text: [text], is_private=lambda obj: True)
        stubs = {
            "rag": SimpleNamespace(core=core), "requests": self.http,
            "bestand": SimpleNamespace(REPO=self.root, ORDNER=self.root,
                                       jetzt=lambda: "2026-01-02T00:00:00+00:00"),
            "werkzeuge": SimpleNamespace(SCHWEREN=[]),
            "sprache": SimpleNamespace(t=lambda de, en: de),
        }
        with patch.dict(sys.modules, stubs), patch.object(sys, "path", sys.path.copy()):
            # The private writer is absent in the public installation package.
            if (Path(__file__).parent / "sicherheit/wissen.py").is_file():
                self.security = load("sicherheit/wissen.py")
            self.places = load("jobs/karte_wissen.py")
            self.graph = load("jobs/wissenskarte_manager.py")

    @unittest.skipUnless((Path(__file__).parent / "sicherheit/wissen.py").is_file(),
                         "Local writer is not part of this installation")
    def test_security_records_preserve_creation_and_increment_legacy_versions(self):
        target = self.security.WISSEN / "sample.json"
        target.parent.mkdir(parents=True)
        for previous in (None, "3", 3):
            with self.subTest(previous=previous):
                created = "2026-01-01T00:00:00+00:00"
                if previous is not None:
                    target.write_text(json.dumps({"created_at": created, "version": previous}))
                obj = self.security._objekt("sample", "Test", "Test", "Example", "medium", ["test"])
                self.assertIs(type(obj["version"]), int)
                self.assertEqual(obj["version"], 1 if previous is None else 4)
                self.assertEqual(obj["source"]["retrieved_at"], self.security.B.jetzt())
                self.assertEqual(obj["created_at"], created if previous else self.security.B.jetzt())
                self.assertNotIn("modified_at", obj)
                self.assertIn("privat", obj["tags"])

    def test_map_topic_has_defaults_and_preserves_existing_edits(self):
        self.places.KNOWLEDGE = self.root
        path = self.root / "topics" / (self.places.TOPIC + ".json")
        path.parent.mkdir()
        self.places.topic_sichern()
        topic = json.loads(path.read_text())
        self.assertIn("privat", topic["tags"])
        self.assertEqual(topic["owner"], "admin")
        self.assertEqual(topic["created"], topic["modified"])
        self.assertIsNone(topic["default_prompt"])
        self.assertIsNone(topic["default_llm_model"])
        topic["default_prompt"] = "Example"
        path.write_text(json.dumps(topic))
        self.places.topic_sichern()
        self.assertEqual(json.loads(path.read_text()), topic)

    def test_map_template_matches_generated_topic(self):
        # Compare the defaults, allowing the installation to supply its own owner and dates.
        path = Path(__file__).resolve().parents[1] / "knowledge/topics" / (self.places.TOPIC + ".json")
        template = json.loads(path.read_text())
        self.places.KNOWLEDGE = self.root
        (self.root / "topics").mkdir()
        self.places.topic_sichern()
        generated = json.loads((self.root / "topics" / path.name).read_text())
        for key in ("default_llm_model", "default_prompt", "default_sammlung", "default_embedding_model"):
            self.assertEqual(template[key], generated[key])
        self.assertIn("modified", template)

    def test_forgotten_source_stays_inactive_with_a_dated_error(self):
        graph = self.graph
        graph.KNOWLEDGE_DIR = self.root
        graph.SOURCES_DIR = self.root / "sources"
        graph.KARTE_JSON = self.root / "map.json"
        graph.PROTOKOLL = self.root / "events.log"
        obj, source = self.root / "it" / "sample.json", graph.SOURCES_DIR / "source.json"
        obj.parent.mkdir()
        source.parent.mkdir()
        obj.write_text('{"id":"sample","sammlung":"it"}')
        source.write_text('{"id":"source","active":true,"last_wissensobjekt_id":"sample"}')
        graph.vergessen("sample")
        result = json.loads(source.read_text())
        self.assertFalse(result["active"])
        error = result["last_error"]
        self.assertEqual(error["message"], "vergessen ueber Wissenskarte (ADR-0122)")
        self.assertIsNotNone(datetime.fromisoformat(error["occurred_at"]).tzinfo)
        self.assertEqual(error["occurred_at"], json.loads(graph.PROTOKOLL.read_text())["zeit"])
        self.http.post.assert_called_once()


if __name__ == "__main__":
    unittest.main()
