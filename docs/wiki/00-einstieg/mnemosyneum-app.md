# Mnemosyneum-App auf dem iPhone

Das Mnemosyneum lässt sich wie eine eigene App auf den Home-Bildschirm
legen: mit Tab-Leiste unten (Start, Chat, Wissen, Gesundheit, Jobs,
Mehr), einem Hinweis, wenn keine Verbindung besteht, und auf Wunsch mit
Mitteilungen, wenn ein Job fertig ist oder ein Backup fehlschlägt.

---

## Ziel

Nach diesem Artikel hast du die Mnemosyneum-App auf dem iPhone
installiert, deinen API-Schlüssel darin hinterlegt und – wenn du
möchtest – Push-Mitteilungen eingeschaltet und mit einer Testnachricht
geprüft.

---

## Voraussetzungen

- iPhone mit **iOS 16.4 oder neuer** (für Mitteilungen; die App selbst
  läuft auch auf älteren Versionen)
- Das Mnemosyneum-Root-Zertifikat ist installiert und voll vertraut
  (siehe [Zertifikat auf iPhone/iPad installieren](../04-betrieb/zertifikat-iphone-ipad.md))
- Unterwegs: die VPN-Verbindung nach Hause (siehe
  [VPN-Zugriff](../04-betrieb/vpn-zugriff.md))
- Dein API-Schlüssel (derselbe wie auf den Seiten Jobs/Wissen/Backup,
  liegt in Vaultwarden; siehe [Job API](../01-systemueberblick/job-api.md))

---

## Schritt-für-Schritt-Anleitung

### 1. App installieren

1. **Safari** öffnen (nicht Chrome o. Ä. – nur Safari kann Web-Apps mit
   Mitteilungen installieren) und die Startseite aufrufen:
   - zu Hause im WLAN: <https://mnemo-start.local/>
   - über VPN: <https://mnemo-start.fritz.box/>
   - falls der Name über VPN nicht auflöst: <https://mnemosyneum.fritz.box:1443/>
2. Unten auf **Teilen** tippen (Quadrat mit Pfeil nach oben).
3. **Zum Home-Bildschirm** wählen. Den Namen „Mnemosyneum" lassen und
   **Hinzufügen** tippen.
4. Die App ab jetzt über das neue Symbol auf dem Home-Bildschirm öffnen.

Die App merkt sich die Adresse, über die du sie installiert hast.
Installierst du sie über `mnemo-start.fritz.box`, funktioniert sie mit
VPN überall – und zu Hause im WLAN ebenso, solange das iPhone die
Pi-holes als DNS benutzt. Wer unterwegs häufig Namensprobleme hat,
installiert sie besser über die Portadresse `:1443`.

### 2. API-Schlüssel hinterlegen

iOS hält die Daten der installierten App getrennt von Safari – ein dort
schon gespeicherter Schlüssel ist in der App **nicht** vorhanden.

1. In der App unten auf **Mehr** → **Mitteilungen** tippen und dort auf
   **Gerät an- oder abmelden**.
2. Den API-Schlüssel einfügen und **Merken** tippen.

Der Schlüssel gilt danach für alle Seiten der App (Wissen, Gesundheit,
Jobs, Backup …).

### 3. Mitteilungen einschalten (optional)

1. Auf derselben Seite (**App & Benachrichtigungen**) auf
   **Aktivieren** tippen.
2. iOS fragt, ob „Mnemosyneum" Mitteilungen senden darf → **Erlauben**.
3. **Testnachricht** tippen. Nach wenigen Sekunden erscheint eine
   Mitteilung „Testnachricht – Benachrichtigungen funktionieren."

Danach meldet das Mnemosyneum von selbst:

| Ereignis | Mitteilung | Tipp darauf öffnet |
|---|---|---|
| Sprint/Task fertig | „Task fertig" + Titel | Jobs |
| Sprint/Task fehlgeschlagen | „Task fehlgeschlagen" + Titel | Jobs |
| Backup-Lauf fehlgeschlagen | „Backup fehlgeschlagen" + Job und Fehler | Backup |

