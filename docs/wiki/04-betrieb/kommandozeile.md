# Kommandozeile im Dashboard

🇩🇪 **Deutsch** · 🇬🇧 [English](../../en/wiki/04-betrieb/kommandozeile.md)

Befehle am Server eingeben, ohne eine SSH-App wie Termius: im Browser, in der iPhone- und in der Mac-App, zu Hause und
unterwegs per VPN.

---

## Ziel

Du öffnest eine Kommandozeile (CLI) deines Servers im Dashboard, führst Befehle aus und sperrst sie wieder.

---

## Voraussetzungen

- Du bist Verwalter.
- Das Dashboard hat ein **Passwort**. Du denkst es dir selbst aus: im Dashboard **Mehr → Datenschutz → Passwort fürs Dashboard**,
  zweimal eingeben, **Passwort setzen**. Ohne Passwort bleibt die Kommandozeile zu, denn hier hat man **vollen Zugriff auf den
  Server**.

---

## Schritt-für-Schritt-Anleitung

1. Kachel **„Kommandozeile“** öffnen (Gruppe System).
2. Das Passwort fürs Dashboard eingeben, **„Öffnen“**. Ist es im Passwort-Manager gespeichert, füllt Face ID es aus.
3. Befehl tippen und Enter. Oder einen **Schnellbefehl** antippen: Systemprüfung, Status, Claude anmelden, Auslastung,
   Speicherplatz.
4. Fertig? Auf das **Schloss** oben rechts tippen.

Die untere Leiste hat die Tasten, die am Handy fehlen: Esc, Tab, Strg, ^C (abbrechen), Pfeile, Einfügen und Sonderzeichen.
Sie lässt sich zur Seite schieben. **Strg** gilt für die nächste Taste: Strg, dann `c`. **A−** und **A+** ändern die Schrift.

**Zwei Fenster:** „Server“ ist die Kommandozeile. „Claude“ zeigt die laufende Claude-Sitzung dieses Servers, wenn er eine hat.

**Handy gesperrt oder Verbindung weg?** Die Seite verbindet sich von selbst wieder, und alles ist, wie es war. Auch lange
Befehle laufen auf dem Server weiter.

### Claude neu anmelden

Die Claude-Anmeldung des Servers läuft nach einigen Wochen ab. Dann stehen Aufträge, Projektwerkstatt und die Fernsteuerung
still. Drei Tage vorher kommt eine [Mitteilung](../02-dienste/mitteilungen.md) („Wartung“).

1. Den Schnellbefehl **„Claude anmelden“** antippen.
2. Den Link antippen, der erscheint, und dich dort anmelden.
3. Zeigt die Seite einen Code: kopieren, hier **„Einfügen“** antippen, Enter.
4. **„Systemprüfung“** antippen. Dort steht „Claude ist angemeldet bis …“.

Gibt es oben das Fenster **„Claude“**, öffne es danach einmal. Steht dort noch eine Fehlermeldung, drücke Enter und öffne es
noch einmal: Die Sitzung startet dann neu.

---

## Erfolgskontrolle

Nach **„Systemprüfung“** endet die Ausgabe mit „Ergebnis: keine Probleme gefunden.“

---

## Typische Fehler

- **„Lege zuerst ein Passwort fürs Dashboard fest“:** siehe Voraussetzungen.
- **Passwort vergessen:** Auf der Anmeldeseite des Dashboards (nach **Mehr → Abmelden**) **„Passwort vergessen?“** antippen und
  mit dem API-Schlüssel für Verwalter ein neues setzen. Alle Browser müssen sich danach neu anmelden.
- **Die Seite fragt nach dem „API-Schlüssel für Verwalter“:** Das ist nicht das Passwort, sondern der Schlüssel, den auch die
  anderen Verwalter-Seiten benutzen.
- **Es fragt wieder nach dem Passwort:** 30 Minuten nach der letzten Eingabe, spätestens nach 12 Stunden und nach einem
  Neustart des Dienstes sperrt sich die Kommandozeile. Deine Befehle laufen trotzdem weiter.
- **Ältere Ausgabe fehlt:** nach oben wischen oder **„Seite ↑“** antippen. Mit `q` geht es zurück zur Eingabe.
- **`top` oder eine Anleitung geht nicht zu:** `q` tippen, sonst **^C**.

---

## Sicherheit

Zwei Schlösser: der Verwalter-Zugang und bei jedem Öffnen noch einmal das Passwort. Falsche Versuche müssen immer länger warten.
Getippte Befehle und Ausgaben werden nicht protokolliert. Auf der Sperrseite steht, wann und mit welchem Gerät zuletzt geöffnet
wurde. Aus dem Internet ist die Seite nicht erreichbar, nur im eigenen Netz und per VPN.

---

## Rückgängig machen

Eine laufende Sitzung beendest du mit `exit`. Ohne Dashboard-Passwort ist die Kommandozeile ganz gesperrt.

---

## Weiterführende Artikel

- [Datenschutz](datenschutz.md) — Passwort fürs Dashboard, angemeldete Browser
- [VPN-Zugriff](vpn-zugriff.md) — das Dashboard unterwegs
- [Arbeiten mit mnemo](../06-mnemo/arbeiten-mit-mnemo.md) — die wichtigsten Befehle
- Technisch: `scripts/jobs/kommandozeile.py`, ADR-0232
