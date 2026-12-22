# Fehlerbehebung

## `idf.py: command not found`

Die ESP-IDF-Umgebung gilt pro Shell und bleibt nicht erhalten. Vor der
Nutzung von `idf.py` im aktuellen Terminal
`. $HOME/esp/esp-idf/export.sh` ausführen (direkt, nicht über eine Pipe —
siehe unten).

## `export.sh` über eine Pipe ausführen setzt keine Umgebungsvariablen

`source ~/esp/esp-idf/export.sh | tail -50` sieht nach Erfolg aus (gibt
"Done!" aus), aber `idf.py` wird danach trotzdem nicht gefunden. Eine
Pipe führt die linke Seite in einer Subshell aus, wodurch alle dort
exportierten Variablen (`PATH`, `IDF_PATH`, ...) beim Beenden der Subshell
verloren gehen. Immer `source .../export.sh` direkt ausführen; falls das
Log aufgezeichnet werden soll: `source .../export.sh > /tmp/idf_export.log 2>&1`.

## Board wird nicht gefunden / falscher serieller Port

Der ESP32-C6 meldet sich über die native USB-Serial-JTAG-Schnittstelle
als `/dev/cu.usbmodemXXXX` unter macOS — kein externer Treiber nötig. Die
genaue Nummer kann sich bei USB-Neuverbindung/Neustart/Kabelwechsel
ändern. Vor dem Flashen `ls /dev/cu.usbmodem*` ausführen, statt einen Port
fest einzutragen. Falls nichts erscheint: prüfen, ob das USB-C-Kabel ein
Datenkabel ist (kein reines Ladekabel), und
`system_profiler SPUSBDataType | grep -A5 JTAG` auf einen Eintrag mit
Vendor-ID `0x303a` (Espressif) prüfen.

## Home Assistant zeigt OFFLINE, obwohl WLAN verbunden ist

Der Reihe nach prüfen:
1. Ist die Basis-URL aus dem WLAN erreichbar, in dem das Panel hängt
   (`http://<host>:8123` — im Browser im selben WLAN testen)?
   `homeassistant.local`-mDNS-Namen lassen sich von Embedded-Geräten aus
   manchmal nicht auflösen — bei Unzuverlässigkeit lieber eine feste
   IP-Adresse verwenden.
2. Ist das Long-Lived Access Token noch gültig (nicht widerrufen/neu
   erzeugt)?
3. Ist die entity_id exakt wie in Home Assistant geschrieben
   (Groß-/Kleinschreibung beachten, vollständig `domain.object_id`)?

## Ein Media-Player-Button tut nichts

Home-Assistant-Integrationen unterscheiden sich darin, welche Services
sie für eine bestimmte `media_player`-Entity implementieren. Vor der
Annahme, ein fehlender Button sei ein Firmware-Fehler, das
`supported_features`-Attribut der Entity unter Entwicklerwerkzeuge →
Zustände prüfen — siehe `home-assistant.md`.

## Media/TV-Steuerungsbuttons haben sich überlappt

Aufgetreten, sobald eine echte TV-Entity mit vielen gleichzeitig
gesetzten `supported_features`-Bits zum Testen verfügbar war (vorher gab
es nur Platzhalter-Entities). Das ursprüngliche Layout packte bis zu
sechs fest 70px breite Buttons (Power an, Power aus, Zurück, Pause, Play,
Weiter) in eine einzige, nicht umbrechende Flex-Zeile — mehr, als in die
172px Bildschirmbreite passt, wodurch sie sich statt einfach abgeschnitten
zu werden übereinander legten. Behoben durch ein Fernbedienungs-Layout
(eine Zeile pro Funktionsgruppe: Power / D-Pad / Wiedergabe / Lautstärke
/ Apps) mit 44px-Buttons (3 pro Zeile passen bequem) sowie einem
einzelnen Power- bzw. Play-Pause-Button pro Zeile, der Icon und
Ziel-Service abhängig vom *aktuellen* Zustand der Entity umschaltet,
statt separater, immer sichtbarer An/Aus- bzw. Play/Pause-Buttons. Siehe
`docs/de/decisions.md` "Media/TV-Fernbedienung".

## D-Pad-/Home-/Zurück-/Menü-Buttons erscheinen nicht (oder tun nichts) bei einer TV-Entity

