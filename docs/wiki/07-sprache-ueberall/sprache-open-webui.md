# Sprache in Open WebUI

Wie du mit Mnemosyneum in Open WebUI per Sprache statt Tippen sprichst
— Frage per Mikrofon, Antwort zum Anhören.

---

## Ziel

Nach diesem Artikel kannst du in Open WebUI eine Frage per Mikrofon
stellen und dir die Antwort vorlesen lassen, statt zu tippen und zu
lesen.

---

## Voraussetzungen

- Open WebUI läuft und ist über **HTTPS** erreichbar (`https://` in der
  Adresse, nicht `http://`) — Browser erlauben Mikrofonzugriff nur über
  eine gesicherte Verbindung. Siehe
  [Sprache auf dem iPhone](sprache-iphone.md) für den einmaligen
  Einrichtungsschritt (Zertifikat vertrauen), falls du das noch nicht
  gemacht hast.
- Ein Mikrofon (eingebaut bei Laptop/Handy, oder ein angeschlossenes).

---

## Schritt-für-Schritt-Anleitung

1. Öffne Open WebUI über **https://** (siehe Voraussetzungen).
2. Klicke im Chat-Fenster auf das Mikrofon-Symbol neben dem Textfeld.
3. Erlaube dem Browser bei der ersten Nutzung den Mikrofonzugriff (Popup
   des Browsers).
4. Sprich deine Frage. Open WebUI erkennt sie automatisch (lokale
   Spracherkennung, `faster-whisper` — dieselbe Technik, die auch
   [`mnemo voice`](../06-mnemo/sprachdialog.md) benutzt). Seit Sprint
   019 ist die Spracherkennung hier fest auf Deutsch eingestellt
   (`WHISPER_LANGUAGE=de`) statt die Sprache pro Aufnahme zu erraten —
   vorher konnten kurze, undeutliche Sprachbefehle gelegentlich
   fälschlich als Englisch erkannt werden.
5. Die erkannte Frage wird automatisch mit der Mnemosyneum-Wissensbasis
   abgeglichen (siehe [Open WebUI](../02-dienste/open-webui.md)) und
   beantwortet.
6. Klicke auf das Lautsprecher-Symbol neben der Antwort, um sie dir
   vorlesen zu lassen (lokale Sprachausgabe über Piper — dieselbe
   Stimme, die auch bei `mnemo voice` verwendet wird).

### Einen Text sprechen oder vorlesen lassen

Wie am [Mnemo-Terminal](../11-extra-projekte/mnemo-terminal-bedienung.md): Der Text kommt **wörtlich** in der
gewählten Stimme, auch in anderen Sprachen, und wird **von selbst** abgespielt.

| Du schreibst oder sagst | Es spricht |
|---|---|
| „Sag: Dobro jutro, kako si?“ oder „Sprich: Das Essen ist fertig“ | genau diesen Text |
| „Lies das noch mal vor“ | die letzte Antwort |
| „Lies mir die Einkaufsliste vor“, „Lies mir das Rezept … vor“, „Lies mir den Artikel über … vor“ | Liste, Rezept oder Artikel, nur mit dem Konto des Besitzers |

„Sag mir, wie …“ bleibt eine gewöhnliche Frage und stumm. Anhalten: auf das Lautsprecher-Symbol tippen.

---

## Erfolgskontrolle

Du siehst deine gesprochene Frage korrekt als Text im Chat erscheinen,
bekommst eine Antwort mit Quellenangabe, und kannst sie dir per Klick
auf das Lautsprecher-Symbol vorlesen lassen.

---

## Typische Fehler

- **Das Mikrofon-Symbol reagiert nicht, es erscheint kein
  Berechtigungs-Popup, oder du siehst "Zugriff auf Mediengeräte
  verweigert":** Du bist wahrscheinlich über `http://` statt `https://`
  verbunden — Browser verweigern Mikrofonzugriff dann stillschweigend,
  und Open WebUI zeigt dabei **exakt dieselbe** Fehlermeldung wie bei
  einer echten, vom Nutzer erteilten Berechtigungsverweigerung. Prüfe
  die Adresszeile: `https://`, Schloss-Symbol, keine Port-Nummer
  (insbesondere kein `:3000`) am Ende der Adresse. Auf dem iPhone gibt
  es darüber hinaus noch zwei weitere, echte Berechtigungsquellen, die
  zur selben Meldung führen — siehe die
  [Entscheidungshilfe in "Sprache auf dem iPhone"](sprache-iphone.md#entscheidungshilfe-woran-liegt-es-wirklich).
  Diese exakte Formulierung ("Mediengeräte", nicht "Mikrofon")
  stammt von der **Call-Funktion** (Telefon-/Kopfhörer-Symbol,
  Freisprech-Sprachdialog) — das gewöhnliche Mikrofon-Symbol im
  Textfeld dieses Artikels zeigt bei einer echten Berechtigungs­
  verweigerung inzwischen eine genauere Meldung mit Fehlerdetail an.
- **Die erkannte Frage ist falsch:** Spracherkennung ist nicht perfekt,
  besonders bei undeutlicher Aussprache oder Hintergrundgeräuschen —
  einfach erneut versuchen.
- **„Sag: …“ wird beantwortet statt gesprochen:** Der Mnemosyneum-Filter ist aus, der Chat kennt dann auch deine
  Wissensbasis nicht. Am Server `scripts/openwebui_seed_config.py` ausführen. Darüber kommt auch eine
  [Mitteilung](../02-dienste/mitteilungen.md) („Wartung“).
- **Kein Lautsprecher-Symbol bei der Antwort:** Die Sprachausgabe ist
  serverseitig eingerichtet (siehe
  [Sicherheitshinweis unten](#rückgängig-machen)); melde dich beim
  Administrator, falls es dauerhaft fehlt.

---

## Rückgängig machen

Die einmal erteilte Mikrofonberechtigung kannst du in den
Browsereinstellungen (Website-Einstellungen für diese Adresse) wieder
entziehen. Das ändert nichts an der Wissensbasis selbst.

---

## Weiterführende Artikel

- [Open WebUI](../02-dienste/open-webui.md)
- [Sprache auf dem iPhone](sprache-iphone.md)
- [Sprachdialog mit der Wissensbasis (Terminal)](../06-mnemo/sprachdialog.md)
- [Eine Frage an die Wissensbasis stellen](../06-mnemo/frage-stellen.md)
