# Mnemo-Terminal bedienen: Tasten am Cardputer ADV

🇬🇧 [English](../../en/wiki/11-extra-projekte/mnemo-terminal-bedienung.md) · 🇩🇪 **Deutsch**

Das Mnemo-Terminal auf dem M5 Cardputer ADV hat diese Tasten und Tastenkombinationen:
Tab = nächste Seite, Fn + Tab = vorige Seite, Enter = absenden, Del = Zeichen löschen, Esc halten = sprechen,
Fn + ; = nach oben scrollen, Fn + . = nach unten scrollen, Fn + - = leiser, Fn + = lauter, Fn + , = dunkler, Fn + / = heller, Fn + L = sperren,
Fn + M = Meldungen (darin: Zahl = eine entfernen, Del = alle entfernen), Fn + R = Neustart, Fn + T = Ton-Test. Kombinationen mit Strg oder Ctrl gibt es nicht.
Bedient wird der Cardputer ADV nur über die Tastatur, das Display ist kein Touchscreen.

---

## Ziel

Nach diesem Artikel kannst du am Cardputer ADV Fragen tippen und sprechen, blättern,
WLAN und Passwort einrichten und das Gerät sperren.

---

## Voraussetzungen

- Ein eingerichtetes [Mnemo-Terminal](mnemo-terminal.md) (Stand der Tasten: Firmware 1.2.1).
  Welche Version am Cardputer ADV läuft, steht auf der Seite SETUP. Was in 1.0.45 anders ist,
  steht unter „Typische Fehler“.
- Für Sprachfragen am Cardputer ADV: eine eingelegte microSD-Karte.

---

## Alle Tastenkombinationen auf einen Blick

