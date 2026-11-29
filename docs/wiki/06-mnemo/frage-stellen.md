# Eine Frage an die Wissensbasis stellen

Wie du mit `mnemo ask` eine Frage stellst, die Mnemosyneum aus der
eigenen Wissensbasis beantwortet — nicht aus dem allgemeinen Wissen des
Sprachmodells.

---

## Ziel

Nach diesem Artikel kannst du `mnemo ask` benutzen, um eine Frage zu
stellen und eine Antwort mit Quellenangabe aus den tatsächlich in
Mnemosyneum vorhandenen Wissensobjekten zu bekommen.

---

## Voraussetzungen

Zugang zum Server per SSH oder Termius. Es muss bereits Wissen in der
Wissensbasis vorhanden sein (siehe [Wissensobjekte](../03-wissenssystem/wissensobjekte.md))
— `mnemo ask` erfindet keine Antwort, wenn nichts Passendes gefunden
wird (siehe "Typische Fehler" unten).

---

## Schritt-für-Schritt-Anleitung

1. Tippe deine Frage direkt hinter den Befehl, z. B.:
   ```
   mnemo ask "Was ist Mnemosyneum?"
   ```
2. `mnemo` startet dafür — genau wie bei `mnemo sprint`/`task` — einen
   Auftrag im Hintergrund und zeigt dir sofort dessen Auftrags-ID an.
3. Nach kurzer Zeit (typischerweise wenige Sekunden) ist der Auftrag
   fertig. Prüfe mit `mnemo status <id>`, ob der Status `FINISHED` ist.
4. Lies die Antwort mit:
   ```
   mnemo report <id>
   ```
   Die Antwort enthält am Ende eine Liste der Quellen (Titel und
   Dateipfad), aus denen sie zusammengestellt wurde.

> **Private Inhalte:** Wissensobjekte mit dem Schlagwort `privat` oder
> aus einem privaten Thema (z. B. Gesundheit) bleiben hier ausgeblendet.
> Als Eigentümer bekommst du sie mit `--privat` dazu, z. B.
> `mnemo ask --privat "…"` (siehe
> [Wissensobjekte](../03-wissenssystem/wissensobjekte.md#private-wissensobjekte)).

---

## Erfolgskontrolle

Die Antwort in `mnemo report <id>` beantwortet deine Frage inhaltlich
und listet unter "Quellen" mindestens ein echtes Wissensobjekt auf —
nicht nur einen allgemeinen, nicht belegten Text.

---

## Typische Fehler

- **Die Antwort lautet sinngemäß "Ich habe dazu nichts in der
  Wissensbasis gefunden":** Das ist kein Fehler, sondern die
  Wissensbasis enthält tatsächlich (noch) nichts Passendes zu deiner
  Frage — Mnemosyneum rät bei fehlendem Wissen absichtlich nicht
  drauflos. Ergänze bei Bedarf eine neue Wissensquelle (siehe
  [Wissensquellen hinzufügen](../03-wissenssystem/wissensquellen-hinzufuegen.md)).
- **Die Frage enthält Anführungszeichen oder Sonderzeichen und die
  Eingabe wird abgeschnitten:** die ganze Frage in doppelte
  Anführungszeichen setzen, wie im Beispiel oben.
- **`mnemo report <id>` zeigt noch keinen Bericht:** der Auftrag läuft
  noch — kurz warten und `mnemo status <id>` erneut prüfen.

---

## Rückgängig machen

Eine gestellte Frage verändert nichts an der Wissensbasis selbst — es
gibt nichts rückgängig zu machen. Ein noch laufender `ask`-Auftrag lässt
sich mit `mnemo cancel <id>` abbrechen wie jeder andere Auftrag.

---

## Weiterführende Artikel

- [Wissen durchsuchen](wissen-durchsuchen.md)
- [Chat führen](chat-fuehren.md)
- [Status überwachen](status-ueberwachen.md)
- [Reports lesen](reports-lesen.md)
- [Wissensobjekte](../03-wissenssystem/wissensobjekte.md)
