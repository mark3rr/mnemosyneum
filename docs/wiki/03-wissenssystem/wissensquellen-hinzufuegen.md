# Wissensquellen hinzufügen

Wie du ein neues Dokument ins Wissenssystem aufnimmst, damit es
automatisch aufbereitet wird.

---

## Ziel

Nach diesem Artikel kannst du ein neues Dokument als "Wissensquelle"
registrieren, sodass das System es beim nächsten Lauf automatisch
verarbeitet.

---

## Voraussetzungen

- Zugang zum Server, um Dateien anzulegen.
- Ein Text im Markdown-Format (eine einfache Textdatei mit der Endung
  `.md`) — aktuell ist das die einzige Art von Dokument, die tatsächlich
  automatisch verarbeitet wird. Ein eigener Quellentyp `"website"` ist im
  System bereits vorgesehen (`knowledge/curators/website-curator.json`),
  aber noch nicht umgesetzt (`active: false`) -- siehe
  [Curatoren](curatoren.md), Abschnitt "Typische Fehler". Für Wikipedia-
  Artikel und die meisten normalen Webseiten gibt es trotzdem einen
  einfachen Umweg, siehe „Externe Quellen (Wikipedia, Webseiten)" weiter
  unten -- einmalig als Markdown-Datei speichern, danach ganz normal wie
  jede andere Quelle hier registrieren.
- Mindestens ein passendes Thema muss bereits existieren (siehe
  [Themen hinzufügen](themen-hinzufuegen.md)) — falls nicht, zuerst dort
  weiterlesen.

---

## Schritt-für-Schritt-Anleitung

1. **Lege das Dokument selbst ab**, irgendwo unter `docs/` im
   Projektverzeichnis, z. B. `docs/anleitungen/kaffeemaschine.md`.
   **Wichtig:** Nur Orte unter `docs/` funktionieren — das Wissenssystem
   kann aktuell nur von dort lesen.
2. **Lege einen neuen Registrierungs-Eintrag an**, eine neue Datei unter
   `knowledge/sources/<eigene-id>.json` (die id nur aus Kleinbuchstaben,
   Ziffern und Bindestrichen, z. B. `kaffeemaschine-anleitung`). Als
   Vorlage dient ein bestehender Eintrag, z. B.
   `knowledge/sources/mnemosyneum-charta.json`:
   ```json
   {
     "id": "kaffeemaschine-anleitung",
     "name": "Anleitung Kaffeemaschine",
     "description": "Bedienungsanleitung der Küchen-Kaffeemaschine.",
     "source_type": "markdown",
     "uri": "docs/anleitungen/kaffeemaschine.md",
     "active": true,
     "topics": ["haushalt"],
     "tags": ["kaffeemaschine", "küche"],
     "priority": "low",
     "update_interval": "P30D",
     "schedule": null,
     "last_successful_run": null,
     "last_error": null,
     "last_wissensobjekt_id": null,
     "version": 1,
     "last_known_checksum": null,
     "owner": "admin",
     "config": { "encoding": "utf-8" }
   }
   ```
   Die Felder mit `last_` am Anfang und `version` trägst du **nicht**
   selbst ein/aus — die pflegt das System automatisch beim ersten Lauf.
   Wichtig sind für dich: `id`, `name`, `description`, `source_type`
   (immer `"markdown"`, siehe Voraussetzungen), `uri` (der Pfad aus Schritt
   1), `active` (`true`), `topics` (mindestens ein existierendes Thema,
   siehe [Themen hinzufügen](themen-hinzufuegen.md)) und `owner`.
   **Hinweis:** `"haushalt"` in diesem Beispiel ist frei erfunden — trage
   dort ein Thema ein, das bereits unter `knowledge/topics/` existiert,
   oder lege es vorher an.
3. **Stelle sicher, dass die neue Datei dem richtigen Benutzer gehört**,
   damit das System sie lesen und aktualisieren darf:
   ```
   chown -R 1000:1000 knowledge/sources/kaffeemaschine-anleitung.json
   ```
4. **Warte auf den nächsten automatischen Lauf**, oder stoße ihn manuell
   an (siehe [n8n](../02-dienste/n8n.md), Schritt 4).

---

## Externe Quellen (Wikipedia-Artikel, beliebige Webseiten) hinzufügen

### Variante A: über die Weboberfläche (empfohlen)

- <https://mnemo-knowledge.local/> (im WLAN)
- <https://mnemo-knowledge.fritz.box/> (über [VPN](../04-betrieb/vpn-zugriff.md))
- <https://mnemosyneum.fritz.box:9443/wissen> (Portadresse, funktioniert immer)

