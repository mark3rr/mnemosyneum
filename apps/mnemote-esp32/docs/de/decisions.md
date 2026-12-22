# Technische Entscheidungen

Dieses Dokument protokolliert wichtige technische Entscheidungen: was
entschieden wurde, warum, welche Alternativen betrachtet wurden und was
die Entscheidung für das Projekt bedeutet. Neue Einträge kommen nach oben.
Entscheidungen nicht stillschweigend rückgängig machen — stattdessen einen
neuen Eintrag mit Begründung hinzufügen.


## 2026-12-22 — WLAN-Updates: Abholen über /local/ von Home Assistant, zwei OTA-Bereiche

**Entscheidung:** Den einzelnen 1,5-MB-App-Bereich durch zwei 3-MB-OTA-
Bereiche ersetzen; das Panel holt neue Firmware selbst von
`<home-assistant>/local/mnemote/` (version.txt + mnemote.bin), mit
Rückfall durch den Bootloader.

**Warum:** Der Besitzer wollte Updates ohne Kabel, und der alte
App-Bereich war zu 98 % voll. Das Abholen von Home Assistant braucht kein
neues Geheimnis und keinen offenen Port am Panel (die HA-Adresse ist schon
eingerichtet); die Alternativen -- ein Upload-Endpunkt am Gerät (neues
Passwort, offener Port) oder ein eigener Update-Server -- bringen mehr
Angriffsfläche und Einrichtung.

**Folgen:** Für den Wechsel der Aufteilung war einmal USB nötig (nvs
behielt seinen Offset, die Einstellungen blieben). Veröffentlichen =
ins `www` von HA kopieren (`tools/ota-publish.sh`). Images sind nicht
signiert; wer HA-Konfiguration schreiben kann, ist ohnehin Admin.
Details: `ota.md`.

## 2026-12-22 — Optik: Mnemosyneum-Akzente auf reinem Schwarz

**Entscheidung:** Die Gestaltung des Mnemosyneum-Dashboards übernehmen
(Violett für Bedienbares, Cyan für Messwerte, weiße Schrift, abgerundete
Flächen, Titel mit Akzentbalken), Hintergrund und Flächen aber reines
Schwarz mit neutral grauen Rahmen.

**Warum:** Der Besitzer wollte das Panel im Mnemosyneum-Design. Ein
erster Versuch nutzte die Navy-Werte des Dashboards (`#060912`
Hintergrund, `#10192B` Flächen); auf dem Gerät erschienen sie als
kräftiges, helles Blau mit zu wenig Kontrast (per Fotos vom Besitzer
bestätigt). Das LCD hebt sehr dunkle Blauwerte viel stärker an als
erwartet, reines Schwarz bleibt schwarz. Schwarz mit grauen Rahmen gibt
den höchsten Kontrast und wirkt über die Akzente trotzdem nach Mnemosyneum.

**Alternativen:** ein noch dunkleres Navy (verworfen: jede Tönung wirkte
auf dem LCD blau); farbige Flächenfüllungen (verworfen: gleiches Problem,
unruhiger). Größere Schriften/Icons zurückgestellt: die App-Partition hat
nur noch ~2 % frei.

**Folge:** Auf diesem Display keine dunklen getönten Farben für große
Flächen; Schwarz verwenden und Farbe nur für kleine Akzente.

## 2026-08-13 — Media/TV-Fernbedienung: integrationsspezifische Blöcke, erkannt anhand von Entity-Attributen

