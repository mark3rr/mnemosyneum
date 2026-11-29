# Sprache im Terminal

Der Sprachweg über das Terminal — kurz zusammengefasst und
eingeordnet neben den anderen Sprachwegen.

---

## Ziel

Nach diesem Artikel weißt du, dass es auch einen Sprachweg direkt über
das Terminal gibt, und wo die ausführliche Anleitung dazu steht.

---

## Voraussetzungen

Zugang zum Server per SSH oder Termius.

---

## Schritt-für-Schritt-Anleitung

Der Terminal-Sprachweg (`mnemo voice <audiodatei.wav>`) ist bereits
seit Sprint 011 ausführlich in einem eigenen Artikel beschrieben — statt
den Inhalt zu verdoppeln, verweist dieser Artikel direkt darauf:

→ **[Sprachdialog mit der Wissensbasis](../06-mnemo/sprachdialog.md)**

Kurzfassung: Eine Audiodatei mit einer gesprochenen Frage auf den
Server übertragen, `mnemo voice <datei.wav>` ausführen, den Bericht mit
`mnemo report <id>` lesen (Text der Antwort plus Pfad zur
Antwort-Audiodatei).

---

## Einordnung: derselbe Weg wie überall sonst

Der Terminal-Sprachweg nutzt exakt dieselbe Technik wie jeder andere
Sprachweg in diesem Kapitel — dieselbe Spracherkennung
(`faster-whisper`), dieselbe Sprachausgabe (Piper), dieselbe
Wissensbasis und denselben Antwort-Mechanismus wie
[Open WebUI](sprache-open-webui.md),
[Home Assistant](sprache-home-assistant.md) und die geplante
[Apple-Watch-Anbindung](sprache-apple-watch.md). Es gibt keine
Sonderbehandlung für das Terminal — nur einen anderen Weg, Audiodateien
hinein- und herauszubekommen.

---

## Erfolgskontrolle

Siehe [Sprachdialog mit der Wissensbasis](../06-mnemo/sprachdialog.md#erfolgskontrolle).

---

## Typische Fehler

Siehe [Sprachdialog mit der Wissensbasis](../06-mnemo/sprachdialog.md#typische-fehler).

---

## Rückgängig machen

Siehe [Sprachdialog mit der Wissensbasis](../06-mnemo/sprachdialog.md#rückgängig-machen).

---

## Weiterführende Artikel

- [Sprachdialog mit der Wissensbasis](../06-mnemo/sprachdialog.md) —
  die vollständige Anleitung
- [Sprache in Open WebUI](sprache-open-webui.md)
- [Sprache über Home Assistant](sprache-home-assistant.md)
