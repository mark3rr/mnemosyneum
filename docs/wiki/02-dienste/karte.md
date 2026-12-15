# Karte

🇩🇪 **Deutsch** · 🇬🇧 [English](../../en/wiki/02-dienste/karte.md)

Eine Karte für deine Orte und Routen – umschaltbar zwischen Karte, Satellit und Hybrid.
Importieren aus GPX, Komoot, Google Maps und deinen iCloud-Fotos; exportieren und teilen
als GPX oder als Link für Google Maps und Apple Karten.

---

## Ziel

Nach diesem Artikel speicherst du Orte und Routen, holst Standorte aus Dateien und Fotos
herein und gibst sie an andere Apps weiter.

---

## Voraussetzungen

- Du bist Verwalter (API-Schlüssel für die Seite).
- Für iCloud-Fotos: Immich ist eingerichtet (deine Fotos mit GPS).

---

## Schritt-für-Schritt-Anleitung

1. Kachel **„Karte“** öffnen (Gruppe Kreativ), Schlüssel eintragen.
2. **Ansicht:** oben rechts zwischen **OpenStreetMap**, **Satellit** und **Hybrid** wählen.
3. **Ort hinzufügen:** **„+ Ort“**, dann in die Karte tippen, Name eingeben. Im Popup lassen
   sich Notiz, „In Google Maps / Apple Karten öffnen“, Teilen und Löschen nutzen.
4. **Route zeichnen:** **„+ Route“**, nacheinander Punkte in die Karte tippen, dann **„Route
   fertig“** und Name eingeben.
5. **Importieren:** **„Import“** → eine `.gpx`, `.kml` oder `.geojson` wählen (Komoot und der
   Google-Maps-Export „Takeout“ liefern solche Dateien). Oder **„Google-Maps-Link“** → einen
   Link einfügen, der Ort wird gesetzt.
6. **iCloud-Fotos:** **„iCloud-Fotos“** zeigt deine Fotos mit Standort als Punkte; ein Tipp
   öffnet das Vorschaubild.
7. **Exportieren/Teilen:** **„GPX exportieren“** für alles, oder je Ort/Route „Teilen“ (GPX)
   und die Links zu Google Maps bzw. Apple Karten.
8. **Mein Standort:** zeigt deine aktuelle Position (Browser fragt einmal um Erlaubnis) und
   speichert sie auf Wunsch als Ort. In der iPhone-App öffnet die Karte im Safari-Fenster –
   erscheint keine Abfrage, steht die Freigabe meist unter **Einstellungen → Apps → Safari →
   Standort** auf „Ablehnen"; dort auf „Fragen"/„Erlauben" stellen.
9. **Bei Ankunft benachrichtigen:** im Popup eines Ortes anhaken und einen Radius wählen.
   Solange die Karte geöffnet ist, meldet dir das Gerät, wenn du ankommst (einmalig
   Mitteilungen erlauben). **Auch bei geschlossener App** meldet dich die iPhone-App, wenn
   du es einschaltest: **Einstellungen → Karte → „Benachrichtigung bei Ankunft“**. Das ist
   freiwillig und standardmäßig aus; beim Einschalten fragt das iPhone nach „Standort:
   Immer“. Gibst du diese Berechtigung nicht dauerhaft, bleiben die Hintergrund-Meldungen
   aus. Überwacht werden bis zu 20 Orte mit gesetzter Flagge.
10. **Ins Wissen übernehmen:** schreibt deine Orte und Routen privat in die Wissensdatenbank,
    damit du den Chat danach fragen kannst („Welche Orte habe ich in …?“). Nur für dich,
    nicht in Git/Paket. Du bekommst eine Mitteilung, wenn es fertig ist.

Orte und Routen werden automatisch auf deinem Server gespeichert.

---

## Erfolgskontrolle

Ein hinzugefügter Ort bleibt nach dem Neuladen der Seite erhalten; der GPX-Export lässt sich
in einer anderen Karten-App öffnen.

---

## Typische Fehler

- **Karte bleibt grau:** keine Internetverbindung zu den Kartenkacheln (nur die Kacheln
  kommen von außen; deine Daten bleiben lokal).
- **„iCloud-Fotos“ fehlt:** Immich ist nicht erreichbar oder hat keine Fotos mit GPS.
- **Google-Maps-Link ohne Koordinaten:** manche Kurzlinks enthalten keine Koordinaten –
  den Ort in Google Maps öffnen und den vollständigen Link kopieren.

---

## Rückgängig machen

Orte und Routen über das Popup „Löschen“. Alle Daten liegen in `config/mnemo/karte/` auf dem
Server; zum vollständigen Entfernen diese Datei löschen. Fotos werden nur angezeigt, nicht
verändert.

---

## Weiterführende Artikel

- Technisch: ADR-0177, `scripts/jobs/static/karte_ui.html`
