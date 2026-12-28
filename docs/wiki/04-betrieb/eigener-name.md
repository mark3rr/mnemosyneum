# Eigener Name für dein System

Dein System muss nicht „Mnemosyneum“ heißen. Du kannst bei der Installation oder später einen eigenen Namen wählen.
Daneben steht dann **„basiert auf Mnemosyneum“** mit einem Link zum Projekt.

---

## Schritt-für-Schritt-Anleitung

- **Bei der Installation:** Der Installer fragt „Wie soll dein System heißen?“. Enter lässt es bei Mnemosyneum. Ohne
  Rückfrage geht es mit `--name "Hugin"`.
- **Später im Dashboard:** unten **Mehr → Name ändern** antippen (Verwalterschlüssel nötig).
- **Später im Terminal:** `sudo python3 scripts/mnemo_name.py "Hugin"`

Erlaubt sind 1 bis 30 Zeichen: Buchstaben, Ziffern, Leerzeichen, Punkt, Bindestrich, `&` und Apostroph.

---

## Wo der Name erscheint

- auf allen Seiten des Dashboards, auf der Anmeldeseite und in den Browser-Tabs
- in Mitteilungen aufs Handy und in den Antworten des Assistenten
- unter dem App-Symbol, wenn du die Web-App **danach** neu zum Home-Bildschirm hinzufügst

**Gleich bleiben** Ordner, Dienste, Adressen wie `mnemosyneum.fritz.box`, der Assistent in Home Assistant, dieses Wiki und
die Apps für iPhone, Mac und Watch. Alle Anleitungen beziehen sich auf diese Namen. Das Mnemo-Terminal hat einen
eigenen Namen, siehe dessen Anleitung.

---

## Erfolgskontrolle

Die Startseite zeigt den neuen Namen und darunter „basiert auf Mnemosyneum“.

---

## Rückgängig machen

Als Namen wieder **Mnemosyneum** eingeben. Der Hinweis verschwindet dann.

---

## Weiterführende Artikel

- [Installationspaket](installationspaket.md)
- Architekturentscheidung: ADR-0226 in `docs/DECISIONS.md`