Mitteilungen funktionieren auch, wenn die App geschlossen ist und das
iPhone gerade **nicht** im VPN ist – sie laufen über Apples Push-Dienst.
Der Inhalt ist dabei Ende-zu-Ende verschlüsselt; Apple sieht nur, dass
eine Nachricht für dein Gerät unterwegs ist.

### Bedienung

- **Tab-Leiste unten:** Start (Dashboard), Chat, Wissen, Gesundheit,
  Jobs und **Mehr** (Backup, Smart Home, Chat-Import, iCloud, Wiki,
  Benachrichtigungen).
- **Chat, Wiki und Smart Home** sind eigene Anwendungen (Open WebUI,
  MediaWiki, Home Assistant) und öffnen sich in einem eigenen Fenster;
  oben links **Fertig** bringt dich zurück in die App. Für Home Assistant
  lohnt sich zusätzlich die offizielle Home-Assistant-App.
- **Keine Verbindung?** Statt einer leeren Seite erscheint ein Hinweis:
  „VPN an? Alternativ https://mnemosyneum.fritz.box:1443/" mit einem
  Knopf **Erneut versuchen**.

---

## Erwartetes Ergebnis

- Ein Mnemosyneum-Symbol auf dem Home-Bildschirm, das ohne Safari-
  Adressleiste startet.
- Unten in jeder App-Seite die Tab-Leiste; der aktuelle Bereich leuchtet.
- Auf der Seite **App & Benachrichtigungen** steht „Läuft als installierte
  App." und – nach dem Aktivieren – „Aktiv auf diesem Gerät.", darunter
  dein Gerät in der Liste „Angemeldete Geräte".

---

## Fehlerbehebung

| Problem | Ursache / Lösung |
|---|---|
| „Aktivieren" ist ausgegraut, Text „nur in der installierten App möglich" | Seite ist in Safari offen, nicht in der App. App vom Home-Bildschirm aus öffnen. |
| „Mitteilungen sind blockiert" | Früher „Nicht erlauben" getippt. iOS-Einstellungen → Mitteilungen → Mnemosyneum → Mitteilungen erlauben. |
| „missing or invalid X-Mnemo-Api-Key" | Schlüssel in der App fehlt oder ist falsch – Schritt 2 wiederholen. |
| „Benachrichtigungen sind nur für Verwalter-Zugänge" | Familien-Schlüssel (nur Gesundheit) dürfen keine Job-/Backup-Mitteilungen abonnieren. |
| Testnachricht: „Kein Gerät erreicht" | Abo ist abgelaufen (z. B. App neu installiert). Erneut **Aktivieren**. |
| Zertifikatswarnung beim ersten Aufruf | Root-Zertifikat fehlt oder ist nicht voll vertraut, siehe Voraussetzungen. |
| App zeigt immer den Offline-Hinweis | VPN aus oder Name löst nicht auf → App über die Portadresse `:1443` neu installieren (siehe Schritt 1). |

---

## Rückgängig machen

- **Mitteilungen abschalten:** einzelne Dienste unter **Mehr** →
  [**Mitteilungen**](../02-dienste/mitteilungen.md), ein ganzes Gerät dort über **Gerät an- oder abmelden** →
  **Auf diesem Gerät abmelden** (oder in den iOS-Einstellungen
  Mitteilungen für Mnemosyneum ausschalten).
- **App entfernen:** Symbol auf dem Home-Bildschirm lange drücken →
  **App entfernen**. Das Abo auf dem Server verfällt beim nächsten
  Sendeversuch automatisch.

---

## Weiterführende Informationen

- [Job API](../01-systemueberblick/job-api.md) – Schlüssel, Seiten und Schnittstellen
- [Backups](../04-betrieb/backups.md) – Backup-Jobs einrichten
- [VPN-Zugriff](../04-betrieb/vpn-zugriff.md) – unterwegs verbinden
- Technischer Hintergrund: ADR-0105 in `docs/DECISIONS.md`
