# Vaultwarden

Deine Passwortverwaltung — der Ersatz für 1Password/Bitwarden Cloud.

---

## Ziel

Nach diesem Artikel weißt du, wie du dein eigenes Vaultwarden-Konto
einrichtest und wo Passwörter für andere Mnemosyneum-Dienste künftig
dokumentiert werden.

---

## Status

**Noch kein Konto.** Die Infrastruktur läuft seit Sprint 022, es
existiert bewusst noch kein Konto und keine gespeicherten Passwörter —
das ist ein Schritt, den nur du selbst machen kannst und sollst.
Registrierung ist aktuell offen (`VAULTWARDEN_SIGNUPS_ALLOWED=true`),
damit du dein Konto anlegen kannst — sobald erledigt, bitte wieder auf
`false` setzen (siehe Schritt 3 unten). Sprint 023 hat einen
Konfigurationsfehler gefunden und behoben, durch den dieser Schalter
zuvor gar nicht wirkte (`docs/architecture/
VAULTWARDEN_INVESTIGATION.md`) — falls du das schon vor Sprint 023
versucht und "Registration not allowed" gesehen hast: das lag am Bug,
nicht an dir.

---

## Voraussetzungen

Der Server läuft und ist im Heimnetzwerk erreichbar (siehe
[Erste Schritte](../00-einstieg/erste-schritte.md)).

---

## Erstes Konto einrichten

1. Registrierung ist bereits offen (s. Status oben). Falls sie es
   nicht mehr ist: in `compose/security/.env` (auf dem Server)
   `VAULTWARDEN_SIGNUPS_ALLOWED=true` setzen und den Dienst neu starten
   (siehe `docs/architecture/VAULTWARDEN.md` für die genauen Befehle,
   falls du das selbst machst, oder bitte darum).
2. Öffne `https://<Server-IP>:6443/#/register` und lege dein Konto
   an — merke dir das Master-Passwort gut, es lässt sich nicht
   zurücksetzen.
3. `VAULTWARDEN_SIGNUPS_ALLOWED` wieder auf `false` setzen und neu
   starten, damit sich niemand sonst registrieren kann.
4. Bitwarden-Apps (iPhone, Android, Browser-Erweiterung) unter
   "Selbst gehosteter Server" mit `https://<Server-IP>:6443/`
   verbinden.

---

## Wichtig: Passwörter gehören niemals ins Wiki

Ab jetzt gilt für das gesamte Mnemosyneum-Wiki: **kein Passwort, kein
Token, kein Secret wird hier jemals im Klartext dokumentiert.**
Stattdessen wird an der jeweiligen Stelle (z. B. bei einem
Dienst-Artikel) nur auf den passenden Vaultwarden-Eintrag verwiesen
("Zugangsdaten: siehe Vaultwarden, Ordner *Mnemosyneum*"). Diese
Regel gilt auch für dich selbst, wenn du das Wiki erweiterst.

---

## Typische Fehler

