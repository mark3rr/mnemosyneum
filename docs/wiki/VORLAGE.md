# Vorlage für Wiki-Artikel

Jeder Artikel in diesem Wiki folgt demselben Aufbau. Das ist Absicht: Wenn
du weißt, wie ein Artikel aufgebaut ist, findest du dich in jedem anderen
sofort zurecht — auch wenn du das Wiki erst nach Jahren wieder aufschlägst.

Diese Vorlage gilt für **jeden** Artikel, auch für Nachschlage-Artikel wie
das Glossar oder die FAQ. Wenn ein Abschnitt für einen bestimmten Artikel
nicht sinnvoll ausfüllbar ist (z. B. "Rückgängig machen" bei einem Artikel,
der nichts verändert), wird das im Artikel offen so benannt
("Entfällt, weil …") statt den Abschnitt einfach wegzulassen.

---

## Aufbau

```markdown
# Titel des Artikels

Ein bis zwei Sätze: Worum geht es hier, in einfachen Worten?

---

## Ziel

Was kann ich nach diesem Artikel tun oder verstehen? Ein konkretes,
greifbares Ergebnis, keine vage Absicht.

---

## Voraussetzungen

Was muss vorher erledigt oder vorhanden sein? Wenn nichts vorausgesetzt
wird, steht hier "Keine besonderen Voraussetzungen."

---

## Schritt-für-Schritt-Anleitung

1. Nummerierte, konkrete Schritte.
2. Ein Schritt pro Zeile.
3. Mit echten Beispielen (echte Dateinamen, echte Befehle, echte Orte im
   System) statt Platzhaltern, wo immer möglich.

---

## Erfolgskontrolle

Woran erkenne ich, dass es funktioniert hat? Ein konkreter Check, kein
"es sollte jetzt funktionieren".

---

## Typische Fehler

Was geht häufig schief, und was bedeutet die Fehlermeldung dann wirklich?
Liste der bekannten Stolperfallen, nicht nur "prüfe deine Eingabe".

---

## Rückgängig machen

Wie mache ich den Schritt rückgängig, falls etwas schiefgegangen ist oder
ich es mir anders überlegt habe? Falls der Artikel nichts verändert, steht
hier ausdrücklich "Entfällt, weil …".

---

## Weiterführende Artikel

- [Artikelname](pfad-zur-datei.md) — wofür der Artikel weiterhilft
```

---

## Zweite Vorlage: Dienst-Referenz (Kapitel 02)

Seit Sprint 023 (ADR-0061) hat jeder produktive Dienst zusätzlich eine
**Dienst-Referenz** in Kapitel 02 -- kein Widerspruch zur obigen Regel
"keine Architekturbegründungen im Wiki" (ADR-0022), sondern eine andere
Kategorie von Information: reine **Betriebsfakten** (welcher Port,
welches Compose-File, welches Volume) statt **Architekturbegründung**
(warum dieser Port, warum dieses Netzwerk-Layout). Fakten gehören ins
Wiki, Begründungen bleiben im Developer Kit/in den ADRs -- die
Dienst-Referenz verlinkt dorthin, statt die Begründung zu wiederholen.

```markdown
# Titel des Dienstes

Ein bis zwei Sätze: Was macht dieser Dienst?

---

## Zweck

## Architektur und Einordnung

Kurzer Absatz + Verweis auf die technische Architekturdokumentation
für das "Warum".

## Steckbrief

| Feld | Wert |
|---|---|
| URL | |
| Ports | |
| Compose-Datei | |
| Containername | |
| Image | |
| Netzwerke | |
| Datenverzeichnisse | |
| Bind Mounts / Volumes | |

## Backup und Wiederherstellung

## Benutzerverwaltung

## Passwortverwaltung

Nur Verweis auf Vaultwarden -- **niemals** ein Passwort im Klartext.

## API-Keys

Nur Verweis auf `developer-kit/SECRETS.md`/Vaultwarden -- niemals der
Wert selbst.

## Reverse-Proxy- und TLS-Konfiguration

## Abhängigkeiten

## Healthcheck

## Updateprozess

## Wartungsaufgaben

## Troubleshooting

## Bekannte Einschränkungen

## Weiterführende Artikel

- ADRs, Sprintberichte, Architekturdokumentation
```

Wenn ein Feld nicht zutrifft (z. B. kein API-Key, kein separates
Datenverzeichnis), steht das explizit da ("Entfällt, weil …"), statt
den Abschnitt wegzulassen -- gleiche Regel wie beim Tutorial-Aufbau
oben.

---

## Dritte Vorlage: Integrations-Referenz (Kapitel 09)

Seit Sprint 026 (ADR-0065) hat jede Anbindung an einen externen Dienst
(Amazon Alexa, künftig z. B. Apple, Google, OpenAI, Anthropic,
Telegram, Signal, Matrix, GitHub, Spotify) eine eigene, vollständige
Anleitung nach diesem festen Aufbau -- Ziel des Integrationsrahmenwerks
ist, dass ein Dritter das Mnemosyneum installieren und anbinden kann,
**ohne** Entwicklerunterstützung. Deshalb ist diese Vorlage
ausführlicher als die beiden obigen: sie deckt nicht nur Bedienung ab,
sondern auch Kontoerstellung, Zugangsdaten und Netzwerkkonfiguration,
die eine reine "Wie bediene ich das"-Anleitung sonst nicht braucht.