Die generische `media_player`-Domäne kennt kein D-Pad-Konzept — diese
Buttons erscheinen nur, wenn die Firmware anhand der eigenen Attribute
der Entity eine unterstützte Integration erkennt (`adb_response`
vorhanden → Android TV/Fire TV über `androidtv.adb_command`;
`sound_output` vorhanden → LG webOS über
`webostv.button`/`webostv.command`). Ist keines der beiden Attribute
vorhanden, gehört die Entity zu keiner der beiden aktuell unterstützten
Integrationen, und es werden nur die generischen
Power-/Wiedergabe-/Lautstärke-/Quellen-Steuerelemente angezeigt. Die
Attribute der Entity unter Entwicklerwerkzeuge → Zustände prüfen, um zu
sehen, welches zutrifft. Siehe `docs/de/decisions.md`
"Media/TV-Fernbedienung" dafür, warum das anhand von Attributen erkannt
statt vom Nutzer konfiguriert wird.

## Fire TV: Einschalten, Lautstärke und Mute funktionieren nicht

Drei unterschiedliche Ursachen, gefunden beim Live-Test mit einer echten
Fire-TV-Stick-Entity:

- **Lautstärke funktioniert überhaupt nicht**: Im Quellcode von
  home-assistant/core (`androidtv`, `media_player.py`) bestätigt —
  `FireTVDevice` (im Gegensatz zu `AndroidTVDevice`) implementiert gar
  keine Lautstärkesteuerung. Ein ADB-Tastendruck-Fallback
  (`androidtv.adb_command` mit `VOLUME_UP`/`VOLUME_DOWN`/`MUTE`) wird
  genutzt, hat aber oft trotzdem keine hörbare Wirkung, da Fire-TV-Sticks
  die Hardware-Lautstärke meist per HDMI-CEC an den Fernseher
  weiterleiten, statt sie selbst in Fire OS zu verarbeiten.
- **Einschalten geht nicht (Ausschalten schon)**: `androidtv.adb_command`
  braucht eine bereits erreichbare ADB-Verbindung übers Netzwerk.
  `turn_off` sendet seinen Befehl, während das Gerät noch wach und
  erreichbar ist; bis man "an" drückt, hat ein schlafender Fire-TV-Stick
  seine ADB-Verbindung meist schon getrennt — dann gibt es nichts mehr,
  an das der Weckbefehl gesendet werden könnte. Eine bekannte
  Einschränkung ADB-basierter Steuerung, nicht spezifisch für dieses
  Panel.
- **Hier verwendeter Fix**: Falls in derselben Home-Assistant-Instanz
  eine gekoppelte LG-webOS-TV-Entity existiert (erkannt nach demselben
  Muster wie die D-Pad-Variante, siehe unten), werden Power und
  Lautstärke auf dem Fire-TV-Bildschirm an *diese* Entity statt an die
  Fire-TV-eigene gesendet — analog dazu, wie bei einer echten
  Fire-TV-Fernbedienung Power/Lautstärke per HDMI-CEC direkt an den
  Fernseher gehen, während D-Pad/Apps zum Streaming-Stick gehen. Siehe
  `docs/de/decisions.md` "Media/TV-Fernbedienung".

## Mute-Button hat nichts getan

`media_player.volume_mute` funktioniert anders als `volume_up`/
`volume_down` — Home Assistant verlangt zwingend ein
`is_volume_muted`-Feld (boolesch) im Service-Aufruf und lehnt den Aufruf
ohne dieses Feld stillschweigend ab. Die erste Implementierung hat nur
`entity_id` gesendet, wodurch jeder Mute-Tastendruck fehlschlug. Behoben,
indem das aktuelle `is_volume_muted`-Attribut der Entity gelesen und
dessen Umkehrung gesendet wird.

## Absturz in LVGL (`lv_obj_set_x` / `lv_obj_get_local_style_prop`, Load Access Fault, MTVAL nahe 0x20)

