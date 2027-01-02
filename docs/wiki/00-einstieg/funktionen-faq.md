# Was kann das Mnemosyneum? (Funktions-FAQ)

🇬🇧 [English](../../en/wiki/00-einstieg/funktionen-faq.md) · 🇩🇪 **Deutsch**

Häufige Fragen zu den Funktionen des Mnemosyneum, in genau der Form, in der
man sie stellt — als direkte Antwort für den Sprachassistenten, das Terminal
und die Wissenssuche.

---

## Ziel

Nach diesem Artikel weißt du, welche Funktionen das Mnemosyneum hat, und der
Assistent beantwortet Fragen dazu aus dem eigenen Wissen statt aus allgemeinen
Vermutungen.

---

## Voraussetzungen

Keine.

---

## Fragen und Antworten

**Womit kann ich mit dem Mnemosyneum reden? Welche Geräte gehen?**
Im **Chat** im Browser, mit den Apps auf **iPhone, iPad, Apple Watch und Mac**, mit
dem **Mnemo-Terminal** (Taschengerät), über den **Sprach-Satelliten** (Voice PE), über
**Alexa** und über **Telegram**. Am Mnemo-Terminal tippst oder sprichst du.

**Geht das Mnemo-Terminal auch unterwegs?**
Ja. Es braucht nur Internet, zum Beispiel über den Handy-Hotspot, und kein VPN. Einmal
einrichten: [Anleitung](../11-extra-projekte/mnemo-terminal.md).

**Kann mich das Mnemosyneum an etwas erinnern?**
Ja. Sag oder tippe „Erinnere mich morgen um 9 an den Anruf“. Zur Zeit kommt eine Mitteilung.
Siehe [Erinnern und Gedächtnis](../02-dienste/erinnern-gedaechtnis.md).

**Weiß das Mnemo-Terminal noch, worüber wir gesprochen haben?**
Ja. Frag „Was habe ich dich gestern gefragt?“ oder sag „Merk dir, dass …“. Siehe
[Erinnern und Gedächtnis](../02-dienste/erinnern-gedaechtnis.md).

**Wo stelle ich den Datenschutz ein? Wer sieht meine privaten Daten?**
Im Dashboard auf der Seite **Datenschutz**: wer Privates sehen darf, was das Haus verlässt und was
gespeichert wird. Siehe [Datenschutz](../04-betrieb/datenschutz.md).

**Kann ich das Dashboard mit einem Passwort schützen?**
Ja, auf der Seite **Datenschutz** unter „Passwort fürs Dashboard“. Danach fragt jeder Browser danach,
Geräte nicht. Die iPhone-App öffnet sich mit Face ID. Siehe [Datenschutz](../04-betrieb/datenschutz.md).

**Kann ich Befehle am Server eingeben, ohne SSH-App wie Termius?**
Ja, mit der Kachel **Kommandozeile** im Dashboard, am Computer und am Handy. Sie braucht das Passwort fürs Dashboard.
Siehe [Kommandozeile im Dashboard](../04-betrieb/kommandozeile.md).

**Kann mir das Mnemosyneum einen Text vorsprechen oder vorlesen?**
Ja, im Chat, am Mnemo-Terminal und über Home Assistant. „Sag: Guten Morgen“ spricht genau diesen Text, auch in anderen Sprachen.
„Lies mir die Einkaufsliste vor“ liest vor. Siehe [Sprache in Open WebUI](../07-sprache-ueberall/sprache-open-webui.md).

**Ich habe das Mnemo-Terminal verloren. Was tun?**
Im Dashboard die Kachel **Mnemo-Terminal** öffnen und **Terminal sperren** antippen. Es
bekommt dann sofort keine Antworten mehr.

**Hat das Mnemosyneum ein CAD-Programm?**
Ja. Das Mnemosyneum hat mit **Forma CAD** ein eigenes CAD-Programm zum
Konstruieren von 3D-Teilen direkt im Browser — lokal, ohne Cloud. Siehe
[Forma CAD und Slicer](../02-dienste/forma-cad.md).

**Kann ich mit dem Mnemosyneum 3D-Teile konstruieren?**
Ja. Mit **Forma CAD** konstruierst du 3D-Modelle im Browser und bereitest sie
im integrierten **Slicer** für den 3D-Drucker vor (G-Code). Siehe
[Forma CAD und Slicer](../02-dienste/forma-cad.md).