- **Registrierung schlägt fehl ("Registration not allowed or user
  already exists"):** `VAULTWARDEN_SIGNUPS_ALLOWED` ist vermutlich auf
  `false` — meist Absicht (siehe oben), aber diese Meldung bedeutet
  nicht zwingend "Konto existiert schon" (Vaultwarden verwendet
  bewusst dieselbe Meldung für beide Fälle). Im Zweifel:
  `docs/architecture/VAULTWARDEN_INVESTIGATION.md`.
- **Master-Passwort vergessen:** Es gibt keinen Reset — Vaultwarden
  kennt dein Master-Passwort selbst nicht (Zero-Knowledge-Prinzip).
  Ohne Backup-Export ist der Tresor dann verloren.

---

## Dienst-Referenz

### Zweck

Selbst gehostete Passwortverwaltung, kompatibel mit allen offiziellen
Bitwarden-Clients — zentraler Ort für alle Passwörter/Secrets dieses
Systems (s. o., "Wichtig: Passwörter gehören niemals ins Wiki").

### Architektur und Einordnung

Ein Container, eingebettete SQLite-Datenbank, keine externen
Abhängigkeiten. Volle Architektur: `docs/architecture/VAULTWARDEN.md`.

### Steckbrief

| Feld | Wert |
|---|---|
| URL | Browser (Seitenaufruf, egal welche Adresse): `https://mnemo-vault.local/`, `https://mnemosyneum.fritz.box:6443/` oder `https://192.168.178.10:6443/` -- alle drei gleichwertig. **Bitwarden-App/-Erweiterung (CORS-pflichtig):** nur `https://mnemosyneum.fritz.box:6443` korrekt konfiguriert (`VAULTWARDEN_DOMAIN`, seit 2026-10-09 -- siehe `docs/architecture/VAULTWARDEN.md`, Troubleshooting) -- auch per VPN erreichbar, anders als das mDNS-only `mnemo-vault.local`. |
| Ports | `:6443` (extern), intern `80` (nur `127.0.0.1:8222`) |
| Compose-Datei | `compose/security/vaultwarden.yml` |
| Containername | `vaultwarden` |
| Image | `vaultwarden/server:latest` |
| Netzwerke | `security-network` |
| Datenverzeichnisse | `Archive/appdata/vaultwarden/data` |
| Bind Mounts / Volumes | keine weiteren — alles in `data` (DB, Anhänge, JWT-Schlüssel) |

### Backup und Wiederherstellung

Täglicher Btrfs-Snapshot deckt `appdata/vaultwarden/data` ab — bei
Verlust zwischen zwei Snapshots ist ein echter Datenverlust möglich
(keine "Originaldateien" wie bei Medien-Diensten, aus denen sich der
Tresor rekonstruieren ließe). Empfehlung: zusätzlich einen eigenen
Bitwarden-Export anlegen, sobald echte Daten existieren. Details:
`docs/architecture/VAULTWARDEN.md`, Abschnitt „Wiederherstellung".

### Benutzerverwaltung

Ein Konto, vom Nutzer selbst angelegt (s. o.) — Claude legt keine
Konten an und importiert keine Passwörter.

### Passwortverwaltung

Dieser Dienst **ist** die Passwortverwaltung — alle anderen
Dienst-Seiten in diesem Wiki verweisen hierher, statt Passwörter
selbst zu nennen.

### API-Keys

Kein API-Key im Normalbetrieb. `VAULTWARDEN_ADMIN_TOKEN` schützt das
Admin-Panel (`/admin`) — Wert liegt ausschließlich in
`compose/security/.env` (gitignored), Verweis in
`developer-kit/SECRETS.md`, niemals der Wert selbst im Wiki.

### Reverse-Proxy- und TLS-Konfiguration

`mnemo-proxy` terminiert TLS auf `:6443`, reicht an
`vaultwarden:80` weiter. HTTPS ist bei einem Passwort-Manager nicht
optional. Siehe [TLS/Zertifikate](../04-betrieb/tls-zertifikate.md).

### Abhängigkeiten

Keine anderen Container — eigenständiger Dienst.

### Healthcheck

Docker-Healthcheck aktiv (`/alive`-Endpoint,
`docker ps --filter name=vaultwarden`).

### Updateprozess

```bash
docker compose -p security -f compose/security/vaultwarden.yml pull
docker compose -p security -f compose/security/vaultwarden.yml up -d
```

Datenbank-Migrationen laufen automatisch beim Start.

### Wartungsaufgaben

Registrierung nach Kontoanlage wieder schließen (s. o.).

### Troubleshooting

Siehe „Typische Fehler" oben;
`docs/architecture/VAULTWARDEN_INVESTIGATION.md` für den
Sprint-023-Konfigurationsfehler als Fallbeispiel.

### Bekannte Einschränkungen

`VAULTWARDEN_ADMIN_TOKEN` liegt als Klartext-Token vor, nicht als
Argon2id-Hash (offener Punkt, `docs/TODO.md`).

---

## Weiterführende Artikel

- `docs/architecture/VAULTWARDEN.md` — vollständige technische
  Betriebsdokumentation
- `docs/architecture/VAULTWARDEN_INVESTIGATION.md` — Sprint-023-Untersuchung
- [Jellyfin](jellyfin.md) — ebenfalls neu in Sprint 022
- ADR-0058 (Sprint-022-Infrastruktur), ADR-0059 (Sprint-023-Fix)
- [Service-Übersicht](../01-systemueberblick/service-uebersicht.md)