Aufgetreten beim ersten UI-Bringup, wenige hundert ms nach dem Boot
(zeitlich direkt beim Start des WLAN-Setup-Modus, der aber nicht die
Ursache war). Ursache: Der interne Speicherpool von LVGL
(`CONFIG_LV_MEM_SIZE_KILOBYTES`, mit 48 aus der offiziellen Demo
übernommen) war für die dortige, viel einfachere UI dimensioniert.
Unser Home-Screen (Statuszeile + 2×2-Kachel-Raster + Labels) kam nah an
dieses Limit; sobald LVGL nicht mehr allozieren konnte, beschädigten
spätere Heap-Operationen die internen Metadaten des Allocators
(`lv_tlsf`), was kurz danach zu einem Null-Pointer-artigen Absturz bei
einem eigentlich unbeteiligten Objekt führte.

Fix: `CONFIG_LV_MEM_SIZE_KILOBYTES` in `sdkconfig.defaults` auf 128 erhöht
und den Stack des LVGL-Port-Tasks in `app_main.c` von 8 KB auf 10 KB
angehoben (entspricht dem Wert der offiziellen Demo). Falls die
UI-Komplexität weiter wächst und dies erneut auftritt: Poolgröße weiter
erhöhen statt die UI künstlich zu verkleinern — bei 512 KB SRAM insgesamt
ist reichlich Spielraum vorhanden.

## WLAN-Setup-Seite: Passwort/SSID nach dem Absenden unbemerkt falsch

Symptom: Das Gerät verbindet sich mit `Mnemote-Setup`, das Formular wird
erfolgreich abgesendet ("Saved. Restarting..."), aber das Gerät fällt
wieder in den Setup-Modus zurück mit `Wi-Fi disconnected, reason code
201` (SSID nicht gefunden) oder `reason code 15` (4-Way-Handshake-
Timeout, d. h. falsches Passwort) — obwohl die eingegebenen Werte
korrekt aussahen.

In diesem Projekt gefundene Ursache: `application/x-www-form-urlencoded`-
Formularübermittlungen kodieren Leerzeichen (`+`) und Sonderzeichen
(`%XX`) prozentual — ein Passwort mit `!` wird als `%21` gesendet, ein
Netzwerkname mit Leerzeichen mit `+`. Der Formular-Handler der Firmware
dekodierte das nicht und speicherte den wörtlichen, noch kodierten Text
als "Passwort"/"SSID", was offensichtlich nicht zum echten Netzwerk
passt. Behoben durch `url_decode()` in `wifi_provisioning.c` (`+` →
Leerzeichen, `%XX` → Byte), angewendet auf jedes Feld.

Zusätzlich auf Groß-/Kleinschreibung prüfen: WLAN-SSIDs sind
groß-/kleinschreibungsempfindlich (`Waldkauz` ≠ `waldkauz`) — die genaue
Schreibweise aus den WLAN-Einstellungen des Handys ablesen, nicht aus dem
Gedächtnis eintippen. Die Setup-Seite zeigt das Passwort absichtlich im
Klartext (nicht maskiert) und deaktiviert Autokorrektur/Auto-
Großschreibung bei jedem Feld — genau damit das, was man sieht, auch das
ist, was gesendet wird.

## Setup-Seite: HTTP 405 "Method not allowed" für `/save`

Einmal im Server-Log aufgetreten (`Method '1' not allowed for URI
'/save'` — Methode `1` = GET in ESP-IDFs http_parser-Enum). Wahrscheinliche
Ursache: Ein automatischer Captive-Portal-Erkennungs-Browser des Handys
(iOS Captive Network Assistant / Android-Äquivalent) hat die Seite auf
eine Weise geprüft, die das Formular nicht sauber per POST absendet.
Falls das auftritt: Nach Verbindung mit `Mnemote-Setup` manuell einen
normalen Browser-Tab zu `http://192.168.4.1` öffnen statt sich auf einen
automatisch aufpoppenden Captive-Portal-Dialog zu verlassen, und das
Formular von dort absenden.

## Setup-Seite: Gerät stürzt ab (Guru Meditation, Stack Protection Fault) direkt nach dem Absenden

Zwei verschiedene Stack-Overflow-Bugs traten in diesem Projekt auf, beide
mit derselben zugrunde liegenden Ursache: ein Puffer, groß genug für ein
echtes, langes Home-Assistant-Token (oder ein echtes,
nicht-Platzhalter-WLAN-Passwort), der als lokale (Stack-)Variable in
einer Funktion deklariert war, die auf einem Task mit kleinem
Standard-Stack läuft:

1. `setup_page_post_handler()` (`wifi_provisioning.c`) — läuft auf dem
   httpd-Worker-Task. Ein 2-KB-`char body[2048]` plus ein ca.
   740-Byte-`device_config_t` auf dem Stack dieses Tasks überliefen ihn
   beim ersten echten, vollständigen Token (Platzhalter-/Kurztestwerte
   lösten es nie aus). Behoben, indem beide auf den Heap verlagert
   wurden (`malloc`/`free`), plus Erhöhung der `stack_size` des
   httpd-Tasks auf 8192 als zusätzliche Sicherheitsmarge.
2. `ha_client_get_state()` / `ha_client_call_service()` (`ha_client.c`)
   — ein 4-KB-`char response[HTTP_RESPONSE_BUFFER_SIZE]`-Stack-Puffer,
   auf dem LVGL-Task (10 KB Stack) unproblematisch, aber nicht auf dem
   main-/`app_main`-Task (deutlich kleinerer Standard-Stack), der
   tatsächlich `ui_tick()` → Kachel-Befüllung ausführt. Auf dieselbe Art
   behoben: auf den Heap verlagert, plus
   `CONFIG_ESP_MAIN_TASK_STACK_SIZE=8192` in `sdkconfig.defaults` als
   Sicherheitsmarge.

Allgemeine Lehre für diese Codebasis: Jeder Puffer, der für "die größte
realistische Eingabe" dimensioniert ist (Token, lange Entity-IDs,
HTTP-Antwortkörper), sollte auf dem Heap statt als lokales Array liegen —
außer man hat gezielt die Stack-Größe jedes Tasks geprüft, der die
Funktion aufrufen könnte. Dieses Projekt hat mindestens drei
unterschiedliche Task-Stack-Größen im Einsatz (LVGL ~10 KB, main/
app_main 8 KB nach obigem Fix, httpd-Worker 8 KB nach obigem Fix), und
eine Funktion weiß nicht, auf welchem sie gerade läuft.

## Home Assistant liefert HTTP 400 bei der Entity-Erkennung (`Template query for domain 'X' failed`)

Das zur Entity-Erkennung pro Domäne verwendete Template
(`ha_client_list_domain_entities()`) hat ursprünglich Home Assistants
`states.<domain>`-Objekt direkt geslict: `states.light[:60]`. Dieses
Objekt ist ein Proxy, keine reine Python-Liste, und unterstützt kein
Slice-Syntax — das Rendern des Templates wirft einen Fehler, den Home
Assistant als HTTP 400 meldet (ohne genauere Angabe). Jede
Domänen-Abfrage scheiterte identisch. Behoben durch vorherige Umwandlung
in eine echte Liste: `(states.light | list)[:60]`.

Falls das mit einem anderen Template erneut auftritt, gilt dieselbe
Lehre: Home-Assistant-Template-Fehler zeigen sich über die REST-API nur
als 400 ohne Details — die genaue Template-Syntax gegen ein
funktionierendes Beispiel unter Entwicklerwerkzeuge → Template in der
Home-Assistant-Oberfläche selbst prüfen, die die tatsächliche
Jinja-Fehlermeldung anzeigt.

## Manche Entities liefern immer 404 (lange Entity-IDs)

`ha_entity_ref_t.entity_id` war ursprünglich auf 48 Zeichen dimensioniert,
was längere, real vorkommende Entity-IDs bestimmter Integrationen
stillschweigend abschnitt (beobachtet bei einer Anker-Solarbank-
Integration mit Namen wie
`switch.werkstatt_solarbank_2_e1600_pro_erlaube_entladung`, deutlich über
48 Zeichen). Der abgeschnittene String passt zu keiner echten Entity,
daher liefert jede folgende Zustandsabfrage 404. `HA_ENTITY_ID_MAX_LEN`
in `ha_client.h` auf 96 erhöht (und die URL-Puffer in `ha_client.c`
passend auf 256). Falls das mit einer noch längeren Entity-ID einer
anderen Integration erneut auftritt: Wert weiter erhöhen, statt 96 als
feste Obergrenze anzunehmen.

## Wetter-Widget (oder alles andere auf dem Home-Tile) stürzt direkt beim Boot ab