**Entscheidung:** Der Media/TV-Detailbildschirm wurde als
Fernbedienungs-Layout neu gebaut (Power / D-Pad / Wiedergabe / Lautstärke
/ App-Buttons, jeweils eine Zeile) — vorher gab es eine einzige,
nicht umbrechende Zeile mit bis zu sechs 70px-Buttons, die sich
überlappten, sobald eine echte TV-Entity viele `supported_features`
gleichzeitig meldete. Zusätzlich zu diesem Layout-Fix kamen zwei
integrationsspezifische Steuerungsblöcke dazu, für Funktionen, die die
generische `media_player`-Domäne gar nicht kennt (D-Pad
hoch/runter/links/rechts/Auswahl, Home, Zurück, Menü, sowie das gezielte
Starten einer App wie Netflix per ID): einer für die `webostv`-Integration
(LG-webOS-TVs, über deren `webostv.button`/`webostv.command`
Custom-Services) und einer für die `androidtv`-Integration
(ADB-basiertes Android TV/Fire TV, über `androidtv.adb_command`). Welcher
Block für eine bestimmte Entity greift, wird beim Öffnen des Bildschirms
anhand von Attributen erkannt, die die jeweilige Integration
selbstständig auf ihren eigenen Entities setzt (`adb_response` bei
androidtv, `sound_output` bei webostv) — nicht aus der Entity-ID geraten
und nicht jedes Mal beim Nutzer nachgefragt.

**Warum:** Der Projektbesitzer hat sowohl einen LG-webOS-TV als auch
(später in derselben Sitzung hinzugekommen) einen Fire-TV-Stick als
separate `media_player`-Entities in derselben Home-Assistant-Instanz, und
wollte einen Steuerbildschirm im Stil einer "Echo-/Fire-TV-Fernbedienung"
mit D-Pad, Home, Zurück, Menü sowie direkten Netflix-/Prime-Video-Buttons
— nichts davon lässt sich über die Standard-`supported_features`-Bitmaske
von `media_player` ausdrücken, da es sich um integrationsspezifische
Custom-Services handelt.

**Betrachtete Alternativen:**
- **Ein generisches D-Pad über eine `remote.*`-Entity** — Home Assistants
  `remote`-Domäne (`remote.send_command`) wäre der "saubere",
  verallgemeinerte Weg, aber keine der tatsächlichen Entities des
  Projektbesitzers bietet eine `remote.*`-Entity; dafür jetzt schon zu
  bauen wäre spekulativ.
- **Bei jedem Öffnen einer TV-Entity nachfragen, welche Integration
  zutrifft** — würde funktionieren, aber die attributbasierte Erkennung
  ist kostenlos (kein zusätzlicher Request, kein zusätzlicher Tap) und
  wurde anhand des tatsächlichen `androidtv`/`webostv`-Quellcodes von
  home-assistant/core (`media_player.py`, `extra_state_attributes`)
  verifiziert statt geraten.
- **Feste Zuordnung Entity-ID → Integration in der Firmware
  hartkodieren** — aus demselben Grund verworfen wie die statische
  Entity-Liste ersetzt wurde (siehe unten): würde bei jeder Umbenennung
  oder neuen Entity ein erneutes Flashen erfordern.

**Konsequenz:** Dies ist bewusst auf die zwei Integrationen beschränkt,
die der Projektbesitzer tatsächlich nutzt — keine allgemeine
"Fernbedienungs-Abstraktionsschicht" für jede denkbare TV-Integration,
passend zur Projektpriorität "nicht für hypothetische Zukünfte bauen".
Eine TV-Entity auf einer anderen Integration (z. B. eine echte
`remote.*`-Entity, Roku, Kodi) zeigt einfach nur die generischen
Power-/Wiedergabe-/Lautstärke-/Quellen-Steuerelemente ohne D-Pad-Sektion,
bis jemand nach demselben Erkennungsmuster einen passenden Block
ergänzt. Die für Fire TV verwendeten Netflix-/Prime-Video-Paket-IDs
(`com.netflix.ninja`, `com.amazon.avod.thirdpartyclient`) sind bekannte,
stabile Android-Paketkennungen, keine von Home Assistant ausgelesenen
Werte — sollten sie sich je ändern, müssen nur diese zwei String-Literale
angepasst werden.

## 2026-08-13 — Entity-Erkennung: Home-Assistant-Template-API statt statischer Konfigurationsdatei

