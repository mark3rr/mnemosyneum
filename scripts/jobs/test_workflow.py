"""Offline-Checks für die Workflow-Skizze (ADR-0198-Entwurf).
Lauf: python3 -IB scripts/jobs/test_workflow.py

Quellen/Sender gemockt. Prüft Vorlagen-Füllung, die Weitergabe von Schritt-
Ergebnissen (Pipeline) und den Trockenlauf (sendet nichts)."""
import importlib.util
import sys
import unittest
from pathlib import Path
from unittest import mock


_HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(_HIER))
spec = importlib.util.spec_from_file_location("workflow", _HIER / "workflow.py")
wf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wf)


class WorkflowTests(unittest.TestCase):
    def test_fuelle_parameter_und_vorige(self):
        self.assertEqual(wf.fuelle("Hallo {name}, {vorige}", {"name": "Alex", "vorige": "x"}),
                         "Hallo Alex, x")
        self.assertEqual(wf.fuelle("{fehlt}", {}), "{fehlt}")   # unbekannt bleibt stehen

    def test_pipeline_gibt_ergebnisse_weiter(self):
        rezept = {"parameter": {"ort": "Dresden"}, "schritte": [
            {"id": "a", "typ": "liste", "liste": "Einkaufen"},
            {"id": "b", "typ": "benachrichtigen", "titel": "T", "text": "Liste: {a} / Ort: {ort}"}]}
        with mock.patch.object(wf, "_liste", return_value="Milch, Cola"):
            spur = wf.ausfuehren(rezept, trocken=True)
        self.assertEqual(spur[0]["ergebnis"], "Milch, Cola")
        # Der Benachrichtigungs-Schritt hat {a} und {ort} eingesetzt, aber nichts gesendet.
        self.assertIn("Liste: Milch, Cola", spur[1]["ergebnis"])
        self.assertIn("Ort: Dresden", spur[1]["ergebnis"])
        self.assertIn("Trockenlauf", spur[1]["ergebnis"])

    def test_benachrichtigen_senden_ruft_kanal(self):
        rezept = {"schritte": [{"id": "m", "typ": "benachrichtigen", "titel": "T",
                                "text": "hi", "kanaele": [{"typ": "push"}]}]}
        with mock.patch.object(wf.morgenbriefing, "_sende_push", return_value={"sent": 1}) as push:
            wf.ausfuehren(rezept, trocken=False)
        push.assert_called_once()

    def test_unbekannter_schritt_kippt_nicht(self):
        spur = wf.ausfuehren({"schritte": [{"id": "x", "typ": "quatsch"}]})
        self.assertIn("unbekannter Schritt-Typ", spur[0]["ergebnis"])

    def test_steuer_gate(self):
        s = {"schritte": [{"id": "x", "typ": "haussteuerung", "dienst": "light.turn_on"}]}
        # Ohne darf_steuern gesperrt (kein echter HA-Aufruf).
        self.assertIn("gesperrt", wf.ausfuehren({**s})[0]["ergebnis"])
        # Mit Freigabe wird die Funktion aufgerufen (hier gemockt).
        with mock.patch.object(wf, "_haussteuerung", return_value="ausgeführt"):
            self.assertEqual(wf.ausfuehren({**s, "darf_steuern": True})[0]["ergebnis"], "ausgeführt")

    def test_faellige_registry(self):
        import datetime as dt
        rezept = {"name": "r", "schritte": []}
        reg = {"r": {"aktiv": True, "zeit": "07:00"}}
        jetzt = dt.datetime(2026, 12, 22, 8, 0)
        with mock.patch.object(wf, "rezepte", return_value={"r": rezept}), \
             mock.patch.object(wf, "_registry", return_value=reg), \
             mock.patch.object(wf, "_registry_speichern"), \
             mock.patch.object(wf, "ausfuehren", return_value=[]):
            raus = wf.faellige(jetzt)
        self.assertEqual([r["name"] for r in raus], ["r"])
        # schon heute gelaufen -> nicht mehr fällig
        reg["r"]["letzter_lauf"] = "2026-12-22T07:00"
        with mock.patch.object(wf, "rezepte", return_value={"r": rezept}), \
             mock.patch.object(wf, "_registry", return_value=reg), \
             mock.patch.object(wf, "_registry_speichern"):
            self.assertEqual(wf.faellige(jetzt), [])


if __name__ == "__main__":
    unittest.main()
