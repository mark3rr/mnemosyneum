# Dashboard: Container-Übersicht und Sprache

Eingebaute Seite auf dem Dashboard (Caddy `file_server`, Ordner
`services/system/mnemo-tools/dashboard/`), auch als Kachel. Die frühere
Seite „Steuern“ (große Knöpfe) wurde am 2026-11-30 entfernt -- sie brachte
gegenüber Dashboard und App keinen Nutzen.

---

## Container (`/container.html`, Kachel „Container" 📦)

Zeigt **alle** Container (auch gestoppte) mit Lauf-Status:
🟢 läuft · 🟡 läuft, aber „unhealthy" · 🔴 gestoppt. Aktualisiert sich alle 8 s.

Datenquelle: `GET /api/stats` → `.containers` aus
`scripts/jobs/system_stats.py` (`_containers()`, `docker ps -a`). Kein
API-Schlüssel (gleiche öffentliche Live-Werte wie das Dashboard, keine
Geheimnisse). `total`/`healthy` beziehen sich auf die laufenden, `gesamt` auf
alle; jedes Item hat ein `running`-Flag.

---

## Tokens der lokalen KI

Unter der Telemetrie zeigt das Dashboard vier Werte der lokalen KI (ADR-0164):

- **Tokens / Sekunde:** Während eine Antwort entsteht, die laufende Rate (leuchtet
  cyan, mit Modell), sonst die Rate der letzten Antwort.
- **Heute**, **Diese Woche** (ab Montag) und **Gesamt:** Die große Zahl ist
  „rein + raus“; darunter steht getrennt, was an Text hineinging (Frage, Kontext)
  und was die KI schrieb, dazu die Zahl der Anfragen und die Einbettungen der
  Wissenssuche.

Gezählt wird alles, was die KI rechnet: Chat, Sprachassistent und Alexa,
Bild-Bridge, Webflyer, Nachtschicht. Dafür steht vor Ollama ein kleiner
Zähl-Durchgang (Container `ollama-zaehler`), der jede Antwort unverändert
durchreicht und nur ihre Token-Angaben mitliest. Inhalte werden nicht
gespeichert, nur Zahlen je Tag und Modell (`services/ki/ollama-zaehler/tokens.json`,
nicht in Git).

## Sprache: Deutsch oder Englisch

Dashboard, App-Tab-Leiste und alle App-Seiten (Wissen, Gesundheit, Backup,
Nachtschicht, Alarme, Kameras, 3D-Druck usw.) gibt es auf Deutsch und Englisch. Ohne eigene
Wahl richtet sich die Sprache nach dem Browser bzw. iPhone (Deutsch -> Deutsch,
alles andere -> Englisch). Umschalten: in der Tab-Leiste unten **Mehr** ->
**English** bzw. **Deutsch**. Die Wahl gilt für dieses Gerät und bleibt
gespeichert. Einige Texte, die der Server erzeugt (z. B. Erholungs-Hinweise oder
Nachtschicht-Gründe), sind vorerst noch deutsch. Eigene Kacheln können `name_en`/`description_en` mitbringen (siehe
[Eigene Dashboard-Kacheln](eigene-dashboard-kacheln.md)).

## Weiterführende Artikel

- [Eigene Dashboard-Kacheln](eigene-dashboard-kacheln.md)
- [Voice PE mit Wake-Word „Nemo"](../07-sprache-ueberall/voice-pe-nemo.md)
