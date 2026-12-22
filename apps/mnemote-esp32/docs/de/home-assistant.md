# Home-Assistant-Integration

Home Assistant ist die zentrale, maßgebliche Instanz. Das Panel zeigt nur
Zustände an und ruft Services auf — es enthält keine eigene
Smart-Home-Logik.

Siehe [decisions.md](decisions.md), warum die REST-API (statt WebSocket
oder MQTT) gewählt wurde, und warum Entities live aus Home Assistant
erkannt werden statt in der Firmware konfiguriert zu sein.

## Was in Home Assistant benötigt wird

1. Ein **Long-Lived Access Token**: Home Assistant → eigenes Profil (Name
   unten links anklicken) → Reiter "Sicherheit" → "Langlebige
   Zugangs-Token" → "Token erstellen". Sofort kopieren, es wird nur
   einmal angezeigt.
2. Home Assistant muss aus dem WLAN des Panels erreichbar sein (gleiches
   LAN oder eine daraus erreichbare URL) — z. B.
   `http://homeassistant.local:8123`, ein Hostname des Routers bzw. `.local`
   oder die lokale IP der Instanz.

Das war's — eigene `entity_id`s müssen **nicht** nachgeschlagen oder
konfiguriert werden. Das Panel erkennt alles live (siehe unten).

## Wie das Panel mit Home Assistant kommuniziert

- Basis-URL und Access Token werden einmalig während der
  WLAN/HA-Einrichtung eingegeben (temporärer Setup-Access-Point, siehe
  installation.md) und im NVS (nichtflüchtiger Speicher von ESP-IDF)
  abgelegt — nie im Quellcode, nie in Git.
- **Entities erkennen**: `POST {base_url}/api/template` mit einem
  kleinen Jinja-Template pro Domäne, z. B. für Lichter:
  `{% for s in (states.light | list)[:60] %}{{ s.entity_id }}|{{ s.name }}\n{% endfor %}`.
  Home Assistant rendert das serverseitig und liefert eine kompakte
  `entity_id|name`-Liste zurück — damit werden die Domänen-Kacheln
  befüllt, ohne firmwareseitige Entity-Liste. Siehe
  `ha_client_list_domain_entities()` in `ha_client.c`.
- **Zustand lesen**: `GET {base_url}/api/states/{entity_id}` mit Header
  `Authorization: Bearer {token}`.
- **Service aufrufen**: `POST {base_url}/api/services/{domain}/{service}`
  mit JSON-Body, z. B. `{"entity_id": "light.wohnzimmer"}` für
  `light/turn_on`.
- Das Panel lädt die Entities einer Kachel, sobald der Nutzer dorthin
  wischt (und erneut bei jedem erneuten Wischen dorthin), und pollt die
  aktuell sichtbare Entity-Listen-Kachel jede Sekunde, solange sie offen
  bleibt. Das hält die UI reaktionsschnell beim Wischen (der Abruf läuft
  außerhalb des Touch-Event-Pfads — siehe decisions.md), ohne einen
  Event-Subscription-Mechanismus zu benötigen.
- Schlägt eine Anfrage fehl (Netzwerkfehler, Timeout, HTTP-Fehler, HA
  nicht erreichbar), zeigt das Panel einen klaren Offline-Zustand (siehe
  unten) und versucht es automatisch erneut — es blockiert oder friert
  nie ein.

## Welche Entity-Domänen unterstützt werden

Die Firmware ist gegen generische Home-Assistant-Konzepte geschrieben,
nicht auf ein bestimmtes Gerät oder eine feste Entity-Liste zugeschnitten.
Jede Kachel erkennt ihre Entities live (siehe oben); dies sind die
Domänen mit eigener Kachel heute:

