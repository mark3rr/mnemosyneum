# Music Assistant

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/music-assistant.md)

Music Assistant plays your music from [Navidrome](navidrome.md) on speakers all
over the house and makes it controllable in [Home Assistant](home-assistant.md) –
via the dashboard, in automations and by voice. Everything runs on your own
server.

---

## Purpose

- **One control for all speakers:** TVs, Chromecast, AirPlay and DLNA devices,
  later the voice satellites, plus the browser as a player.
- **Your music stays in Navidrome:** Music Assistant only reads the library, with
  its own Navidrome user without admin rights.
- **In Home Assistant** every speaker appears as a "media player" – enabling
  automations ("quiet music in the bathroom in the morning") and voice commands.
- **Optional Spotify:** Music Assistant can also add Spotify (Spotify Premium
  only). Without Spotify everything stays local.

## Architecture

```
Navidrome (library, port 4533)
   ↓ Subsonic API, own read-only user
Music Assistant (port 8095 UI/API, 8097 audio stream)
   ↓ "Music Assistant" integration     ↓ audio stream on the home network
Home Assistant (media players)        speakers (DLNA, AirPlay, Chromecast …)
```

Music Assistant runs in the server's **host network**, like Home Assistant: it
discovers speakers via network discovery, and the speakers fetch the audio
stream from the server themselves.

## Fact sheet

| Field | Value |
|---|---|
| URL | `https://<server>:11443/` (via the proxy, encrypted); internally `http://127.0.0.1:8095` |
| Ports | 8095 (UI/API), 8097 (audio stream to the speakers) |
| Compose file | `compose/smarthome/musik.yml` (project `smarthome`) |
| Container name | `music-assistant` |
| Image | `ghcr.io/music-assistant/server` (version and digest in the Compose file) |
| Network | host network |
| Data directory | `services/smarthome/music-assistant/` (settings, library database, covers) |
| Mounts | `services/smarthome/music-assistant` → `/data` |
| Setup | `scripts/musik-einrichten.py` |

## Setup

The installer starts Music Assistant and immediately does the **initial setup**:
it creates the administrator `admin` with a random password and switches off
extra services that would send artist and album names to third-party servers
(Apple, TheAudioDB, fanart.tv, Last.fm, Wikipedia). The free services MusicBrainz,
Cover Art Archive and LRCLIB (lyrics) stay on.

**Caution:** until the initial setup, any device on the home network could create
the administrator. If you start Music Assistant by hand, run
`sudo python3 scripts/musik-einrichten.py` right afterwards.

Then once:

1. **Create a Navidrome user:** log in to Navidrome as administrator → profile at
   the top right → **Users** → **+**. Name e.g. `music-assistant`, a long random
   password, **not** an administrator.
2. Put the password into a file only root can read, e.g.
   `config/mnemo/zugaenge/navidrome-music-assistant.secret` (`chmod 600`).
3. Create a **long-lived access token** for Home Assistant (Profile → Security →
   "Long-lived access tokens") and also put it into a file.
4. Set up:
   ```
   sudo python3 scripts/musik-einrichten.py \
     --navidrome-benutzer music-assistant \
     --navidrome-passwort-datei config/mnemo/zugaenge/navidrome-music-assistant.secret \
     --ha-token-datei <token-file>
   ```
   Can be run repeatedly; test first with `--probelauf` (dry run).

## Usage

- **Web interface:** dashboard → tile **Music Assistant** (or
  `https://<server>:11443/`). Log in with the administrator account. Choose the
  speaker at the bottom, search for music at the top.
- **Home Assistant:** every speaker is a media player. In an automation: action
  `music_assistant.play_media` with a speaker and e.g. an album or playlist.
- **Speakers** appear by themselves once they're switched on and on the same
  network. If one doesn't: web interface → settings → check the player providers
  (DLNA, AirPlay, Chromecast are on).

## Backup and restore

The library itself lives in Navidrome. `services/smarthome/music-assistant/`
holds only settings and a cache; after a loss, simply set up again
(`musik-einrichten.py`) and the library is read in again.

## Users and passwords

Music Assistant has its own users (web interface → settings → users), created by
the administrator. Home Assistant logs in with its own token. The administrator
credentials are stored in `config/mnemo/zugaenge/music-assistant.json` (readable
by root only, not in Git or the installation package); also keep them in
[Vaultwarden](vaultwarden.md).

## API keys

Home Assistant uses a long-lived Music Assistant token stored in the integration
itself. **It expires after one year.** Home Assistant then reports "Reauthenticate":
confirm and log in, or delete the old integration and run
`musik-einrichten.py --ha-token-datei …` again.

## Reverse proxy and TLS

Caddy block `:11443` in `services/system/proxy/Caddyfile` →
`host.docker.internal:8095`. The audio stream (port 8097) goes directly from the
server to the speakers, unencrypted on the home network – most speakers can't do
TLS with your own certificate authority.

## Dependencies

- [Navidrome](navidrome.md) as the music source (`127.0.0.1:4533`)
- [Home Assistant](home-assistant.md) for control and automations

## Health check

```
curl -s http://127.0.0.1:8095/info     # "status": "running"
docker ps --filter name=music-assistant  # (healthy)
```

## Update process

Adjust version and digest in `compose/smarthome/musik.yml`, read the release notes
and scan the new image with Trivy first, then
`docker compose -p smarthome -f compose/smarthome/musik.yml up -d`.

## Maintenance

Once a year: renew Home Assistant's token (see API keys).

## Troubleshooting

| Observation | Cause | Solution |
|---|---|---|
| Speaker missing | switched off, different network, or provider off | switch the device on; check settings → providers |
| Music doesn't start on a speaker | speaker can't reach port 8097 on the server | check firewall/guest network; server and speaker must be on the same network |
| Home Assistant reports "Reauthenticate" | token expired after a year | see API keys |
| Navidrome music missing | music source not set up or wrong password | run `musik-einrichten.py` with `--navidrome-…` again |
| "Smart Fades" error in the log | extra feature downloads an AI model from the internet | leave it switched off (`musik-einrichten.py` does that) |

## Known limitations

- **Echo devices:** Music Assistant has an "Alexa" connector, but it's marked
  experimental and needs your Amazon account (unofficial login), an extra helper
  service reachable from the internet and an Alexa skill – the audio stream would
  go through Amazon. Deliberately not set up (goal: away from the cloud); the
  planned voice satellites are the replacement.
- Voice commands for playback ("play … in the living room") are not set up yet.
- No Spotify without Spotify Premium.

## Further reading

- [Navidrome](navidrome.md) – the music library
- [Home Assistant](home-assistant.md)
- [Voice via Home Assistant](../07-sprache-ueberall/sprache-home-assistant.md)
