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
