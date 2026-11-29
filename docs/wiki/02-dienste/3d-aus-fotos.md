# 3D aus Fotos

Die Kachel **3D aus Fotos** auf dem Dashboard macht aus Fotos eines
Gegenstands ein 3D-Modell – mit 3D-Vorschau im Browser und Download als
`.glb` oder `.obj`. Alles läuft **auf dem eigenen Server**, nichts geht in
eine Cloud. Nur im Heimnetz oder über VPN.

---

## Ziel

Du fotografierst einen Gegenstand (Vase, Figur, Ersatzteil …) und bekommst
ein 3D-Modell, das du drehen, weitergeben, in ein 3D-Programm laden oder
für den 3D-Druck weiterverarbeiten kannst.

Es gibt zwei Verfahren:

| | **Schnell (KI)** | **Genau (Photogrammetrie)** |
|---|---|---|
| Fotos | 1 (das erste wird genutzt) | 20–50 rundherum (mindestens 8) |
| Dauer | kurz | deutlich länger, je nach Fotoanzahl (beide nicht systematisch gemessen; die Seite zeigt die Dauer je Modell) |
| Form | Rückseite wird von der KI **geraten** | echte Form aus allen Blickwinkeln |
| Farbe | grobe Farben je Punkt, keine Fototextur | echte Fototextur |
| Gut für | schnellen Eindruck, Spielerei | Nachbau, Dokumentation, Weiterbearbeitung |
| Technik | TripoSR | COLMAP + OpenMVS |

Beide Verfahren liefern **keinen echten Maßstab** – Größenangaben im
Modell sind willkürlich.

---

## Voraussetzungen

- Du bist im Heimnetz oder über [VPN](../04-betrieb/vpn-zugriff.md)
  verbunden.
- Du hast einen **API-Schlüssel** der Job-API (derselbe wie für Aufträge,
  Backup, Wissen). Noch keiner? Siehe
  [Mnemosyneum-App](../00-einstieg/mnemosyneum-app.md).
- Der Dienst ist eingerichtet (macht der Installer; von Hand:
  `sudo scripts/3d-aus-fotos/einrichten.sh`). Oben auf der Seite steht
  „Schnell: bereit · Genau: bereit“.

---

## Gute Fotos

**Schnell:** ein Foto, Gegenstand mittig und vollständig im Bild, ruhiger
Hintergrund (der Hintergrund wird automatisch entfernt), gutes Licht.

**Genau:**

- Einmal (besser zweimal in verschiedenen Höhen) **rundherum** gehen,
  alle paar Schritte ein Foto – jedes Foto soll sich mit dem vorigen
  **zu mehr als der Hälfte überschneiden**.
- **Scharf**, gleichmäßiges Licht, keine harten Schatten, kein Blitz.
- Der Gegenstand bewegt sich nicht (nicht drehen – du gehst herum).
- Schwierig bis unmöglich: glänzende, spiegelnde, durchsichtige und
  einfarbige Flächen ohne Struktur.
- iPhone: Fotos über „Fotos auswählen“ hochladen; Safari wandelt sie
  dabei in JPEG um. Erlaubt sind JPEG, PNG und WebP bis 25 MB je Foto.
- Du musst die Fotos **nicht verkleinern**: der Browser skaliert jedes
  Foto vor dem Hochladen selbst auf 2000 px herunter (der Server rechnet
  ohnehin nur damit). So laden auch 20–50 Handy-Fotos zuverlässig hoch,
  ohne das Gerät aufzuheizen oder die Verbindung zu überlasten.

---

## Schritt-für-Schritt-Anleitung

1. Dashboard öffnen (`https://mnemosyneum.fritz.box:1443/` oder die
   installierte App) und die Kachel **3D aus Fotos** antippen.
2. Oben den **API-Schlüssel** eintragen und **Merken** tippen (bleibt nur
   in diesem Browser gespeichert).
3. **Schnell (KI)** oder **Genau (Photogrammetrie)** wählen, optional
   einen Namen eingeben.
4. Fotos in die Fläche ziehen oder antippen und auswählen.
5. **Hochladen und starten** tippen. Jedes Foto wird im Browser auf
   2000 px verkleinert und einzeln hochgeladen; bricht ein Upload kurz ab,
   wird er automatisch bis zu dreimal wiederholt. Danach zeigt der Balken
   den Fortschritt mit dem aktuellen Schritt.
6. Ist das Modell fertig: **3D-Vorschau** öffnet es zum Drehen (Finger
   bzw. Maus). **.glb speichern** und **.obj (ZIP) speichern** laden es
   herunter.
7. **Löschen** entfernt Modell und alle Daten sofort; während der
   Berechnung heißt der Knopf **Abbrechen**.

---

## Was mit deinen Fotos passiert

- Die Fotos liegen nur in einem abgetrennten Arbeitsbereich auf dem
  Server – nicht im Repository, nicht im Backup, nicht in der
  Wissensbasis oder der Suche.
- Gerechnet wird in zwei Containern **ohne Netzwerkzugang**: die Fotos
  können den Server dabei nicht verlassen.
