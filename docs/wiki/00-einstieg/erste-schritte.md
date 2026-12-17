# Erste Schritte

🇬🇧 [English](../../en/wiki/00-einstieg/erste-schritte.md) · 🇩🇪 **Deutsch**

Der Einstiegspunkt für alle, die dieses Wiki zum ersten Mal öffnen — egal
ob du selbst das Mnemosyneum aufgebaut hast oder es übernommen hast.

---

## Ziel

Am Ende dieses Artikels weißt du, wo du im Wiki weiterlesen solltest, je
nachdem, was du vorhast.

---

## Voraussetzungen

Keine besonderen Voraussetzungen. Dieser Artikel ist der Ausgangspunkt.

---

## Schritt-für-Schritt-Anleitung

1. **Kläre zuerst, was du vorhast** — such dir unten die passende Zeile:

   | Ich möchte … | Lies weiter in … |
   |---|---|
   | verstehen, was das Mnemosyneum überhaupt ist | [Was ist das Mnemosyneum?](was-ist-mnemosyneum.md) |
   | einen neuen Server einrichten | [Mnemosyneum installieren](installation.md) |
   | einen Dienst finden oder Kacheln ordnen | [Dashboard-Suche und Gruppen](../04-betrieb/eigene-dashboard-kacheln.md) |
   | sehen, welche Dienste laufen | [Container-Übersicht](../04-betrieb/dashboard-steuern-container.md) |
   | mit der KI chatten | [Open WebUI](../02-dienste/open-webui.md) |
   | Home Assistant öffnen oder ein Gerät steuern | [Home Assistant](../02-dienste/home-assistant.md) |
   | ein neues Dokument/Wissen hinzufügen | [Wissensquellen hinzufügen](../03-wissenssystem/wissensquellen-hinzufuegen.md) |
   | ein Backup einspielen, weil etwas kaputt ist | [Wiederherstellung](../04-betrieb/wiederherstellung.md) |

2. **Öffne das Dashboard.** Ersetze in `https://<server-ip>:1443/` den
   Platzhalter durch die IP-Adresse deines Servers. Zu Hause kannst du
   auch `https://mnemo-start.local` verwenden, wenn dein Gerät den Namen erkennt.
3. **Finde deinen ersten Dienst.** Gib oben bei **Dienste durchsuchen**
   zum Beispiel **Fotos** ein. Tippe auf **Immich**, wenn der Fotodienst
   eingerichtet ist. Mit **×** kehrst du zu allen Diensten zurück.

---

## Erfolgskontrolle

Du kannst das Dashboard und einen der eingerichteten Dienste im Browser öffnen.

---

## Typische Fehler

- **"Ich weiß die IP-Adresse des Servers nicht."** Sie steht üblicherweise
  im Router unter den verbundenen Geräten ("Mnemosyneum" als Gerätename).
  Alternativ, falls du direkten Zugriff auf den Server hast: der Befehl
  `hostname -I` zeigt sie an.
- **„Die Seite lädt nicht.“** Prüfe zuerst Adresse und Verbindung zum
  Heimnetz. Öffne dort `https://<server-ip>/` für den KI-Chat oder
  `http://<server-ip>:8123/` für Home Assistant, sofern eingerichtet.
  Lädt ein Dienst, ist der Server erreichbar.
- **"Ich bin von unterwegs, nicht im Heimnetz."** Das Mnemosyneum ist
  absichtlich nicht offen im Internet (Grundsatz "Local First", siehe
  [Was ist das Mnemosyneum?](was-ist-mnemosyneum.md)). Von unterwegs geht
  es über eine VPN-Verbindung nach Hause, siehe
  [VPN-Zugriff](../04-betrieb/vpn-zugriff.md).

---

## Rückgängig machen

Entfällt — dieser Artikel verändert nichts am System, er ist reine
Orientierung.

---

## Weiterführende Artikel

- [Was ist das Mnemosyneum?](was-ist-mnemosyneum.md)
- [Projektübersicht](projektuebersicht.md)
