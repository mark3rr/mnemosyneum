# CSR-Editor

🇩🇪 **Deutsch** · 🇬🇧 [English](../../en/wiki/02-dienste/csr-editor.md)

Eine Zertifikatsanfrage (CSR) im Browser lesen, prüfen, bearbeiten und neu
signieren – ohne Server dazwischen: der private Schlüssel verlässt dein Gerät nie.

---

## Ziel

Nach diesem Artikel kannst du einen CSR aufteilen (Felder, alternative Namen,
Schlüssel, Signatur), ihn ändern und als neue PEM-Datei herunterladen – mit einem
neuen Schlüssel oder deinem vorhandenen.

---

## Voraussetzungen

- Du bist im Heimnetz oder per VPN verbunden.
- Ein CSR im PEM-Format (beginnt mit `-----BEGIN CERTIFICATE REQUEST-----`).
- Für „vorhandenen Schlüssel“: der private Schlüssel als PKCS#8-PEM
  (`-----BEGIN PRIVATE KEY-----`). Ältere Formate wandelt
  `openssl pkcs8 -topk8 -nocrypt -in alt.key -out neu.key` um.

---

## Schritt-für-Schritt-Anleitung

1. Im Dashboard die Kachel **„CSR-Editor“** öffnen (Gruppe System) oder
   `https://mnemosyneum.fritz.box:1443/csr-editor/` aufrufen.
2. Den CSR in das obere Feld einfügen und **„Aufteilen“** klicken. Angezeigt
   werden: ob die Signatur gültig ist, Schlüsseltyp und -länge, Algorithmus,
   die Subjekt-Felder und die alternativen Namen (DNS, IP, E-Mail).
3. Felder ändern: leere Felder fallen weg, OU darf mehrere Werte haben
   (durch Komma getrennt), Umlaute gehen. Alternative Namen mit
   **„SAN hinzufügen“** bzw. **„Entfernen“** pflegen.
4. **Modus wählen:**
   - **Neuer Schlüssel:** Typ wählen (RSA 2048/3072/4096, EC P-256/P-384).
   - **Vorhandener Schlüssel:** den privaten Schlüssel einfügen. Die Seite
     prüft, ob er zum CSR passt („Schlüssel passt zum CSR“).
5. **„Erzeugen“** klicken und den neuen CSR herunterladen, bei neuem
   Schlüssel auch den Schlüssel.

---

## Erfolgskontrolle

```bash
openssl req -in neu.csr -noout -verify -subject
```

meldet `verify OK` und das Subjekt so, wie du es eingegeben hast.

---

## Typische Fehler

- **„Fehler beim Parsen: Invalid CSR“** (oder „… Failed to parse CSR“): Es fehlt
  die BEGIN-/END-Zeile, der Text ist abgeschnitten, oder es ist ein Zertifikat
  statt einer Anfrage (`BEGIN CERTIFICATE`).
- **„Bitte laden Sie zuerst einen CSR mit "Aufteilen"“:** Vor „Erzeugen“ muss ein
  CSR aufgeteilt sein – auch wenn du nur einen neuen erstellen willst.
- **„passt nicht“ beim vorhandenen Schlüssel** (statt „Schlüssel passt zum CSR“): Der Schlüssel gehört zu einem
  anderen CSR. Mit `openssl req -in alt.csr -noout -pubkey` und
  `openssl pkey -in alt.key -pubout` vergleichen.
- **„Fehler beim Importieren des Schlüssels: Invalid private key PEM“:** Der
  Schlüssel ist nicht PKCS#8 (`BEGIN RSA PRIVATE KEY`, `BEGIN EC PRIVATE KEY`) –
  erst umwandeln (siehe Voraussetzungen).
- **Der heruntergeladene Schlüssel ist unverschlüsselt.** Sicher ablegen, nicht
  mailen; bei Bedarf mit `openssl pkcs8 -topk8 -v2 aes-256-cbc` verschlüsseln.

---

## Rückgängig machen

Entfällt, weil die Seite nichts auf dem Server speichert. Heruntergeladene
Dateien einfach löschen; der ursprüngliche CSR bleibt unverändert.

---

## Weiterführende Artikel

- [Lokaler Agent](../06-mnemo/lokaler-agent.md) — der Editor wurde vom lokalen
  Coding-Agenten gegen eine feste Abnahme gebaut
- Technisch: `services/system/mnemo-tools/csr-editor/LIESMICH.md`, ADR-0141