**Entscheidung:** Das Panel liefert keine hartcodierte Entity-Liste mehr
(der ursprüngliche `entity_config.c`-Ansatz, ein kleines,
mitkompiliertes Array von `light.*`/`scene.*`-Entity-IDs). Stattdessen
ruft jede Domänen-Kachel `ha_client_list_domain_entities()` auf, was
Home Assistants **Template-API** (`POST /api/template`) bittet, eine
kompakte `entity_id|name`-Liste für diese Domäne zu rendern, z. B.
`{% for s in (states.light | list)[:60] %}{{ s.entity_id }}|{{ s.name }}\n{% endfor %}`.
Jedes Licht/Switch/Szene/etc., das bereits in der eigenen
Home-Assistant-Instanz existiert, taucht automatisch auf — ohne
Firmware-Änderung und ohne erneutes Flashen, um ein Gerät hinzuzufügen
oder umzubenennen.

**Warum:** Ich habe explizit "alles steuerbar oder einsehbar" gefordert,
nachdem sich die kuratierte statische Liste in der Praxis als zu
einschränkend erwiesen hat — Version 1 wurde mit zwei
Platzhalter-`light.*`-Entities ausgeliefert, die in der echten
Home-Assistant-Instanz gar nicht existierten, sodass nichts
funktionierte, bis sie von Hand ersetzt wurden. Eine statische Liste
skaliert außerdem nicht auf die Anzahl der jetzt unterstützten Domänen
(Licht, Switch, Szene, Klima, Rollladen, Luftentfeuchter, Media Player,
Sensor, Wetter).

**Betrachtete Alternativen:**
- **`GET /api/states`** (der vollständige Zustands-Dump) — liefert jede
  Entity im gesamten System mit allen Attributen. Auf einem
  PSRAM-losen ESP32-C6 mit rund 200 KB freiem Heap ist es nicht sicher,
  eine Antwort zu halten und per `cJSON` zu parsen, die auf einer echten
  Home-Assistant-Installation zig bis hunderte KB groß sein kann. Die
  Template-API lässt Home Assistant serverseitig filtern und nur das
  Nötige zurückgeben.
- **Statische Liste beibehalten, nur leichter editierbar machen** — löst
  das eigentliche Problem nicht (ich müsste weiterhin meine eigenen
  Entity-IDs kennen und bei jeder Änderung Firmware editieren/neu
  flashen); verworfen, sobald "alles anzeigen" zur expliziten
  Anforderung wurde.

**Ein echter Bug auf dem Weg dahin:** Das erste Template versuchte
`states.light[:60]` direkt — `states.<domain>` in Home Assistant ist ein
Proxy-Objekt, keine reine Liste, und unterstützt kein
Python-Slice-Syntax; jede Abfrage scheiterte mit HTTP 400. Behoben durch
vorherige Umwandlung in eine echte Liste: `(states.light | list)[:60]`.
Dokumentiert in `docs/de/troubleshooting.md`, da es sich um eine nicht
offensichtliche Home-Assistant-Jinja-Eigenheit handelt, nicht um einen
ESP32-seitigen Fehler.

**Konsequenz:**
- Ein zusätzlicher HTTP-Roundtrip pro Kachel-Besuch (Discovery, dann wie
  bisher Zustand pro Entity) — akzeptabel, da das Panel ohnehin per
  Timer pollt, nicht per Live-Subscription abonniert (siehe die
  REST-vs.-WebSocket-Entscheidung unten).
- `entity_config.c`/`.h` wurden gelöscht; es gibt keine
  Compile-Zeit-Entity-Liste mehr. Falls eine künftige Version die
  Anzeige *einschränken* muss (z. B. bei einer großen Installation, wo
  jeden Sensor anzuzeigen zu viel wäre), wäre das eher eine
  Home-Assistant-seitige Angelegenheit (z. B. Bereiche/Labels) als eine
  firmwareseitige Filterliste.

## 2026-08-13 — Navigation: wischbare Tileview statt scrollendem Button-Menü

**Entscheidung:** Der Home-Screen und alle Domänen-Screens (Licht,
Switch, Szenen, Klima, Rollladen, Luftentfeuchter, Media/TV, Sensoren,
Mehr) sind Kacheln in einer einzigen horizontalen `lv_tileview`, per
Wischen nach links/rechts navigierbar — analog zur offiziellen
Waveshare-Factory-Demo — statt der ursprünglich gebauten, vertikal
scrollenden Liste von Menü-Buttons auf Home.