- Die Fotos werden **direkt nach der Berechnung gelöscht** (auch wenn sie
  scheitert). Metadaten wie der Aufnahmeort werden schon vorher entfernt.
- Das fertige Modell bleibt **7 Tage** abrufbar und wird dann
  automatisch gelöscht. Das Datum steht beim Modell.
- **Im Archiv ablegen** (nur Verwalter-Schlüssel): kopiert nur das
  fertige Modell (`.glb` und `.obj`-ZIP, nie die Fotos) dauerhaft nach
  `Archive/3d-modelle/<Datum>-<Name>-<Verfahren>-<Kürzel>/`. Nur für
  eigene Gegenstände gedacht – Modelle von Fotos anderer gehören nicht
  ins Archiv.

---

## Erfolgskontrolle

- Nach dem Start wandert der Balken, darunter steht der aktuelle Schritt.
- Fertige Modelle zeigen „fertig“, Anzahl Flächen, Dauer und ob auf der
  Grafikkarte oder dem Prozessor gerechnet wurde.
- Die 3D-Vorschau zeigt das Modell und dreht sich langsam.

---

## Typische Fehler

| Beobachtung | Ursache | Lösung |
|---|---|---|
| „API-Schlüssel ist falsch oder fehlt“ | falscher Schlüssel | richtigen Schlüssel eintragen und „Merken“ |
| „noch nicht eingerichtet“ | Dienst fehlt | `sudo scripts/3d-aus-fotos/einrichten.sh` |
| „Schnell: läuft nicht“ / „Genau: läuft nicht“ | Container gestoppt | `sudo scripts/3d-aus-fotos/einrichten.sh --ohne-bau` |
| „Nur JPEG, PNG oder WebP“ | z. B. HEIC direkt vom Rechner | Foto als JPEG exportieren |
| „Die Fotos passten nicht zusammen“ (Genau) | zu wenig Überlappung, unscharf, glänzend | mehr Fotos, dichter beieinander, matte Oberfläche |
| „x von y Fotos passten ins Modell“ (Hinweis) | einzelne Fotos ließen sich nicht zuordnen | Modell ist trotzdem fertig; für mehr Details mehr Überlappung |
| Schnell rechnet auf dem „Prozessor“ | Grafikkarte gerade vom Chat-Modell belegt | so gewollt – dauert nur etwas länger |
| „Höchstens 6 Aufträge gleichzeitig“ | alte Modelle liegen noch | alte löschen |

---

## Rückgängig machen

Dienste stoppen: `sudo docker compose -p ki -f compose/ki/3d-aus-fotos.yml
down`. Die Kachel versteckst du, indem du den Eintrag „3D aus Fotos“ aus
`services/system/mnemo-tools/dashboard/dashboard-config.js` entfernst.
Vollständiges Entfernen (Benutzer, Arbeitsbereich, Modelle): ADR-0119 in
`docs/DECISIONS.md`, Abschnitt „Rücksetzen“.

---

## Technik (kurz)

- Seite `/3d` und Schnittstelle `/v1/3d…` gehören zur Job-API
  (`scripts/jobs/dreid_manager.py`), alles hinter dem API-Schlüssel.
  Vorschau und Download nutzen ein kurzlebiges **Ticket** (10 Minuten),
  weil `<model-viewer>` und Download-Links keinen Schlüssel mitschicken
  können – wie bei den [Kameras](kameras.md).
- Gerechnet wird in `mnemo-3d-schnell` und `mnemo-3d-genau`
  (`compose/ki/3d-aus-fotos.yml`): kein Netzwerk, eigener Benutzer
  `mnemo-3d`, schreibgeschütztes Dateisystem, nur der Auftragsordner
  beschreibbar, CPU- und Speichergrenzen, niedrige Priorität.
- **Grafikkarte:** Schnell nutzt sie nur, wenn mindestens 3,5 GB frei
  sind, und belegt höchstens 4,5 GB; danach ist sie wieder ganz frei. Ist
  das Chat-Modell geladen, rechnet Schnell auf dem Prozessor. Genau
  rechnet immer auf dem Prozessor.
- Arbeitsbereich: `/var/lib/mnemo-3d/auftraege` (Fotos, Ergebnisse),
  `/var/lib/mnemo-3d/modelle` (KI-Gewichte, ca. 1,9 GB, beim Einrichten
  geladen, nicht im Installationspaket).
- 3D-Vorschau: `<model-viewer>` 4.4.0, lokal eingebunden (keine
  Verbindung zu einem CDN).
- Nachweis der Trennung: `sudo scripts/3d-aus-fotos/isolation-check.py`;
  Gesamttest: `sudo scripts/3d-aus-fotos/e2e-test.py`.

---

## Weiterführende Artikel

- [Kameras ansehen](kameras.md) – gleiches Ticket-Verfahren
- [Ollama](ollama.md) – das Chat-Modell, dem die Grafikkarte zuerst gehört
- [VPN-Zugriff](../04-betrieb/vpn-zugriff.md) – von unterwegs
- [Mnemosyneum-App](../00-einstieg/mnemosyneum-app.md) – API-Schlüssel
- Architekturentscheidung: ADR-0119 in `docs/DECISIONS.md`
