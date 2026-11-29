# Sprachdialog mit der Wissensbasis

Wie du mit `mnemo voice` eine gesprochene Frage (als Audiodatei) stellst
und eine gesprochene Antwort zurückbekommst.

---

## Ziel

Nach diesem Artikel kannst du eine Audiodatei mit einer gesprochenen
Frage an Mnemosyneum übergeben und bekommst eine Audiodatei mit der
gesprochenen Antwort zurück.

---

## Voraussetzungen

Zugang zum Server per SSH oder Termius. Eine Audiodatei (WAV) mit einer
gesprochenen, deutschen Frage — dieser Server hat kein eigenes Mikrofon
und keinen eigenen Lautsprecher, du brauchst die Aufnahme also von einem
anderen Gerät (Handy, PC) und musst die Antwortdatei danach dort
anhören.

---

## Schritt-für-Schritt-Anleitung

1. Übertrage deine Audiodatei auf den Server (z. B. per `scp`).
2. Starte den Sprachdialog:
   ```
   mnemo voice /pfad/zu/deiner-frage.wav
   ```
3. Wie bei jedem `mnemo`-Befehl, der einen Auftrag startet, bekommst du
   sofort eine Auftrags-ID.
4. Sobald `mnemo status <id>` `FINISHED` zeigt, lies den Bericht:
   ```
   mnemo report <id>
   ```
   Er zeigt die erkannte Frage (Spracherkennung), die Antwort im
   Klartext, die Quellen und den Pfad der Antwort-Audiodatei.
5. Lade die Antwort-Audiodatei (`antwort.wav` im Auftragsverzeichnis)
   herunter und höre sie dir an.

---

## Erfolgskontrolle

Der Bericht zeigt eine korrekt erkannte Frage, eine passende Antwort mit
Quellenangabe, und im Auftragsverzeichnis liegt eine echte,
abspielbare `antwort.wav`-Datei.

---

## Typische Fehler

- **Die erkannte Frage in "Erkannte Frage (STT)" ist falsch oder
  unsinnig:** Spracherkennung ist nicht perfekt, besonders bei
  unklarer Aussprache oder Hintergrundgeräuschen. Nimm die Frage bei
  Bedarf erneut, deutlicher gesprochen, auf.
- **Die Antwort lautet "Ich habe dazu nichts in der Wissensbasis
  gefunden":** entweder wurde die Frage falsch erkannt (siehe oben),
  oder die Wissensbasis enthält tatsächlich nichts Passendes — genau
  wie bei [`mnemo ask`](frage-stellen.md).
- **`mnemo voice` meldet "Audiodatei nicht gefunden":** den Pfad zur
  WAV-Datei prüfen — er muss auf dem Server selbst existieren (die
  Datei also vorher übertragen sein).

---

## Rückgängig machen

Ein Sprachdialog verändert nichts an der Wissensbasis — nichts
rückgängig zu machen. Ein noch laufender Auftrag lässt sich mit
`mnemo cancel <id>` abbrechen.

---

## Weiterführende Artikel

- [Eine Frage an die Wissensbasis stellen](frage-stellen.md)
- [Wissen durchsuchen](wissen-durchsuchen.md)
- [Status überwachen](status-ueberwachen.md)
- [Reports lesen](reports-lesen.md)
