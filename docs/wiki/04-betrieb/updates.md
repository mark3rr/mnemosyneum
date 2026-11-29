# Updates

Wie das Mnemosyneum auf einem aktuellen Stand gehalten wird.

---

## Ziel

Nach diesem Artikel weißt du, wie ein Update abläuft und wie du danach
prüfst, ob alles noch funktioniert.

---

## Voraussetzungen

Zugang zum Server.

---

## Schritt-für-Schritt-Anleitung

1. **Wie Änderungen am Mnemosyneum überhaupt entstehen:** Es gibt keine
   automatischen Updates im Hintergrund. Änderungen entstehen in
   abgeschlossenen Arbeitsschritten ("Sprints", siehe
   [Projektübersicht](../00-einstieg/projektuebersicht.md)) und werden
   danach bewusst eingespielt.
2. **Den aktuellen Stand des Projekts holen:**
   ```
   cd /Mnemosyneum
   git pull
   ```
3. **Nachsehen, was sich inhaltlich geändert hat**, bevor du weitermachst:
   `docs/DECISIONS.md` (die neuesten Einträge unten) und `docs/TODO.md`
   zeigen, was zuletzt entschieden bzw. offen geblieben ist. Für dieses
   Wiki selbst: prüfen, ob neue Artikel hinzugekommen sind (siehe
   [README](../README.md)).
4. **Programm-Versionen:** Seit Sprint 031 (ADR-0071) sind **alle**
   Container auf einen festen Image-Digest gepinnt — `docker compose …
   pull` lädt daher von sich aus **nichts Neues** mehr. Das ist
   gewollt: eine neue Version einzuspielen ist immer eine bewusste
   Änderung der `image:`-Zeile in der jeweiligen Compose-Datei (mit
   Backup und Prüfung). Für Home Assistant gibt es dafür eine
   ausführliche Schritt-für-Schritt-Anleitung:
   [Home Assistant](../02-dienste/home-assistant.md), Abschnitt
   „Updateprozess". Nach der Änderung:
   ```
   docker compose -f <compose-datei> -p <projekt> up -d
   ```
5. **Zwei Stolperfallen beim manuellen Update (November 2026):**
   - **Kernel und Grafiktreiber:** Der NVIDIA-Treiber wird für jeden
     neuen Kernel neu gebaut -- das klappt nur, wenn die passenden
     Kernel-Header installiert sind. Seit ADR-0087 sorgt das Paket
     `linux-headers-amd64` dafür. Vor einem Neustart nach Kernel-Update
     prüfen: `dkms status` muss den neuen Kernel mit `installed` zeigen,
     sonst ist nach dem Neustart die Grafikkarte weg (KI nur noch auf dem
     Prozessor). Den Neustart selbst am besten mit
     `sudo scripts/reboot-with-check.sh` auslösen (ADR-0104): wartet, bis
     keine Wissens-Pipeline mehr läuft, startet neu und prüft danach
     automatisch Kernel, Grafikkarte, alle Programme, Zertifikate und
     Dashboard -- Ergebnis in `/var/log/mnemosyneum-post-reboot-check.md`.
     Nur die Prüfung (z. B. nach einem Stromausfall):
     `sudo scripts/post-reboot-check.sh`.
   - **Ollama nicht über 0.17.x hinaus aktualisieren**, solange der
     NVIDIA-Treiber älter als 550 ist: neuere Versionen laufen dann ohne
     Fehlermeldung nur auf dem Prozessor (ADR-0088). Kontrolle nach jedem
     Ollama-Update: `docker exec ollama ollama ps` muss bei qwen3 „100%
     GPU" zeigen.
6. **Betriebssystem-Sicherheitsupdates** laufen automatisch
   (`unattended-upgrades`). Ein vollständiges Debian-Point-Release
   (inkl. Boot-Loader/Kernel-nahe Pakete) ist dagegen eine geplante
   Wartungsaufgabe mit Konsolenzugang, kein Routine-Schritt — siehe
   `docs/TODO.md`.
7. **Prüfen, ob alles noch funktioniert**, siehe
   [Systemübersicht](../01-systemueberblick/systemuebersicht.md).

---

## Erfolgskontrolle

`docker ps` zeigt alle Programme (Stand November 2026: 19) mit Status
`Up` (`healthy`; Container ohne Gesundheitscheck zeigen nur `Up`), und die
Chat-Oberfläche sowie Home Assistant lassen sich wie gewohnt öffnen.

---

## Typische Fehler

- **Ein Programm startet nach dem Update nicht mehr:** in den
  Protokollen nachsehen (`docker logs <name>`, siehe
  [Docker](../01-systemueberblick/docker.md)) — bei unklarer
  Fehlermeldung lieber innehalten und nicht raten, sondern die
  Entwicklerdokumentation (`developer-kit/`) oder eine Entwicklerin/einen
  Entwickler hinzuziehen.
- **Nach `git pull` gibt es einen Konflikt / die Meldung "Änderungen
  würden überschrieben":** Es liegen lokale, nicht committete Änderungen
  vor. Nicht einfach überschreiben — zuerst `git status` prüfen und die
  eigenen Änderungen sichern (`git stash` oder committen), bevor
  weitergemacht wird.
- **Ein KI-Modell fehlt nach dem Update plötzlich:** Modelle werden nicht
  automatisch mit aktualisiert — bei Bedarf erneut laden (siehe
  [Ollama](../02-dienste/ollama.md)).

---

## Rückgängig machen

Zu einem vorherigen Software-Stand zurück: einen früheren Commit
auschecken (`git log`, dann `git checkout <commit>` — für
Entwickler-Details siehe `developer-kit/GIT.md`) und die
`docker compose ... pull && up -d`-Schritte erneut ausführen. Bei
Unsicherheit: nicht selbst experimentieren, sondern zuerst sichern (siehe
[Backups](backups.md)).

---

## Weiterführende Artikel

- [Systemübersicht](../01-systemueberblick/systemuebersicht.md)
- [Docker](../01-systemueberblick/docker.md)
- [Wiederherstellung](wiederherstellung.md) — falls ein Update
  schiefgeht