**Warum:** Direktes Nutzerfeedback nach der ersten Version: Eine
scrollende Button-Liste fühlte sich für ein kleines 172×320-Touch-Panel
wie das falsche Interaktionsmodell an und passte nicht zur
wisch-basierten Navigation, die bereits aus der eigenen
Factory-Test-Firmware des Herstellers bekannt war.

**Ein echter Bug auf dem Weg dahin:** Das Befüllen einer Kachel (Abruf
von Entities aus Home Assistant) direkt innerhalb des
`LV_EVENT_VALUE_CHANGED`-Handlers der Tileview blockierte den
LVGL-Task für die Dauer des HTTP-Aufrufs, wodurch sich Wischen
"eingefroren" anfühlte, sobald Home Assistant langsam antwortete.
Behoben, indem der eigentliche Abruf auf den nächsten
`ui_tick()`-Zyklus verschoben wird (siehe `tile_refresh_pending` in
`ui.c`): Die Wischgeste selbst ist jetzt immer sofort abgeschlossen und
zeigt einen "Loading..."-Platzhalter, der bis zu ~1 Sekunde später
außerhalb des Touch-Event-Pfads ersetzt wird.

**Konsequenz:** `ui.c` besitzt ein einziges `lv_tileview`-Objekt als
einzigen LVGL-"Screen" der App; domänenspezifischer Inhalt lebt in
Containern innerhalb der jeweiligen Kachel statt in per
`lv_scr_load()` erzeugten/zerstörten Screens. Die einzige Ausnahme ist
der Media/TV-Detailscreen pro Entity, der weiterhin ein temporäres
`lv_scr_load()`-Overlay nutzt, da es sich um eine echte zweite
Navigationsebene handelt, nicht um eine weitere Top-Level-Kachel.

## 2026-08-13 — Framework: ESP-IDF + LVGL, nicht Arduino

**Entscheidung:** ESP-IDF (v5.5.5) mit LVGL direkt verwenden, nicht das
Arduino-Framework bzw. PlatformIO-Arduino.

**Warum:** Ich möchte bewusst ESP-IDF als primäres Framework nutzen.
ESP-IDF erlaubt direkten Zugriff auf die Peripherie des ESP32-C6 (I2C,
SPI, ADC, USB-Serial-JTAG) ohne Arduino-Kompatibilitätsschicht und ist
Espressifs aktiv gepflegtes natives SDK. Waveshare liefert für dieses
Board offizielle ESP-IDF-Beispiele, auf denen direkt aufgebaut wird.

**Betrachtete Alternativen:**
- Arduino/PlatformIO — schnelleres Prototyping, führt aber eine
  Abstraktionsschicht ein, die bewusst vermieden werden soll; die
  offiziellen Arduino-Demos sind für dieses Board zudem sekundär
  gegenüber den ESP-IDF-Demos.
- ESPHome — würde das Gerät zu einem YAML-konfigurierten ESPHome-Node
  machen. Verworfen: Die native ESPHome-API ist dafür gedacht, eigene
  Entities des Geräts an Home Assistant zu *exponieren*, nicht dafür, eine
  eigene Multi-Entity-Touch-UI zu bauen, die *bestehende* HA-Entities
  steuert. Widerspricht außerdem der Vorgabe "kein großes Framework".

**Konsequenz:** Der gesamte Firmware-Code liegt unter
`firmware/touch-controller` als Standard-ESP-IDF-Projekt
(`idf.py build/flash/monitor`).

## 2026-08-13 — Home-Assistant-Kommunikation: REST-API (Polling), nicht WebSocket oder MQTT

**Entscheidung:** Kommunikation mit Home Assistant über die **REST-API**
(`GET /api/states`, `POST /api/services/<domain>/<service>`) mit einem
Long-Lived Access Token, gesendet als `Authorization: Bearer <token>`.
Das Panel fragt die kleine Menge konfigurierter Entities in einem
Zeitintervall ab (und zusätzlich sofort nach einer nutzerausgelösten
Aktion, für schnelles UI-Feedback) statt eine dauerhafte Verbindung offen
zu halten.

