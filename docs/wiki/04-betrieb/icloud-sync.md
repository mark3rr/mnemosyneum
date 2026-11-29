# iCloud-Fotos und iCloud Drive aufs Mnemosyneum holen

So holt sich das Mnemosyneum deine iCloud-Fotos und deine iCloud-Drive-Dateien
automatisch -- ganz ohne Mac. Es wird nur kopiert: In deiner iCloud wird nie
etwas verändert oder gelöscht.

---

## Zuerst: Ist „Erweiterter Datenschutz" bei dir an?

Dann kann **kein Server** auf deine iCloud zugreifen -- das ist gewollt
und die sicherere Einstellung. Ausschalten musst du ihn nicht (bei der Betreiber
schlug das Ausschalten am 06.11.2026 ohnehin mit „Problem aufgetreten"
fehl). Stattdessen:

**Fotos und Videos -- Immich-App auf dem iPhone:**

1. App **„Immich"** aus dem App Store installieren.
2. Server-Adresse `https://mnemo-fotos.local` (im WLAN), unterwegs per
   VPN `https://mnemosyneum.fritz.box:2443`. In der App unter
   Einstellungen → Netzwerk lassen sich beide hinterlegen, sie wechselt
   dann je nach WLAN automatisch.
3. Mit deinem Immich-Konto anmelden.
4. **Sicherung** öffnen, Alben wählen, **Sicherung** und
   **Hintergrund-Sicherung** einschalten.

Das iPhone lädt die Fotos selbst hoch, in Immichs eigenen Speicher
(Archive-Laufwerk, täglicher Snapshot). Kommt eine Zertifikatswarnung:
[Zertifikat auf iPhone/iPad installieren](zertifikat-iphone-ipad.md).

**Dateien aus iCloud Drive -- Dateien-App:**

1. App **Dateien** → oben „…" → **Mit Server verbinden** →
   `smb://mnemosyneum.fritz.box` (im WLAN auch `smb://192.168.178.10`).
2. Als „Registrierter Benutzer" mit `<nas-benutzer>` und dem NAS-Passwort
   anmelden.
3. Freigabe **Archive** → `documents` → `iCloud-Drive` öffnen.
4. In „iCloud Drive" Ordner markieren → **Kopieren** in diesen Ordner.
   Regelmäßig wiederholen (z. B. monatlich).

Der Rest dieses Artikels beschreibt den vollautomatischen Weg, der nur
**ohne** erweiterten Datenschutz funktioniert.

---

## Ziel

Nach diesem Artikel landen alle deine iCloud-Fotos und iCloud-Drive-Dateien
regelmäßig auf dem Mnemosyneum. Fotos siehst du zusätzlich in Immich.

---

## Voraussetzungen

- Dein iPhone (für den Bestätigungscode von Apple).
- Der API-Schlüssel der Job API (in Vaultwarden, wie bei „Wissen per URL").
- Zwei Einstellungen in deiner iCloud, auf dem iPhone unter
  **Einstellungen → [dein Name] → iCloud**, ganz unten:
  - **„Erweiterter Datenschutz"** muss **aus** sein.
  - **„Auf iCloud-Daten im Web zugreifen"** muss **an** sein.

**Hinweis:** Mit eingeschaltetem „Erweitertem Datenschutz" kommt nur ein
Apple-Gerät an deine Daten -- dann funktioniert diese Synchronisierung nicht.

---

## Schritt-für-Schritt-Anleitung

1. Dashboard öffnen und auf die Karte **iCloud** tippen
   (oder direkt <https://mnemosyneum.fritz.box:9443/icloud>).
2. API-Schlüssel eintragen und **Merken** tippen.
3. Deine **Apple-ID** (E-Mail-Adresse) eintragen und
   **Speichern & Foto-Sync starten** tippen.
4. **Fotos:** auf **Foto-Anmeldung öffnen** tippen. Es öffnet sich eine
   Seite „iCloud Photos Downloader". Dort dein **Apple-Passwort** eingeben,
   danach den **6-stelligen Code**, der auf deinem iPhone erscheint.
   Das Passwort wird nicht gespeichert.
5. **iCloud Drive:** zurück auf der iCloud-Seite unter „iCloud Drive" dein
   Apple-Passwort eingeben, **Anmelden** tippen, dann den neuen Code vom
   iPhone eingeben. Der erste Abgleich startet sofort.

Danach läuft alles von selbst: Fotos alle 6 Stunden, iCloud Drive jede
Nacht um 03:30.

---

## Wo liegen die Dateien?

| Was | Ordner auf dem Mnemosyneum |
|---|---|
| Fotos und Videos | `Archive/media/photos/icloud/<Jahr>/<Monat>` (auch in Immich) |
| iCloud Drive | `Archive/documents/iCloud-Drive` |
| In iCloud Drive gelöschte oder geänderte Dateien | `Archive/documents/iCloud-Drive-geloescht/<Datum>` |

In der iCloud gelöschte Fotos bleiben auf dem Mnemosyneum erhalten.

---

## Erfolgskontrolle

Auf der iCloud-Seite zeigt „Fotos" **lädt …** bzw. **aktuell** und eine
wachsende Zahl an Dateien; „iCloud Drive" zeigt **aktuell** und die Zeit des
letzten Abgleichs. Auf dem Dashboard steht unter „Laufzeit" ein grüner
Punkt mit **iCloud ok**.

---

## Typische Fehler

- **„Anmeldung nötig" (etwa alle 2 Monate):** Apple lässt die Anmeldung
  auslaufen. Einfach Schritt 4 bzw. 5 wiederholen. Das Dashboard zeigt
  vorher an, in wie vielen Tagen es so weit ist.
- **„Apple-ID oder Passwort falsch":** Tippfehler -- oder die Apple-ID ist
  eine andere als die auf dem iPhone.
- **„Erweiterter Datenschutz ist eingeschaltet":** siehe Voraussetzungen.
- **Der Code kommt nicht an:** Code auf einem anderen Apple-Gerät nachsehen
  oder in den iPhone-Einstellungen unter „Anmeldung & Sicherheit" →
  „Bestätigungscode erhalten".
- **Der erste Abgleich dauert sehr lange:** normal -- je nach Größe der
  Mediathek viele Stunden. Die Seite kann währenddessen geschlossen werden.

---

## Rückgängig machen

Auf der iCloud-Seite bei „iCloud Drive" **Trennen** tippen. Für die Fotos
auf dem Server: `docker compose -p medien-icloud --env-file
compose/medien/icloudpd.env -f compose/medien/icloudpd.yml down`. Bereits
geholte Dateien bleiben in beiden Fällen erhalten; in deiner iCloud ändert
sich nichts.

---

## Weiterführende Artikel

- [Backups](backups.md) — was sonst gesichert wird
- [Immich](../02-dienste/immich.md) — Fotos ansehen
- [Job API](../01-systemueberblick/job-api.md) — API-Schlüssel und die anderen Seiten
- ADR-0092 (Technik und Entscheidungen)