URL eintragen, Thema wählen (oder direkt auf der Seite neu anlegen),
**Hinzufügen** -- erledigt alle Schritte unten (Seite abrufen, als
Markdown speichern, registrieren, Pipeline anstoßen) automatisch im
Hintergrund. Gleicher API-Schlüssel wie die [Job API](../01-systemueberblick/job-api.md),
dort auch die technischen Details zu diesem Endpunkt.

### Podcasts, Audio, Videos und Recherche (Seite „Wissen“, ADR-0102)

Die Seite hat vier Reiter:

| Reiter | Was du eingibst | Was passiert |
|---|---|---|
| 🌐 **Webseite** | Adresse einer Seite | Text wird extrahiert (wie oben) |
| 🎧 **Podcast / Audio** | Podcast-Feed (RSS), Folgen-Seite oder MP3-Adresse | „Prüfen“ zeigt bei einem Feed die Folgen zur Auswahl; die Folge wird heruntergeladen und mit **Whisper** (auf dem Prozessor) in Text umgewandelt |
| 🎬 **Video** | YouTube, Vimeo, Mediatheken u. v. m. | Vorhandene **Untertitel** werden bevorzugt (dauert Sekunden), sonst Spracherkennung |
| 🔎 **Recherche** | Stichwort oder Frage, **Tiefe** (0–6) und **Umfang** (3–100 Seiten) per Schieberegler | Suche über die eigene Suchmaschine (SearXNG), die besten Treffer werden gelesen, ihren Links wird bis zur gewählten Tiefe gefolgt (wahlweise nur innerhalb derselben Website) |

- **Dauer der Spracherkennung** (Whisper `small`, Standard): etwa ein
  Drittel der Spielzeit -- eine Stunde Podcast ≈ 20 Minuten. `medium`
  ist genauer, braucht aber etwa so lange wie die Spielzeit; höchstens
  4 Stunden pro Medium. Es läuft immer nur eine Transkription gleichzeitig
  (weitere warten), Recherchen höchstens zwei.
- **Recherche-Qualität:** gespeichert werden nur Seiten mit genug Text
  (≥ 1 200 Zeichen), die mindestens 60 % der Suchbegriffe enthalten und
  einen davon im Titel oder in der Adresse haben; doppelte Inhalte und
  schon vorhandene Adressen werden übersprungen, `robots.txt` wird
  beachtet, höchstens ein Abruf pro Sekunde und Website. Jede Seite wird
  eine eigene Quelle mit dem Schlagwort `recherche:<stichwort>`.
