# Erste Schritte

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
   | wissen, welche Programme/Dienste laufen | [Systemübersicht](../01-systemueberblick/systemuebersicht.md) |
   | mit der KI chatten | [Open WebUI](../02-dienste/open-webui.md) |
   | Home Assistant öffnen oder ein Gerät steuern | [Home Assistant](../02-dienste/home-assistant.md) |
   | ein neues Dokument/Wissen hinzufügen | [Wissensquellen hinzufügen](../03-wissenssystem/wissensquellen-hinzufuegen.md) |
   | ein Backup einspielen, weil etwas kaputt ist | [Wiederherstellung](../04-betrieb/wiederherstellung.md) |
   | einen Fachbegriff nachschlagen | [Glossar](../05-referenz/glossar.md) |

2. **Am einfachsten: das Dashboard öffnen** --
   `https://mnemo-start.local` im WLAN bzw.
   `https://mnemosyneum.fritz.box:1443/` über VPN. Es zeigt live, ob alle
   Container gesund sind, wie ausgelastet der Server ist, und verlinkt
   alle Dienste. Ohne Dashboard: **Prüfe, ob der Server überhaupt läuft.** Öffne im Browser (im
   Heimnetzwerk, nicht von unterwegs) `https://<IP-Adresse-des-Servers>/`
   für den KI-Chat (Open WebUI, **mit** `https://` — seit Sprint 015 ist
   der KI-Chat nur noch über diese gesicherte Adresse aus dem
   Heimnetzwerk erreichbar, nicht mehr über Port `3000`, siehe
   [Open WebUI](../02-dienste/open-webui.md)) oder
   `http://<IP-Adresse-des-Servers>:8123` für Home Assistant. Kommt eine
   Seite, läuft der Server. Kommt nichts, siehe
   [Systemübersicht](../01-systemueberblick/systemuebersicht.md), Abschnitt
   "Typische Fehler".
3. **Wenn du technisch tiefer einsteigen willst** (Dateien ansehen,
   Einstellungen ändern): Für alles, was über die reine Bedienung
   hinausgeht, brauchst du Zugang zum Server selbst (per SSH oder direkt).
   Das ist in [Docker](../01-systemueberblick/docker.md) und den
   folgenden Artikeln beschrieben.

---

## Erfolgskontrolle

Du weißt, welcher Artikel als Nächstes für dich relevant ist, und du
konntest mindestens eine der beiden Oberflächen (Chat oder Home
Assistant) im Browser öffnen.

---

## Typische Fehler

- **"Ich weiß die IP-Adresse des Servers nicht."** Sie steht üblicherweise
  im Router unter den verbundenen Geräten ("Mnemosyneum" als Gerätename).
  Alternativ, falls du direkten Zugriff auf den Server hast: der Befehl
  `hostname -I` zeigt sie an.
- **"Die Seite lädt nicht."** Der Server ist entweder aus, oder die
  Dienste sind gestoppt. Siehe [Systemübersicht](../01-systemueberblick/systemuebersicht.md).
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
- [Systemübersicht](../01-systemueberblick/systemuebersicht.md)
- [Glossar](../05-referenz/glossar.md)