**Warum:** Die Prioritäten dieses Projekts sind Funktion → Einfachheit →
Stabilität, in dieser Reihenfolge. Die REST-API benötigt nur einen
einfachen HTTPS-Request mit einem Header — mit `esp_http_client` und
`cJSON` unter ESP-IDF unkompliziert umzusetzen, leicht nachvollziehbar und
leicht robust zu machen (Timeout + Retry pro Request, keine
Zustandsmaschine für eine dauerhafte Verbindung).

**Betrachtete Alternativen:**
- **WebSocket-API** — ist der von Home Assistant empfohlene Ansatz für
  Echtzeit-Clients (Push-basierte `state_changed`-Events statt Polling)
  und wird vom offiziellen Frontend verwendet. Erfordert aber: einen
  `auth_required` → `auth` → `auth_ok`-Handshake, eine dauerhafte
  TLS-Verbindung, deren Abbruch erkannt und die neu aufgebaut werden muss,
  sowie JSON-Nachrichten, die über eine fortlaufende `id` korreliert
  werden (ähnlich JSON-RPC). Das ist für ein Panel-v1 mit kleiner,
  fester Entity-Menge spürbar mehr Embedded-Komplexität und mehr
  potenzielle Fehlerquellen. Bleibt als dokumentierte Option für später,
  falls sofortige geräteübergreifende Synchronisation wichtig wird.
- **MQTT** — würde einen laufenden MQTT-Broker als zusätzliche
  Infrastruktur voraussetzen. Ich möchte MQTT nur einsetzen, wenn es
  einen konkreten Vorteil bietet; da die REST-API für Version 1 ausreicht,
  wird MQTT nicht verwendet.
- **ESPHome native API** — siehe Framework-Entscheidung oben; nicht
  geeignet, um bestehende, beliebige HA-Entities zu steuern.

**Konsequenz:**
- Für die angezeigten Entities wird ein kurzes Poll-Intervall (wenige
  Sekunden) verwendet; dadurch kann der auf dem Panel angezeigte Zustand
  bis zu ein Poll-Intervall hinter der Realität liegen, wenn er anderswo
  geändert wurde (z. B. über die HA-App). Für ein Wandpanel akzeptabel;
  dokumentiert in `troubleshooting.md`.
- Das Long-Lived Access Token wird zur Laufzeit eingerichtet (nie in Git
  committet) — siehe `hardware.md`/`installation.md` für die Eingabe.
- Falls später echtes Echtzeit-Push benötigt wird, kann die WebSocket-API
  ergänzt werden, ohne die Gesamtarchitektur zu ändern (Home Assistant
  bleibt in jedem Fall die zentrale Instanz).

## 2026-08-13 — Projektstruktur

**Entscheidung:** Flache Struktur: `firmware/touch-controller/` (ein
ESP-IDF-Projekt), `docs/de/`, `docs/en/`, `hardware/`
(Schaltpläne/Notizen), sowie im Root `CLAUDE.md`, `PROJECT.md`,
`CHANGELOG.md`, zwei READMEs.

**Warum:** Dies ist ein Ein-Board-, Ein-Firmware-Hobbyprojekt — kein
Bedarf für ein Multi-Package-Repo, Monorepo-Tooling oder verschachtelte
App-Verzeichnisse. Firmware in einem Verzeichnis zu halten vermeidet
unnötige Indirektion für ein Projekt dieser Größe.

**Betrachtete Alternativen:** Getrennte Repos für Firmware und
Dokumentation (verworfen — unnötige Aufteilung für diese Projektgröße);
tief verschachtelte `src/`, `lib/`, `modules/`-Ebenen innerhalb der
Firmware (verworfen, bis der tatsächliche Codeumfang das rechtfertigt —
ESP-IDFs eigene `main/` + `components/`-Konvention reicht vorerst).

**Konsequenz:** Falls das Projekt später mehrere Boards/Firmware-Varianten
benötigt, wird dies neu bewertet — nicht vorher.
