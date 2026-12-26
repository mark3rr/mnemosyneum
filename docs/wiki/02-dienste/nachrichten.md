# Nachrichten

Aus der iPhone- und der Mac-App mit dem Chat-Modell, dem Coding-Modell und
deinen anderen Geräten schreiben – geschützt mit Face ID bzw. Touch ID.

---

## Ziel

Nach diesem Artikel kannst du in der App eine Unterhaltung mit einem Modell
oder einem Gerät führen und weißt, wer welche Nachrichten sieht.

---

## Voraussetzungen

- Die Mnemosyneum-App auf dem iPhone bzw. die Mac-App ist installiert und mit
  dem Server verbunden.
- Auf dem iPhone ist Face ID (oder der Gerätecode), auf dem Mac Touch ID (oder
  das Passwort) eingerichtet.

---

## Schritt-für-Schritt-Anleitung

1. **Öffnen:** iPhone: Tab **„Nachrichten“**. Mac: im Hauptfenster der
   Abschnitt **„Postfächer“**.
2. **Entsperren:** Face ID bzw. Touch ID bestätigen. Erst danach öffnet die App
   eine Sitzung beim Server. Steht auf dem iPhone „Nicht entsperrt“, tippe noch
   einmal auf den Knopf.
3. **Empfänger wählen:**
   - **Chat-Modell** – beantwortet Fragen mit der Wissensbasis und nennt bis zu
     drei Quellen.
   - **Coding-Modell** – für Code; wählt selbst zwischen schnellem und großem
     Modell und kennt die letzten acht Nachrichten der Unterhaltung.
   - **iPhone, Mac, Uhr** – Nachrichten an deine anderen Geräte.
   - **Diese Sitzung (Claude)** – landet im Postfach der Server-Sitzung und wird
     gelesen, wenn eine Sitzung offen ist.
4. **Schreiben und senden.** Antworten der Modelle erscheinen nach einigen
   Sekunden in derselben Unterhaltung.
5. **Sperren:** Über das Schloss-Symbol, beim Schließen bzw. Wechsel in den
   Hintergrund. Nach **30 Minuten** ohne Aktivität endet die Sitzung von selbst.

---

## Gut zu wissen

- **Mitteilungen:** Neue Nachrichten an dein iPhone, deine Uhr oder deinen Mac
  melden sich mit „Neue Nachricht – von …“. Der Text steht nicht in der Mitteilung,
  er bleibt hinter Face ID / Touch ID. Ein Tipp öffnet die Nachrichten, am Mac
  gleich mit Touch-ID-Abfrage. Die Uhr zeigt die Mitteilungen des iPhones.
- **Mac-Fenster im Dock:** Solange das Fenster offen oder minimiert ist, steht die
  App auch im Dock; nach dem Schließen nur noch in der Menüleiste.

- **Absender fest:** Jede Sitzung gehört zu genau einem Gerät. Das iPhone kann
  nur als „iPhone“ senden, der Mac nur als „Mac“. Niemand kann sich als
  „Claude“ ausgeben.
- **Keine Aktionen aus Nachrichten:** Eine Nachricht startet nie selbst etwas.
  Änderungen an Dateien oder Listen brauchen immer dein „Ja“.
- **Speicherort:** Die Nachrichten liegen nur auf deinem Server
  (`config/mnemo/nachrichten/`), nicht in Git und nicht in Sicherungen außer Haus.

---

## Mehr dazu

- [Geteilte Erinnerungen](erinnerungen.md)
- [Werkzeuge im Chat](chat-werkzeuge.md)
- Technik: `docs/architecture/NACHRICHTEN.md`, ADR-0173