Wie bei der Dienst-Referenz gilt: ein Feld, das für eine bestimmte
Integration nicht zutrifft, steht trotzdem da, mit "Entfällt, weil
…" statt einfach zu fehlen -- ein späterer Leser soll nie raten
müssen, ob ein Abschnitt vergessen oder bewusst leer gelassen wurde.

```markdown
# Titel der Integration

Ein bis zwei Sätze: Was verbindet sich hier womit, und wozu?

---

## Zweck

Welches konkrete Bedürfnis deckt diese Integration ab? Wofür würde
jemand sie einrichten wollen?

## Voraussetzungen

Was muss vorher vorhanden sein (Konten, Geräte, bereits eingerichtete
andere Dienste)?

## Kontoerstellung

Schritt für Schritt: wie legt man das benötigte Konto beim externen
Anbieter an, falls noch nicht vorhanden.

## Entwicklerkonto einrichten (falls erforderlich)

Manche Integrationen brauchen zusätzlich zum normalen Nutzerkonto ein
separates Entwicklerkonto (z. B. Amazon Developer, Apple Developer,
Google Cloud Console). Falls nicht nötig: "Entfällt, weil …".

## API-Schlüssel

Wo im externen Anbieter wird der Schlüssel erzeugt, wie heißt er dort,
und -- wichtig -- wo landet er in Mnemosyneum (nie der Wert selbst,
nur der Verweis auf `developer-kit/SECRETS.md`/Vaultwarden).

## OAuth-Konfiguration

Falls die Integration OAuth verwendet: welcher Autorisierungs-/
Token-Endpunkt, welche Scopes. Falls kein OAuth: "Entfällt, weil …".

## Redirect-URLs

Welche URL muss beim externen Anbieter als Redirect/Callback-Ziel
eingetragen werden, mit dem echten, aktuellen Hostnamen (siehe
`docs/architecture/URL_DNS_ARCHITECTURE.md`), nicht mit einem
Platzhalter.

## DNS-Anforderungen

Braucht die Integration einen eigenen mDNS-Hostnamen, eine öffentlich
erreichbare Adresse, oder reicht der bestehende Reverse Proxy?

## Erforderliche Umgebungsvariablen

Tabelle: Name der Variable, wofür sie steht, in welcher `.env`-Datei
sie eingetragen wird -- niemals der tatsächliche Wert.

## Docker-Konfiguration

Welche Compose-Datei, welcher Dienst/Container ist betroffen, welche
Änderung ist nötig (falls überhaupt ein Container beteiligt ist).

## Mnemosyneum-Konfiguration

Welche Mnemosyneum-eigene Konfigurationsdatei oder welcher `mnemo`-Befehl
ist zusätzlich nötig.

## Home-Assistant-Konfiguration (falls zutreffend)

Nur falls die Integration über Home Assistant läuft. Sonst "Entfällt,
weil …".

## Sicherheitsaspekte

Welche Vertrauensgrenze wird hier überschritten (z. B. Internetzugriff
auf einen sonst internen Dienst)? Welches Prinzip greift (geringste
Rechte, welches Konto hält welches Credential)?

## Erfolgskontrolle

Ein konkreter Test, an dem man erkennt: die Integration funktioniert
wirklich, nicht nur "sollte jetzt gehen".

## Typische Fehler

Bekannte Stolperfallen und was die jeweilige Fehlermeldung wirklich
bedeutet.

## Weiterführende offizielle Dokumentation

Links zur offiziellen Dokumentation des externen Anbieters.

## Weiterführende Artikel

- interne ADRs, Architekturdokumente, verwandte Wiki-Artikel
```

---

## Schreibregeln

- **Kurze Sätze.** Ein Gedanke pro Satz.
- **Keine unnötigen Fachbegriffe.** Wenn ein Fachbegriff nötig ist (z. B.
  "Container", "Repository"), wird er beim ersten Vorkommen im Artikel kurz
  erklärt oder auf das [Glossar](05-referenz/glossar.md) verwiesen.
- **Konkrete Beispiele statt Abstraktion.** Nicht "gib den Pfad der Quelle
  an", sondern "trage `docs/anleitungen/kaffeemaschine.md` als Pfad ein".
- **Hinweise und Warnungen** stehen als eigener, deutlich abgesetzter
  Absatz, beginnend mit **Hinweis:** bzw. **Achtung:**.
- **Kein Wissen vorausgesetzt**, das nicht entweder in den
  Voraussetzungen genannt oder verlinkt ist.
- Dieser Text richtet sich an dieselbe Zielgruppe wie
  [Erste Schritte](00-einstieg/erste-schritte.md) — nicht an Entwickler.
  Die Entwickler-Perspektive (das "Warum") steht im
  [Developer Kit](../../developer-kit/) und in den
  [ADRs](../DECISIONS.md), nicht hier.

---

## Sprache

Dieses Wiki ist auf Deutsch geschrieben, weil es sich an den Betreiber selbst und
an deutschsprachige, technisch interessierte Anwender ohne
IT-Hintergrund richtet — dieselbe Begründung, aus der auch `TODO.md` und
`ROADMAP.md` auf Deutsch geführt werden (siehe
`developer-kit/DOCUMENTATION.md`).

---

## Weiterführende Artikel

- [Wiki-Startseite](README.md) — Übersicht über alle Kapitel
- [Erste Schritte](00-einstieg/erste-schritte.md) — für wen dieses Wiki
  gedacht ist
