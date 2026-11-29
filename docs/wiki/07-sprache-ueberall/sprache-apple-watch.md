# Sprache auf der Apple Watch

Wie du dir mit einem selbst erstellten Kurzbefehl ("Shortcut") eine
Frage von der Apple Watch aus beantworten lässt.

> **Empfohlen seit 15.11.2026 (ADR-0115): ohne Siri, komplett lokal.** Die
> Home-Assistant-App auf der Uhr hat Assist eingebaut: App öffnen →
> Mikrofon → sprechen. Erkennung, Antwort und Stimme kommen vom eigenen
> Server (Pipeline „Mnemosyneum“), auch Hausfragen wie „Wie warm ist es im
> Wohnzimmer?“. Einrichtung und Bedienung: [Sprache über Home
> Assistant](sprache-home-assistant.md). Der Kurzbefehl unten bleibt als
> Alternative – er nutzt Siri, deren Spracherkennung bei Apple läuft.

---

## Ziel

Nach diesem Artikel kannst du auf der Apple Watch (per Siri oder
Fingertipp) eine Frage stellen und dir die Antwort direkt am Handgelenk
vorlesen lassen.

---

## Voraussetzungen

- Ein iPhone mit der **Kurzbefehle**-App (Shortcuts), das mit deiner
  Apple Watch gekoppelt ist.
- Das iPhone/die Watch ist im selben Heimnetzwerk wie der
  Mnemosyneum-Server, **oder** hat über eine andere Route (z. B. VPN)
  Zugriff auf ihn — dieser MVP setzt keine Internet-Erreichbarkeit
  voraus.
- Deinen persönlichen API-Schlüssel für die Ask-API (frage den
  Administrator danach — seit Sprint 013 hat jedes Gerät seinen
  eigenen Schlüssel, deiner liegt auf dem Server unter
  `config/mnemo/api-clients.json`, Eintrag `apple-watch`).
- **Hinweis:** Dieser Artikel beschreibt den Weg, den du selbst gehen
  musst — die Kurzbefehle-Datei kann nicht automatisch für dich erzeugt
  werden, da sie nur über Apples eigene Kurzbefehle-App erstellt und
  einer Apple-ID zugeordnet werden kann.

---

## Schritt-für-Schritt-Anleitung

1. Öffne auf dem iPhone die **Kurzbefehle**-App → **+** (neuer
   Kurzbefehl).
2. Füge die Aktion **"Text diktieren"** hinzu (Sprache: Deutsch).
3. Füge die Aktion **"Inhalte von URL abrufen"** hinzu:
   - Methode: `POST`
   - URL: `https://<Server-Adresse>:5443/v1/ask`
   - Kopfzeilen (Headers): `X-Mnemo-Api-Key` = `<dein Schlüssel>`,
     `Content-Type` = `application/json`
   - Anfragetext (Request Body, JSON):
     ```json
     { "question": "Diktierter Text", "spoken": true, "top_k": 5 }
     ```
     ("Diktierter Text" hier durch die Variable aus Schritt 2 ersetzen,
     nicht als wörtlichen Text eintragen.)
4. Füge die Aktion **"Wörterbuchwert abrufen"** hinzu, Schlüssel:
   `answer` (liest die Antwort aus der JSON-Rückgabe).
5. Füge die Aktion **"Text vorlesen"** ("Speak Text") hinzu, Text: das
   Ergebnis aus Schritt 4.
6. Benenne den Kurzbefehl, z. B. "Frag Mnemosyneum", und aktiviere
   unter den Kurzbefehl-Einstellungen **"Auf Apple Watch anzeigen"**
   und **"Mit Siri verwenden"**.

### Benutzung

- Auf der Watch: Kurzbefehle-App öffnen → "Frag Mnemosyneum" antippen,
  oder
- "Hey Siri, Frag Mnemosyneum" sagen (der von dir vergebene Name in
  Schritt 6 ist gleichzeitig die Siri-Phrase).

---

## Erfolgskontrolle

Nach dem Antippen/Ansagen diktierst du deine Frage, die Watch zeigt
kurz eine Aktivität an, und liest dir anschließend eine Antwort vor.

---

## Typische Fehler

- **"Inhalte von URL abrufen" schlägt fehl / Zeitüberschreitung:**
  Prüfe, ob iPhone/Watch tatsächlich im selben Netzwerk wie der Server
  sind, und ob die Adresse/der Port (`:5443`) stimmen.
- **Fehler wegen eines nicht vertrauenswürdigen Zertifikats:** Wie bei
  [Sprache auf dem iPhone](sprache-iphone.md) beschrieben, muss das
  Server-Zertifikat einmalig auf dem iPhone (gilt dann auch für die
  gekoppelte Watch) als vertrauenswürdig eingestuft werden.
  Kurzbefehle sind bei unvertrauten Zertifikaten strenger als Safari —
  diesen Schritt zuerst erledigen.
- **"Wörterbuchwert abrufen" findet keinen Schlüssel `answer`:** Die
  Ask-API hat vermutlich einen Fehler zurückgegeben (z. B. falscher
  API-Schlüssel) — prüfe die Kopfzeilen aus Schritt 3 nochmal genau.
- **Fehlermeldung mit `"code": "rate_limited"`:** Zu viele Anfragen in
  kurzer Zeit — kurz warten und erneut versuchen. Jedes Gerät hat ein
  eigenes Limit pro Minute.

---

## Rückgängig machen

Den Kurzbefehl in der Kurzbefehle-App löschen (nach links wischen →
Papierkorb-Symbol) — das ändert nichts am Server.

---

## Weiterführende Artikel

- [Sprache auf dem iPhone](sprache-iphone.md)
- [Eine Frage an die Wissensbasis stellen](../06-mnemo/frage-stellen.md)
- [Sprachdialog mit der Wissensbasis (Terminal)](../06-mnemo/sprachdialog.md)