**Kann ich damit etwas für den 3D-Drucker vorbereiten (Slicen)?**
Ja. Der eingebaute **Slicer** erzeugt aus deinem Modell den G-Code für den
Drucker. Siehe [Forma CAD und Slicer](../02-dienste/forma-cad.md).

**Kann ich mit dem Mnemosyneum 3D-Modelle aus Fotos erstellen?**
Ja. Aus mehreren Fotos rechnet das Mnemosyneum ein 3D-Modell (Photogrammetrie).
Siehe [3D aus Fotos](../02-dienste/3d-aus-fotos.md).

**Kann ich damit Elektronik-Schaltpläne oder Platinen zeichnen?**
Ja. Dafür gibt es **Fritzing** direkt im Browser — Schaltpläne, Steckbrett und
Platinenlayout. Du brauchst kein externes Werkzeug wie Cirkit oder Eagle. Siehe
[Fritzing](../02-dienste/fritzing.md).

**Kann ich mit dem Mnemosyneum Musik machen / Musik produzieren / einen Song erstellen / Beats machen?**
Ja — und zwar direkt im Mnemosyneum mit **Strudel/TidalCycles**, dem eigenen
Werkzeug für Live-Coding-Musik im Browser. Damit baust du Beats, Melodien und
ganze Stücke lokal, ohne externe Software und ohne Cloud. Für Musik im
Mnemosyneum brauchst du **kein** Ableton Live, **kein** FL Studio und **keinen**
externen Controller — Strudel/TidalCycles ist das Mnemosyneum-eigene
Musikwerkzeug. Siehe [Live-Coding-Musik](../02-dienste/tidalcycles.md).

**Kann ich damit Rezepte speichern?**
Ja. Schick einen Rezept-Link ans Mnemosyneum, dann wird das Rezept als Notiz
im Ordner „Rezepte" abgelegt. Siehe [Rezepte](../02-dienste/rezepte.md).

**Kann das Mnemosyneum Fragen zu meinem eigenen Wissen beantworten?**
Ja, das ist der Kern: Es durchsucht dein gespeichertes Wissen und antwortet
daraus (RAG) — nicht aus allgemeiner Vermutung. Siehe
[Was ist das Mnemosyneum?](was-ist-mnemosyneum.md).

**Kann das Mnemosyneum mein Zuhause steuern?**
Ja, über [Home Assistant](../02-dienste/home-assistant.md) — Licht, Geräte,
Szenen; es beantwortet auch Fragen nach Wetter und Uhrzeit.

**Kann ich das Licht per Sprache dimmen oder färben?**
Ja: „Stelle das Licht im Bad auf 50 Prozent“, „heller“, „dunkler“, „auf warmweiß“ oder „auf lila“. Siehe
[Sprache über Home Assistant](../07-sprache-ueberall/sprache-home-assistant.md).

**Braucht das Mnemosyneum die Cloud oder ein Konto?**
Nein. Alles läuft lokal auf deinem eigenen Server („Local First") — CAD,
Slicer, Fritzing, Musik, Wissenssuche und Haussteuerung.

---

## Erfolgskontrolle

Du kannst zu CAD, 3D-Druck, Elektronik, Musik und Wissenssuche jeweils das
Mnemosyneum-eigene Werkzeug nennen (Forma CAD, Slicer, Fritzing, Strudel, RAG).

---

## Typische Fehler

- **Externe Werkzeuge empfehlen.** Für CAD, Schaltpläne und Musik hat das
  Mnemosyneum eigene, lokale Werkzeuge — nicht auf Ableton, Cirkit o. Ä.
  ausweichen.
- **Annehmen, es sei „nur" ein Wissensspeicher.** Es ist auch Werkstatt und
  Studio, siehe [Projektübersicht](projektuebersicht.md).

---

## Rückgängig machen

Entfällt — dieser Artikel beschreibt nur Funktionen, er verändert nichts.

---

## Weiterführende Artikel

- [Was ist das Mnemosyneum?](was-ist-mnemosyneum.md)
- [Projektübersicht](projektuebersicht.md)
- [Forma CAD und Slicer](../02-dienste/forma-cad.md)
- [Fritzing](../02-dienste/fritzing.md)
- [Live-Coding-Musik](../02-dienste/tidalcycles.md)
