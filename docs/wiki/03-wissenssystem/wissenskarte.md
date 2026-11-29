# Wissenskarte

Alles gespeicherte Wissen auf einen Blick -- als interaktive Landkarte.

---

## Ziel

Nach diesem Artikel weißt du, wie du in der Wissenskarte deine
Wissensobjekte findest und was die drei Knöpfe **Auffrischen**,
**Vergessen** und **Privat** je Objekt bewirken. Besonders wichtig:
**Vergessen ist endgültig.**

---

## Voraussetzungen

Hilfreich ist, vorher [Wissensobjekte](wissensobjekte.md) gelesen zu haben.
Die Seite und ihre Aktionen sind nur für **Verwalter** (API-Schlüssel) --
sie zeigt auch Kurzfassungen privater Objekte, und Vergessen löscht.

---

## Was die Seite zeigt

Die Kachel **„Wissenskarte"** auf dem Dashboard öffnet eine **Liste aller
Wissensobjekte**, alphabetisch nach Titel. Je Eintrag: Titel (mit Link zum
Original, wenn es eine Web-Adresse ist), Thema, Wichtigkeit und
Kurzfassung.

- **Suchen:** Das Suchfeld filtert nach Titel und Kurzfassung.
- **Filtern:** nach Thema und nach „Nur privat" / „Nur öffentlich".
- Beim ersten Öffnen den Verwalter-API-Schlüssel eingeben und **„Merken"**
  tippen.
- Es werden 100 Einträge auf einmal gezeigt; **„Weitere anzeigen"** lädt
  die nächsten.

(Früher war das eine 2D-Punktwolke. Sie war am Handy kaum bedienbar und
wurde deshalb durch die Liste ersetzt, ADR-0127.)

---

## Privat ja/nein

Der Knopf **„Privat: ja"** bzw. **„Privat: nein"** schaltet um, ob ein
Objekt nur dir gehört. Privat heißt: Es erscheint nicht in Suche und Chat
anderer Zugänge (Familie, Gäste).

- Gesetzt wird ausdrücklich der Merker `privat` oder `oeffentlich` -- im
  Objekt, in seiner Quelle (damit Auffrischen den Merker behält) und sofort
  im Suchindex.
- „Öffentlich" gilt auch dann, wenn das Thema privat ist (z. B. allgemeine
  Fachrecherche in einem privaten Thema).

---

## Auffrischen

Stößt an, dass das zugehörige **Quellobjekt neu kuratiert** wird: Die
Prüfsumme der Quelle wird geleert, sodass die
[Wissenspipeline](wissensquellen-hinzufuegen.md) sie beim nächsten Lauf als
„offen" ansieht und neu durcharbeitet; danach zieht der Qdrant-Index nach.

- **Nicht blockierend:** Der Lauf passiert im Hintergrund; die Karte meldet
  nur „angestoßen". Das aufgefrischte Objekt erscheint nach dem nächsten
  nächtlichen Karten-Lauf an seiner (ggf. neuen) Stelle.
- Hat ein Objekt **keine verknüpfte Quelle** (z. B. ein importierter Chat),
  ist Auffrischen nicht möglich -- die Karte sagt das.

---

## Vergessen (endgültig!)

**Vergessen entfernt ein Wissensobjekt vollständig und unwiderruflich.**
Deshalb fragt die Oberfläche vorher ausdrücklich nach („wirklich vergessen?").

Es passiert, in dieser Reihenfolge:

1. **Qdrant-Punkte gelöscht** -- alle Chunks des Objekts aus seiner Sammlung.
2. **Objekt-Datei gelöscht** -- `knowledge/<sammlung>/<id>.json`.
3. **Quelle inaktiv gesetzt** -- die Registry-Quelle wird auf `active: false`
   gestellt, damit Pipeline und Nachtschicht sie **nicht gleich wieder
   einlesen**.

Danach ist das Objekt aus Suche und Chat verschwunden. Es gibt **kein
Wiederherstellen**. (Der Vorgang wird knapp protokolliert -- nur IDs und
Zahlen, keine Inhalte, unter `generated/reports/`.)

---

## Woher die Karte kommt (nachts aktualisiert)

Die Seite **rechnet nichts live** -- sie lädt nur eine fertige Datei
(`generated/wissenskarte.json`, Laufzeit, nicht im Git/Paket). Diese Datei
baut die **Nachtschicht** (Aufgabe „Wissenskarte", siehe
[Nachtschicht](../04-betrieb/nachtschicht.md)) einmal pro Nacht neu: Sie liest
die Qdrant-Vektoren aller Sammlungen, mittelt je Objekt und projiziert auf 2D.
Dafür nutzt sie **UMAP** (schönste lokale Struktur) aus einem eigenen,
abgekapselten venv (`generated/wissenskarte/venv`, vom Installer via
`services/ki/wissenskarte/setup.sh` angelegt); die Projektion läuft dann per
Subprozess mit dessen Python. Fehlt das venv, fällt sie automatisch auf
**PCA** (nur numpy) zurück und bricht nie hart ab. Am Morgen zeigt die Karte
den aktuellen Stand.

Nur **aktive** Objekte stehen auf der Karte -- abgelöste („superseded") oder
vergessene verschwinden automatisch beim nächsten Lauf.

---

## Zugehörige Entscheidung

[ADR-0122](../../DECISIONS.md) -- Semantische Wissenskarte als Dashboard-Kachel;
[ADR-0127](../../DECISIONS.md) -- Liste statt Punktwolke, Privat-Schalter.