`ha_client_*`-Funktionen dürfen nicht aufgerufen werden, bevor
`ha_client_init()` gelaufen ist. `populate_home_tile()` läuft einmalig
während `ui_init()`, was *vor* der WLAN-/Home-Assistant-Einrichtung in
`app_main.c` passiert — ein `ha_client_*`-Aufruf von dort verwendet eine
leere `base_url`, was eine fehlerhafte URL erzeugt (`/api/template` statt
`http://host:8123/api/template`), `esp_http_client_init()` NULL
zurückgeben lässt und beim nächsten Aufruf auf diesem NULL-Handle
abstürzt. Das ist inzwischen in `ha_client.c` abgesichert
(`is_configured()` gibt false zurück / ein früher No-op-Return statt mit
leerer `base_url` fortzufahren), aber der eigentliche Fix bleibt: Keine
`ha_client_*`-Funktionen aus Code aufrufen, der während `ui_init()`
läuft — nur aus `ui_tick()` oder später, sobald die Hauptschleife (und
damit WLAN-/HA-Einrichtung) tatsächlich gelaufen ist.

## Wischen zwischen Kacheln fühlt sich hängend/träge an

Wenn die `populate_*`-Funktion einer Kachel ihre(n) Home-Assistant-
HTTP-Aufruf(e) direkt innerhalb des Wisch-/Gesten-Event-Handlers der
Tileview macht, wird der LVGL-Task für die Dauer dieses Aufrufs blockiert
— im schlimmsten Fall das volle `HTTP_TIMEOUT_MS`, falls Home Assistant
langsam oder nicht erreichbar ist, was sich exakt so anfühlt, als hätte
der Touchscreen aufgehört zu reagieren. Behoben, indem der eigentliche
Abruf auf den nächsten `ui_tick()`-Zyklus verschoben wird
(`tile_refresh_pending` in `ui.c`): Das Wischen selbst ist immer sofort
abgeschlossen und zeigt "Loading...", bis der nächste Tick (≤1s später)
es durch echte Daten ersetzt. Bei einer neuen, gestengesteuerten Aktion,
die mit Home Assistant spricht, dasselbe Muster verwenden statt
`ha_client_*` synchron innerhalb eines LVGL-Event-Callbacks aufzurufen.

## Kachel-Pruning (oder jeder Screen-Wechsel) lässt das Gerät abstürzen (Guru Meditation, Load Access Fault in LVGL-Layout-Code)

Wird der aktuell *aktive* Screen gelöscht (`lv_obj_del()` auf das Objekt,
auf das `lv_scr_act()` gerade zeigt), bevor sein Ersatz geladen wird,
bleibt LVGLs interner Zeiger auf den aktiven Screen bis zum nächsten
`lv_scr_load()` hängen — und alles, was dazwischen berührt wird (selbst
nur das Konstruieren des neuen Screens), kann mit einem
Null-/Garbage-Objekt-Zugriff tief in LVGLs Layout-Code abstürzen
(`lv_obj_set_x` / `lv_obj_get_local_style_prop`). Das traf die
Tileview-Rebuild-Funktion in `ui.c` (genutzt zum Ausblenden leerer
Domänen-Kacheln): Sie löschte die alte Tileview, baute die neue, *dann*
lud sie sie. Behoben durch Umordnen: neuen Screen bauen,
`lv_scr_load()` aufrufen, *dann* den alten löschen. Generelle Regel:
nie ein Screen-Objekt löschen, ohne vorher einen anderen Screen als
aktiv geladen zu haben.

## Umlauf-/Rand-Wisch-Gesten bewirken nichts auf einer Tileview

`LV_EVENT_GESTURE` feuert nicht für einen Wisch, den ein scrollbares
Widget (wie `lv_tileview`) bereits als eigenes Scrollen verarbeitet —
es feuert nur für Gesten auf Objekten, die den Drag *nicht* selbst als
Scroll behandeln. Ein Versuch, das Wischen über die letzte Kachel hinaus
zurück zu Home per `LV_EVENT_GESTURE` auf der Tileview abzufangen, tat
still gar nichts. Behoben durch Nutzung von Tileviews eigenem, bereits
funktionierendem Snap-Mechanismus: eine unsichtbare Extra-Kachel direkt
nach der letzten echten Kachel leitet beim Landen sofort
(`LV_ANIM_OFF`) über ein normales `LV_EVENT_VALUE_CHANGED` (das beim
Kachel-zu-Kachel-Snap zuverlässig feuert) zu Home um — siehe
`wrap_sentinel_tile` in `ui.c`.