- **Keine Werbe- und Katalogseiten:** Shops, Marktplätze (Amazon, eBay,
  Idealo …) und Produktkataloge werden bei der Recherche aussortiert –
  erkannt an der Adresse (`/shop`, `/produkt`, `/warenkorb` …) und an
  Kaufsignalen im Text (Preise, „in den Warenkorb", „zzgl. Versand" …).
  Der Filter ist bewusst vorsichtig: ein Ratgeber, der nebenbei einen
  Preis nennt, bleibt erhalten. Eine *einzeln* von Hand hinzugefügte
  Seite (Reiter „Webseite") ist davon nicht betroffen – die hast du ja
  bewusst gewählt.
- **Keine PR- und Pressemitteilungen:** Unternehmens-Pressezentren
  (z. B. „News Center Microsoft"), Presseportale (presseportal, openpr,
  PR Newswire …) und Pressemitteilungen werden ebenfalls aussortiert –
  erkannt an der Adresse (`/presse`, `/newsroom`, `/press-release` …),
  am Host oder am Titel. Das ist Marketing/Verlautbarung, kein Wissen.
- **Was wurde übersprungen? (Transparenz):** Unter jedem Recherche-Auftrag
  steht jetzt eine Zeile wie „335 besucht · 100 gespeichert · übersprungen:
  1 Shop, 12 PR/Presse, 0 bekannt". So ist sichtbar, wie viele Seiten
  angesehen und aus welchem Grund verworfen wurden. Die Liste der
  tatsächlich übernommenen Quellen steht aufgeklappt unter „Details".
- **„Fertig" heißt noch nicht „durchsuchbar":** Ein fertiger Auftrag hat
  die Quellen nur abgelegt. Das eigentliche Einbetten ins durchsuchbare
  Wissen macht danach eine Hintergrund-Pipeline (eine nach der anderen).
  Oben auf der Seite „Wissen" steht jetzt eine Zeile „⏳ Nachbearbeitung –
  noch N Eintrag(e) …", solange das läuft. Erst wenn sie verschwindet, ist
  das neue Wissen vollständig such- und abfragbar.
- **Aufträge** unten auf der Seite zeigen Fortschritt (Minuten bzw.
  Seiten), Protokoll und die übernommenen Quellen; laufende Aufträge
  lassen sich abbrechen. Aufträge laufen als eigene systemd-Units weiter,
  auch wenn die Job API neu startet.
- **privat** setzt das Schlagwort `privat`: die Quelle ist dann nur für
  dich sichtbar (Chat, Suche, Sprachassistenten), siehe
  [Wissensobjekte](wissensobjekte.md#private-wissensobjekte). Landet sie
  in einem privaten Thema wie „Gesundheit“, ist sie ohnehin privat —
  außer du gibst das Schlagwort `oeffentlich` mit (z. B. allgemeine
  Fachrecherche).
- Ablage: `docs/externe-quellen/medien/` (Transkripte mit Quelle, Dauer,
  Methode, Zeitmarken alle ~2 Minuten) und
  `docs/externe-quellen/recherche/`; Quelldateien mit `origin_url`.
- **Spotify / Apple Podcasts:** Diese Links sind kopiergeschützt und
  lassen sich nicht laden. Gibst du so einen Link ein, erkennt „Prüfen“
  das, erklärt es und **sucht automatisch den passenden RSS-Feed** des
  Podcasts (über das offene Verzeichnis fyyd). Mit einem Klick auf
  „Diesen RSS-Feed verwenden“ übernimmst du ihn und wählst die Folge wie
  bei jedem anderen Podcast. Wird kein Feed gefunden, suche den Podcast
  bei einem anderen Anbieter (Apple Podcasts hat keinen offenen Feed,
  aber die meisten Podcasts stehen auch bei fyyd, Podcast-Addict o. ä.)
  und nimm dessen RSS-Adresse.
- **Weitere Grenzen:** Seiten mit Bot-Schutz oder Bezahlschranke liefern
  keinen Text.

### Variante B: von Hand (Hintergrund, oder falls die Weboberfläche nicht erreichbar ist)

Der native Quellentyp `"website"` existiert in der Architektur, ist aber
noch nicht umgesetzt (siehe Voraussetzungen oben). Variante A automatisiert
genau das Folgende -- hier der manuelle Weg dahinter, falls du ihn von
Hand nachvollziehen oder anpassen willst: den Artikel
einmalig als saubere Markdown-Datei speichern, dann ganz normal über
Schritt 1-4 oben registrieren -- läuft danach durch denselben,
tatsächlich funktionierenden Markdown-Weg.

**Werkzeug:** [`trafilatura`](https://trafilatura.readthedocs.io/)
(serverseitig installiert, `pip install --break-system-packages
trafilatura lxml_html_clean`) -- extrahiert den eigentlichen
Artikelinhalt und ignoriert Navigation/Werbung/Seitenleisten (wie der
Lesemodus im Browser), statt rohes HTML 1:1 umzuwandeln. Ein reiner
`curl | pandoc`-Ansatz wurde getestet und verworfen -- das Ergebnis
bestand fast nur aus Menü- und Seitenleisten-Markup, kaum eigentlichem
Inhalt.

```bash
trafilatura --URL "https://de.wikipedia.org/wiki/Raspberry_Pi" \
  --markdown --with-metadata > docs/externe-quellen/raspberry-pi.md
```

Ergebnis: eine fertige `.md`-Datei mit Titel, Quell-URL, Datum und
-- sofern von der Seite angegeben -- Lizenzinfo (z. B. bei Wikipedia
automatisch `CC BY-SA 4.0`) als Frontmatter, gefolgt vom reinen
Artikeltext mit echten Markdown-Überschriften. Danach genau wie in
Schritt 2-4 oben einen `knowledge/sources/<id>.json`-Eintrag anlegen
(`source_type: "markdown"`, `uri` zeigt auf die neue Datei) und
warten/manuell anstoßen.

**Funktioniert zuverlässig für:** Wikipedia (jede Sprache, inkl.
automatischer Lizenzangabe), die meisten Blogs, Dokumentationsseiten,
Nachrichtenartikel -- alles mit normalem, serverseitig gerendertem HTML.

**Funktioniert nicht:** Seiten mit Bot-/JavaScript-Schutz (real
getestet: `raspberrypi.com/documentation` liefert nur eine
Cloudflare-„Enable JavaScript"-Seite statt echtem Inhalt, da der Server
hier ohne echten Browser/JS-Ausführung abfragt) sowie Inhalte hinter
einer Paywall oder einem Login.

**Rechtlicher Hinweis:** Die Lizenz der Originalseite gilt weiter --
bei Wikipedia (CC BY-SA) ist die private Aufnahme in die eigene,
nicht-öffentliche Wissensbasis unproblematisch; bei anderen Seiten vor
dem Speichern kurz die Nutzungsbedingungen prüfen, insbesondere wenn
der Inhalt urheberrechtlich geschützt und nicht frei lizenziert ist.

---

## Chats aus ChatGPT/Claude übernehmen

Ganze Chat-Exporte (ZIP) lassen sich über
<https://mnemo-knowledge.local/import> hochladen -- Projekte werden
Themen zugeordnet, fehlende Themen neu angelegt, jeder Chat wird eine
Wissensquelle. Details: [Job API](../01-systemueberblick/job-api.md),
Abschnitt „Chat-Export importieren".

---

## Erfolgskontrolle

Nach einem erfolgreichen Lauf:
- der Eintrag unter `knowledge/sources/<id>.json` hat jetzt einen
  ausgefüllten `last_successful_run` und `last_known_checksum`,
- ein neues Wissensobjekt ist unter `knowledge/<sammlung>/` entstanden
  (siehe [Wissensobjekte](wissensobjekte.md)).

---

## Typische Fehler

- **`last_error` ist ausgefüllt statt `last_successful_run`:** Der Text
  darin beschreibt, welcher Schritt fehlgeschlagen ist — z. B. ein Thema
  in `topics`, das es nicht gibt, oder ein `uri`, das nicht unter `docs/`
  liegt.
- **Kein neues Wissensobjekt entsteht, aber auch kein Fehler:** Das
  Dokument wurde als "unverändert" erkannt (das System merkt sich einen
  Prüfwert des Inhalts). Passiert typischerweise, wenn du den Eintrag neu
  angelegt, aber `active` auf `false` gelassen hast — prüfen und auf
  `true` setzen.
- **"EACCES: permission denied" im n8n-Protokoll:** die Datei gehört dem
  falschen Benutzer — Schritt 3 wiederholen.
- **Falsches Format in `id` oder `topics`:** nur Kleinbuchstaben, Ziffern
  und Bindestriche, keine Leerzeichen oder Großbuchstaben.

---

## Lücken finden: `scripts/knowledge-audit.py`

Entstanden aus dem Vorfall vom 23.10.2026 (26 Wiki-Seiten waren
veröffentlicht, aber nie registriert/indexiert -- siehe ADR-0076
Nachtrag). Ein kleines Prüfskript, das genau diese Klasse Lücke
automatisch findet statt erst, wenn jemand zufällig danach fragt:

```bash
python3 scripts/knowledge-audit.py
```

Prüft für jede `docs/wiki/*.md`-Seite:
- Ist sie überhaupt als Knowledge Source registriert?
- Ist die Registrierung `active`?
- Ist sie schon mindestens einmal erfolgreich durch die Pipeline
  gelaufen (`last_successful_run` gesetzt)?
- Existiert das referenzierte Wissensobjekt (`last_wissensobjekt_id`)
  tatsächlich unter `knowledge/it/`?
- Sind alle internen Markdown-Links der Seite gültig (keine toten
  Links zu nicht mehr existierenden Seiten)?

Zusätzlich umgekehrt: jede registrierte `wiki-*`-Quelle, deren `uri`
nicht mehr existiert (z. B. nach einer umbenannten/gelöschten Seite).

Exit-Code `0` bei keinem Befund, `1` sonst -- eignet sich damit auch
für einen künftigen automatischen Lauf (z. B. als letzter Schritt von
`mnemo wiki publish`, nicht nur manuell). `--json` für maschinenlesbare
Ausgabe, `--out <datei>` schreibt den Bericht zusätzlich in eine Datei.

---

## Rückgängig machen

Eine Wissensquelle vorübergehend deaktivieren, ohne sie zu löschen:
`active` in ihrer Datei auf `false` setzen — sie wird dann bei
zukünftigen Läufen übersprungen, ihre bisherige Historie bleibt erhalten.
Vollständig entfernen: die Datei unter `knowledge/sources/` löschen —
bereits daraus entstandene Wissensobjekte bleiben davon unberührt und
müssen bei Bedarf separat entfernt werden (siehe
[Wissensobjekte](wissensobjekte.md), Abschnitt "Rückgängig machen").

---

## Weiterführende Artikel

- [Themen hinzufügen](themen-hinzufuegen.md) — Voraussetzung für Schritt 2
- [Curatoren](curatoren.md) — was mit der Quelle nach der Registrierung
  passiert
- [Wissensobjekte](wissensobjekte.md) — das Ergebnis der Verarbeitung
- [n8n](../02-dienste/n8n.md) — wie du einen Lauf manuell anstößt
