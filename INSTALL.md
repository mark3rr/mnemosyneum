# Install Mnemosyneum · Mnemosyneum installieren

🇬🇧 [Full installation guide](docs/en/wiki/00-einstieg/installation.md) ·
🇩🇪 [Ausführliche Anleitung](docs/wiki/00-einstieg/installation.md)

**Debian 12 / 13 · x86-64 · Internet**

🇬🇧 We recommend 16 GB of RAM and about 60 GB free for software and AI
models, plus space for your data. An NVIDIA GPU and OpenMediaVault are
optional. If you unpacked the release into `/Mnemosyneum`, start at `cd`.

🇩🇪 Wir empfehlen 16 GB RAM und rund 60 GB freien Platz für Programme und
KI-Modelle, dazu Platz für deine Daten. Eine NVIDIA-GPU und OpenMediaVault
sind optional. Wenn du das Paket bereits nach `/Mnemosyneum` entpackt hast,
starte bei `cd`.

```bash
sudo apt install -y git
sudo git clone 'https://github.com/Mark3rr/mnemosyneum' /Mnemosyneum
cd /Mnemosyneum
sudo scripts/install/mnemosyneum-install.sh --check
```

🇬🇧 Replace all three paths with directories on your mounted disks before
the dry run. The directories can share a disk.

🇩🇪 Ersetze vor dem Probelauf alle drei Pfade durch Verzeichnisse auf
deinen eingebundenen Datenplatten. Eine gemeinsame Platte genügt.

```bash
sudo scripts/install/mnemosyneum-install.sh --all --dry-run \
     --archive /srv/disk1/Archive \
     --private /srv/disk2/Private \
     --public  /srv/disk2/Public
```

🇬🇧 Review the output and paths. To install, repeat the last command
without `--dry-run`. The `secrets` phase generates new credentials.

🇩🇪 Prüfe die Ausgabe und die Pfade. Zum Installieren wiederholst du den
letzten Befehl ohne `--dry-run`. Die Phase `secrets` erzeugt neue Zugangsdaten.