## Deutsche Umlaute (ä/ö/ü/ß) werden als leere Kästchen dargestellt

LVGLs eingebaute Montserrat-Schriften enthalten nur Basic Latin plus
eine kleine Zahl einzeln hinzugefügter Extra-Glyphen (z. B. das
Gradzeichen, für Temperaturen genutzt) — nicht den breiteren
Latin-1-Supplement-Block, der akzentuierte lateinische Zeichen abdeckt.
Text aus Home Assistant (Entity-Friendly-Names) mit Umlauten wurde als
fehlende Glyphen-Kästchen dargestellt. Pragmatisch behoben durch
Transliteration in die gängige deutsche ASCII-Schreibweise (ä→ae, ö→oe,
ü→ue, ß→ss) in `ha_client.c` (`transliterate_german_umlauts()`), statt
eine eigene LVGL-Schrift mit vollständiger Latin-1-Abdeckung zu bauen,
was für dieses v1-UI zu viel wäre. Falls später andere akzentuierte
Zeichen relevant werden (z. B. Französisch, Spanisch), entweder diese
Funktion erweitern oder in eine eigene Schriftart investieren.

## Ein Wert wird mit einem wörtlichen "None" angehängt dargestellt (z. B. "45.2None")

Ein Jinja-Ausdruck wie `{{ s.attributes.unit_of_measurement }}` rendert
den wörtlichen Text `None`, wenn dieses Attribut bei einer Entity fehlt
— manche Sensoren (auch wenn sie zu einem device_class-Filter passen)
melden keine Einheit. Optionale Attribute in firmwareseitig genutzten
Home-Assistant-Templates immer mit `| default('')` absichern, z. B.
`{{ s.attributes.unit_of_measurement | default('') }}`.

## Temp/Humidity-Kachel zeigt fachfremde Ausrüstungs-Sensoren (z. B. Wechselrichter-Daten)

Das Filtern von `sensor.*` nach `device_class: temperature` (oder
`humidity`) erfasst *jeden* passenden Sensor, einschließlich Ausrüstung,
die ihre eigene interne Temperatur meldet — Solar-Wechselrichter und
Batterien sind gängige Beispiele. Home Assistant hat keine device_class,
die "Raumklima" von "Ausrüstungs-Telemetrie" unterscheidet. Pragmatisch
mit einer Schlüsselwort-Ausschlussliste für Entity-IDs in `ha_client.c`
umgangen (`CLIMATE_SENSOR_EXCLUDE_KEYWORDS`) — keine generalisierbare
Lösung, adressiert aber direkt das im Live-Test gefundene Rauschen.
Falls erneut fachfremde Ausrüstung auftaucht, deren Schlüsselwort zu
dieser Liste hinzufügen.

## Generelles Vorgehen, wenn etwas nicht funktioniert

1. Die tatsächliche Fehler-/Log-Ausgabe lesen, nicht raten.
2. Offizielle ESP-IDF-/Waveshare-/Home-Assistant-Dokumentation zum
   konkreten Symptom prüfen.
3. Offiziellen Waveshare-Beispielcode prüfen, wie dort gelöst wurde.
4. Falls weiterhin ungelöst, hier mit genauem Symptom und
   Lösungsversuchen dokumentieren, auch wenn ungelöst — ein
   dokumentiertes "bekanntes Problem" ist nützlicher als ein still
   wiederholter, gescheiterter Versuch.

## Dunkler Hintergrund erscheint kräftig blau

Ein sehr dunkles Navy (z. B. `#060912`), das am Monitor fast schwarz
wirkt, erscheint auf diesem LCD als helles, kräftiges Blau. Ursache: wie
das Panel niedrige Blauwerte darstellt; kein RGB/BGR- oder
Byte-Swap-Fehler (Schwarz, Weiß und die Akzente stimmen). Lösung: für
große Flächen reines Schwarz (`#000000`), Farbe nur für kleine Akzente.
Siehe `decisions.md` (22.12.2026).