| Taste am Cardputer ADV | Wirkung im Mnemo-Terminal |
|---|---|
| **Tab** | nächste Seite: STATUS, FRAGEN, EINKAUF, KALENDER, NOTIZEN, LISTEN, WECKER, PODCAST, SETUP, TASTEN |
| **Fn + Tab** | vorige Seite (ab Firmware 1.0.51) |
| **Fn + 1** bis **Fn + 9**, **Fn + 0** | direkt zur ersten bis zehnten Seite (ab Firmware 1.1.0) |
| **;** und **.** | auf KALENDER, NOTIZEN, LISTEN, WECKER und PODCAST auf und ab, solange nichts getippt ist (ab Firmware 1.1.0) |
| **Fn + E** | auf LISTEN: Eintrag ändern oder Liste umbenennen (ab Firmware 1.1.0) |
| **Enter** | Eingabe absenden; auf STATUS: jetzt aktualisieren |
| **Del** | letztes Zeichen löschen |
| **Esc halten** (oben links) | auf FRAGEN: sprechen, loslassen sendet |
| **Fn + ;** | nach oben scrollen |
| **Fn + .** | nach unten scrollen; auf STATUS: weitere Werte (ab Firmware 1.0.53) |
| **Fn + -** und **Fn + =** | leiser und lauter (ab Firmware 1.0.59) |
| **Fn + ,** und **Fn + /** | Display dunkler und heller (ab Firmware 1.0.59) |
| **Fn + M** | Meldungen anzeigen (ab Firmware 1.0.53) |
| **Fn + L** | sofort sperren; ohne Passwort: eins setzen |
| **Fn + R** | Neustart |
| **Fn + T** | Ton-Test gegen Knacken im Lautsprecher |
| **beliebige Taste** | dunkles Display wecken; Vorlesen stoppen |

---

## Schritt-für-Schritt-Anleitung

**Seite wechseln am Cardputer ADV:** Tab blättert weiter, Fn + Tab zurück. Nach der letzten
Seite TASTEN kommt wieder STATUS. Eine angefangene Eingabe geht beim Blättern verloren.

**Frage tippen am Cardputer ADV:** Mit Tab zur Seite FRAGEN, Frage eintippen, Enter. Lange
Antworten scrollst du mit Fn + ; nach oben und Fn + . nach unten.

**Frage per Sprache stellen am Cardputer ADV (sprechen statt tippen):** Mit Tab zur Seite FRAGEN. Die Esc-Taste oben links
gedrückt halten, warten, bis unten „Sprich jetzt ..." steht, sprechen, loslassen. Eine
Aufnahme dauert höchstens 60 Sekunden. Die Antwort wird angezeigt und vorgelesen.

**Etwas vorlesen oder nachsprechen lassen am Cardputer ADV:** Auf FRAGEN sprechen: „Sprich: Das Essen
ist fertig" oder „Sag Guten Morgen" spricht genau diesen Text in der gewählten Stimme. „Lies mir das
Rezept Tiramisu vor", „Lies mir die Einkaufsliste vor" und „Lies mir den Artikel über die Nachtschicht
vor" lesen den Inhalt vor, statt ihn zusammenzufassen. „Lies das noch mal vor" wiederholt die letzte Antwort.

**Vorlesen am Cardputer ADV per Tastatur (getippt):** Ab Firmware 1.0.54 geht es auch getippt, wenn die
Eingabe mit „Lies“, „Lese“, „Sag“ oder „Sprich“ beginnt oder „vorlesen“ enthält, zum Beispiel „sag: Das
Essen ist fertig“. Dafür muss die SD-Karte stecken. Andere getippte Fragen beantwortet er nur als Text.

**Früher Beginn beim Vorlesen am Mnemo-Terminal (Cardputer ADV):** Ab Firmware 1.0.55 erscheint zu Hause
der Text, sobald er fertig ist, und die Stimme beginnt schon mit dem ersten Satz, während der Server den Rest
noch spricht. Unterwegs über das Relais kommt der Ton wie bisher in einem Stück. Im Simulator geprüft.

**Grenzen beim Vorlesen am Cardputer ADV:** Notizen und Nachrichten kann er nicht vorlesen. Von einem
langen Artikel kommt der Anfang, etwa drei Minuten. Bei langen Texten dauert es gut eine Minute, bis die
Stimme beginnt. Unterwegs kommt ein sehr langes Rezept nur als Text.

**Vorlesen am Cardputer ADV stoppen:** Eine beliebige Taste ohne Fn drücken, der Text bleibt stehen. Mit
Fn + ; und Fn + . blätterst du im Text, die Stimme liest dabei weiter.

**Lautstärke und Helligkeit am Mnemo-Terminal (Cardputer ADV) ändern:** Ab Firmware 1.0.59 macht Fn + - leiser und
Fn + = lauter (Stufe 0 bis 10, bei 0 ist der Ton aus). Fn + , macht das Display dunkler, Fn + / heller (Stufe 1 bis
10). Ein Balken zeigt die Stufe. Es geht auf jeder Seite, beim Vorlesen und gesperrt, und bleibt nach einem Neustart
gemerkt. Ein Timer klingelt immer voll laut.

**Startton am Mnemo-Terminal (Cardputer ADV) ändern oder abschalten:** Ab Firmware 1.0.62 spielt das Gerät beim Logo
die Datei `/startton.wav` von der SD-Karte (WAV, 16 kHz, mono, höchstens 10 Sekunden), so laut wie eingestellt. Eine
andere Datei mit diesem Namen ersetzt den Ton, ohne die Datei bleibt es still. Jede Taste beendet ihn. Ein fertiger
Ton liegt im Projekt unter `apps/mnemo-terminal/sd-card/`.

**iPhone-Hotspot am Mnemo-Terminal (Cardputer ADV) halten:** Ab Firmware 1.0.60 bleibt das WLAN an einem
iPhone-Hotspot noch 30 Minuten an, nachdem das Display dunkel wurde, und verbindet sich in dieser Zeit von selbst neu.
Das kostet Akku. Danach in den iPhone-Einstellungen einmal „Persönlicher Hotspot“ öffnen.

**Knacken am Cardputer ADV abstellen:** Fn + T drücken. Es folgen vier Schaltarten, Art 1 mit einem
Ton, Art 2 mit zwei und so weiter. Danach die Zahl drücken, bei der es nicht knackt. Der
Cardputer ADV merkt sie sich.

**Kalender am Mnemo-Terminal (Cardputer ADV):** Ab Firmware 1.1.0 zeigt die Seite KALENDER die Termine der nächsten 14 Tage,
nur zum Lesen. Enter lädt neu. Der letzte Stand liegt auf der SD-Karte und ist auch ohne Netz da.

**Notiz am Mnemo-Terminal (Cardputer ADV) anlegen:** Ab Firmware 1.1.0 auf der Seite NOTIZEN einfach tippen, Enter speichert auf der
SD-Karte. Mit Netz geht sie als Vorschlag an die iPhone-App. Nach deinem Ja legt der Mac sie in Apple Notizen (iCloud) im Ordner „Mnemo“ an.

**Todo-Listen am Mnemo-Terminal (Cardputer ADV):** Ab Firmware 1.1.0 auf der Seite LISTEN einen Namen tippen und Enter drücken: neue Liste.
In der Liste legt Tippen und Enter einen Eintrag an, Enter hakt ab, Fn + E ändert, zweimal Del löscht, Esc geht zurück. Die Listen liegen
als Textdateien in `/listen` auf der SD-Karte und brauchen kein Netz.

**iCloud-Listen am Mnemo-Terminal (Cardputer ADV):** Listen aus Apple Erinnerungen, die du in der iPhone-App freigegeben hast, stehen auf der
Seite LISTEN in Cyan. Hinzufügen und Abhaken ist ein Vorschlag, den du in der iPhone-App bestätigst. Listen, die der Mac selbst abgleicht,
sind am Terminal nur zum Lesen. Das Abhaken kannst du dort einzeln erlauben, siehe [Mnemo-Terminal](mnemo-terminal.md). Ändern und Löschen
geht nur in Apple Erinnerungen.

**Wecker am Mnemo-Terminal (Cardputer ADV) ohne Server stellen:** Ab Firmware 1.1.0 auf der Seite WECKER `7:30`, `7:30 mo-fr Aufstehen` oder
`+10 Tee` (Timer in 10 Minuten) tippen, Enter. Beim Klingeln gibt die Leertaste 5 Minuten Aufschub, jede andere Taste beendet.

**Podcast am Mnemo-Terminal (Cardputer ADV) hören:** Ab Firmware 1.1.0 auf der Seite PODCAST den Namen tippen, Enter sucht, noch einmal Enter
abonniert. Enter lädt eine Folge und spielt sie dann, l lädt sie nur. Ab Firmware 1.2.1 läuft beides im Hintergrund, auf jeder Seite und bei
dunklem Display. Leertaste = Pause, Komma und Schrägstrich springen, t = Einschlaf-Timer, Del beendet. Nur MP3.

**Neue Podcast-Folgen am Mnemo-Terminal (Cardputer ADV) automatisch laden:** Ab Firmware 1.2.0 hält es von jedem Abo die 3 neuesten Folgen auf der
SD-Karte, nie über einen iPhone-Hotspot. Abschalten auf SETUP, Zeile „Podcasts von selbst laden“.

**Kopfhörer am Mnemo-Terminal (Cardputer ADV):** Kopfhörer mit 3,5-mm-Klinke gehen, der Lautsprecher schaltet sich dann ab. USB-C-Kopfhörer und
Bluetooth-Kopfhörer gehen nicht direkt: Der USB-C-Anschluss gibt keinen Strom ab, und der Chip kann nur Bluetooth LE.

**Optionen am Mnemo-Terminal (Cardputer ADV) an- und ausschalten:** Ab Firmware 1.2.0 zeigt SETUP jede Option mit „an“ oder „aus“. Mit ; und .
wählen, Enter schaltet um.

**Anheben weckt das Mnemo-Terminal (Cardputer ADV):** Ab Firmware 1.0.68. Ohne Tastendruck wird es nach 20 Sekunden wieder dunkel. An- und
ausschalten auf SETUP, Zeile „Anheben macht hell“.

**Ablegen schaltet das Display am Mnemo-Terminal (Cardputer ADV) aus:** Ab Firmware 1.1.1 auf SETUP „Ablegen macht dunkel“ einschalten. Liegt es nach
dem Hinlegen 1 bis 2,5 Sekunden still, wird es dunkel. Eine Taste danach hält es an.

**Einkaufsliste am Cardputer ADV:** Mit Tab zur Seite EINKAUF. Artikel eintippen und Enter
legt einen Vorschlag an. Auf die Liste kommt er erst, wenn du ihn in der iPhone-App
bestätigst.

**Status am Cardputer ADV:** Die Seite STATUS zeigt Uhrzeit, Prozessor, Arbeitsspeicher,
Dienste und Nachtschicht des Servers. Enter aktualisiert sofort. Ab Firmware 1.0.53 zeigt Fn + .
weitere Werte wie Grafikkarten, KI-Modelle, Festplatten und Netz, Fn + ; führt zurück nach oben.

**Meldungen am Cardputer ADV (Benachrichtigungen):** Ab Firmware 1.0.53 meldet das Gerät offene
Vorschläge und Warnungen des Servers mit einem leisen Ton und einer Zeile unten. Die Zahl oben
rechts zählt alle. Fn + M öffnet die Liste, eine andere Taste schließt sie. Bestätigt wird nur
in der iPhone-App. Was hier erscheint, wählst du im Dashboard unter
[Mitteilungen](../02-dienste/mitteilungen.md).

**Meldungen am Mnemo-Terminal (Cardputer ADV) entfernen oder löschen:** Ab Firmware 1.0.56 mit Fn + M die
Liste öffnen, dann entfernt die Zahl vor einem Eintrag diesen einen, Del entfernt alle gelisteten. Das gilt
nur für die Anzeige am Gerät: Ein Vorschlag wartet weiter in der iPhone-App, und eine Störung ist damit nicht
behoben. Tritt sie nach dem Beheben neu auf, wird sie wieder gemeldet. Erledigtes verschwindet von selbst.

**Timer und Wecker am Mnemo-Terminal (Cardputer ADV):** Ab Firmware 1.0.57 auf FRAGEN „Timer 8 Minuten für die
Nudeln“ oder „Weck mich um 7“ sagen oder tippen. Ist die Zeit um, klingelt das Gerät laut, auch dunkel, gesperrt
und ohne Netz. Eine beliebige Taste beendet den Alarm, sonst hört er nach 2 Minuten auf. In der letzten Stunde
steht die Restzeit oben statt der Uhr, Fn + M zeigt alle Timer. Stoppen: „Stopp den Timer“.

**Wann ein Timer am Mnemo-Terminal (Cardputer ADV) nicht klingelt:** wenn das Gerät ausgeschaltet ist, oder wenn
der Timer im Chat gestellt wurde und das Gerät seitdem dunkel oder gesperrt war. Wartet es gerade auf eine
Antwort, klingelt es erst danach.

**Wann der Cardputer ADV nach Meldungen fragt:** etwa alle 2 Minuten, aber nicht beim Tippen oder
Sprechen, nicht gesperrt und nicht bei dunklem Display. Verpasstes kommt nach dem Wecken oder Entsperren.

**WLAN einrichten am Cardputer ADV:** Mit Tab zur Seite SETUP. Taste n legt ein neues WLAN an:
Netzname, Enter, Passwort, Enter. Enter auf der Zeile WLAN zeigt die gespeicherten Netze: ; und . wählen eins aus, Enter
ändert es, d löscht es, p macht es zum bevorzugten. Del bei leerer Eingabe bricht ab.

**Gespeicherte Antworten am Mnemo-Terminal (Cardputer ADV) löschen:** Ab Firmware 1.0.58 auf SETUP die Taste x
drücken, „ja“ tippen, Enter. Das löscht alle Aufnahmen und Antworten auf der SD-Karte. Private Antworten legt das
Gerät ab dieser Version gar nicht mehr dauerhaft ab, dann steht unten „privat, nicht gespeichert“.

**Passwort setzen am Cardputer ADV:** Mit Tab zur Seite SETUP, Taste s drücken (steht in
der Zeile „Passwort“), neues Passwort mit mindestens 4 Zeichen eintippen, Enter. Das Terminal
sperrt sich dann beim Start und mit Fn + L. Ab Firmware 1.0.68 sperrt es bei dunklem Display nur noch, wenn du das auf SETUP mit der
Zeile „Sperren, wenn es dunkel wird“ einschaltest, vorher immer nach drei Minuten.

**Passwort am Cardputer ADV ändern oder ausschalten:** Auf SETUP die Taste s drücken, erst das
bisherige Passwort eingeben, dann das neue. Ein leeres neues Passwort schaltet die Sperre aus.

**Fn + L am Cardputer ADV (sperren):** Fn + L sperrt das Mnemo-Terminal sofort. Ist noch kein
Passwort gesetzt, fragt es ab Firmware 1.0.47 nach einem neuen.

**Fn + R und Fn + T am Cardputer ADV:** Fn + R startet das Gerät neu. Fn + T startet den Ton-Test
gegen Knacken im Lautsprecher.

**Cardputer ADV entsperren:** Passwort eintippen, Enter. Ab dem dritten falschen Versuch
wartet das Gerät 10 Sekunden, danach immer länger, höchstens 5 Minuten.

**Passwort am Cardputer ADV vergessen:** Per USB anschließen, serielle Konsole mit 115200 Baud
öffnen und `terminal-zuruecksetzen ja` senden. Das löscht Passwort, Schlüssel und alle WLANs,
danach muss das Mnemo-Terminal neu eingerichtet werden.

---

## Erfolgskontrolle

Am Cardputer ADV steht auf der Seite SETUP das verbundene WLAN, die Version und in der Zeile
„Passwort“, ob eins gesetzt ist („an“ oder „aus“).

---

## Typische Fehler

**Display am Cardputer ADV ist dunkel:** Nach 45 Sekunden wird es gedimmt, nach 90 Sekunden (vor
Firmware 1.0.68: drei Minuten) geht es aus, um Akku zu sparen. Eine beliebige Taste weckt es, dieser erste Tastendruck wird nicht als
Eingabe gezählt.

**Sprechen am Cardputer ADV geht nicht:** Es klappt nur auf der Seite FRAGEN, mit eingelegter
SD-Karte und bei entsperrtem Gerät.

**„Server startet gerade neu" am Cardputer ADV:** Das Gerät hat die Frage schon zweimal gesendet.
Kurz warten und noch einmal fragen.

**Am Cardputer ADV läuft noch Firmware 1.0.45:** Vorlesen lässt sich dort nicht stoppen, Fn + T spielt
nur einen Testton, und statt der Zeile „Passwort“ steht rechts „Sperre an“ oder „Sperre aus“. Die
Taste s ist dieselbe. Fn + L tut ohne Passwort nichts.

**Am Cardputer ADV fehlt die Seite TASTEN:** Sie zeigt alle Tastenkombinationen direkt am Gerät und ist
ab Firmware 1.0.51 dabei. Vorher ist SETUP die letzte Seite, und Fn + Tab blättert wie Tab vorwärts.

**Was am Mnemo-Terminal (Cardputer ADV) geprüft ist:** Bestätigt ist 1.0.54 (28.12.2026): Die Firmware läuft
auf dem Gerät, auch getippte Vorlese-Bitten. Die übrigen Neuerungen seit 1.0.48 (Meldungen, weitere Statuswerte,
Fn + Tab, kein Knacken beim Verlassen der Seite) sind einzeln nur im Simulator geprüft, 1.0.55 bis 1.0.60 ebenso (auch das Halten
des Hotspots). Der Startton von 1.0.62 und die Ladeanzeige von 1.0.66 sind am Gerät bestätigt. Mit 1.2.1 sind
auch SETUP und Podcasts (laden, im Hintergrund hören) am Gerät bestätigt. Kalender, Notizen, Listen und Wecker sind vor allem im Simulator geprüft.

**Mnemo-Terminal (Cardputer ADV) startet von selbst neu:** Firmware 1.1.0 bis 1.2.0 konnte hängen bleiben, wenn eine Taste es aus dem Schlaf weckte.
Ab 1.2.1 ist das behoben. Bei einem Absturz steht der Grund auf SETUP ganz unten und in `/absturz.txt` auf der SD-Karte.

---

## Rückgängig machen

Alles auf der Seite SETUP lässt sich dort wieder ändern. Nur das Zurücksetzen per USB ist endgültig.

---

## Weiterführende Artikel

- [Handbuch zum Mnemo-Terminal](https://github.com/Mark3rr/mnemosyneum/blob/main/apps/mnemo-terminal/docs/handbuch.de.md): alles an einem Ort, mit Bildern
- [Mnemo-Terminal](mnemo-terminal.md): Einrichtung, Fernzugriff und Technik