| Domäne | Kachel | Zweck | Hinweise |
|---|---|---|---|
| `light.*` | Light | Ein/Aus, Helligkeit | Helligkeitsregler nur, wenn die Entity `brightness` in ihren Attributen liefert |
| `switch.*` | Switch | Ein/Aus | Steckdosen etc. |
| `scene.*` | Scenes | Auslösen | ruft `scene/turn_on` auf, kein Zustand zum Pollen |
| `climate.*` | Climate | aktuelle Temperatur anzeigen, Solltemperatur setzen | ruft `climate/set_temperature` auf; tatsächlich unterstützte Modi kommen aus den Attributen `hvac_modes`/`supported_features` der Entity — nicht angenommen |
| `cover.*` | Cover | öffnen / schließen / stoppen | ruft `cover/open_cover`, `cover/close_cover`, `cover/stop_cover` auf |
| `humidifier.*` | Humidifier | Ein/Aus | dasselbe einfache Toggle-Modell wie Switch; Zielfeuchte-Regelung noch nicht implementiert |
| `media_player.*` | Media / TV | Power, Play/Pause, Lautstärke, Mute, Navigation | siehe unten — Funktionsumfang variiert stark je Integration |
| `sensor.*` | Sensors | Nur-Lese-Werteanzeige | kein generisches "Steuerungsmodell" für Sensoren, daher ist diese Kachel reine Anzeige — erfüllt "einsehbar" für Domänen ohne offensichtliche Aktion |
| `weather.*` | auf Home angezeigt | Zustand + Temperatur der ersten gefundenen `weather.*`-Entity | alle ~5 Minuten aktualisiert, nicht jede Sekunde (Wetter ändert sich nicht so schnell) |

Domänen ohne eigene Kachel (z. B. `lock.*`, `vacuum.*`, `fan.*`,
`binary_sensor.*`) sind noch nicht angebunden — eine hinzuzufügen ist
eine Frage von: eine weitere Kachel ergänzen + `ha_client_list_domain_entities()`
für diesen Domänen-String aufrufen, nach dem Muster einer bestehenden
Kachel.

## Fernseher / Media Player: keine Funktionen annehmen

Nicht jede `media_player`-Entity unterstützt dieselben Services. Die
Media/TV-Kachel listet erkannte `media_player.*`-Entities; ein Tap
öffnet einen Detailscreen, der das `supported_features`-Bitfeld der
Entity prüft (aus den Attributen von `/api/states/<entity_id>`) und nur
die Buttons zeigt, die dieses Bitfeld tatsächlich meldet (Power,
Play/Pause, vorheriger/nächster Titel, Lautstärke rauf/runter, Stumm) —
siehe die `MEDIA_SUPPORT_*`-Bit-Konstanten in `ui.c`. Unterstützt eine
Entity eine Funktion nicht, wird der entsprechende Button komplett
ausgeblendet, statt deaktiviert angezeigt oder trotzdem gesendet zu
werden.

**MANUAL TEST REQUIRED**: An der tatsächlichen TV-Integration prüfen,
welche Buttons erscheinen und ob sie das Erwartete tun — das hängt
vollständig von der konkreten Integration ab und lässt sich nicht
allgemein verifizieren.

## Entity-Erkennung (was das Panel anzeigt)

Es gibt keine Entity-Konfigurationsdatei mehr (der ursprüngliche
`entity_config.c`-Ansatz wurde ersetzt — siehe decisions.md). Jede
Domänen-Kachel ruft beim Hinwischen `ha_client_list_domain_entities("light", ...)`
(usw.) auf, was Home Assistants Template-API nach den Entities dieser
Domäne fragt. Alles, was in Home Assistant vorhanden ist, taucht
automatisch auf; bei Änderungen an der eigenen Home-Assistant-Einrichtung
muss in der Firmware nichts hinzugefügt, umbenannt oder entfernt werden.

Die Antwort ist auf 60 Entities pro Domäne begrenzt
(`(states.X | list)[:60]` in `ha_client.c`), um die Antwortgröße für den
begrenzten RAM des ESP32-C6 (kein PSRAM) klein genug zu halten — hat eine
Domäne bei einer sehr großen Installation mehr Entities als das, werden
nur die ersten 60 (in Home Assistants eigener Reihenfolge) angezeigt.

## Fehlerzustände

| Situation | Anzeige auf dem Panel |
|---|---|
| WLAN nicht verbunden | WLAN-Symbol zeigt ein Kreuz; automatischer Reconnect |
| WLAN OK, Home Assistant nicht erreichbar | "Home Assistant offline" auf der Home-/More-Kachel |
| HA erreichbar, Entity nicht gefunden (404) | Diese eine Anfrage schlägt still fehl (als Warnung geloggt); bringt die Kachel nicht zum Absturz |

## Poll-Intervall

Ein kurzes, festes Intervall (etwa 1 Sekunde, nur solange eine
Entity-Listen-Kachel offen ist) wird verwendet, zusätzlich ein sofortiger
Poll direkt nach einer Nutzeraktion. Das ist bewusst einfach gehalten
(keine Buchführung über Event-Subscriptions); der Kompromiss ist in
[decisions.md](decisions.md) dokumentiert.
