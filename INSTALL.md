# Install Mnemosyneum · Mnemosyneum installieren

🇬🇧 Requirements: fresh Debian 12/13 server (optionally OpenMediaVault),
16 GB RAM recommended, internet access; NVIDIA GPU recommended.
Full guide: docs/en/wiki/00-einstieg/installation.md

🇩🇪 Voraussetzung: frischer Debian-12/13-Server (optional OpenMediaVault),
16 GB RAM empfohlen, Internetzugang; NVIDIA-GPU empfohlen.
Ausführlich: docs/wiki/00-einstieg/installation.md

```bash
sudo apt install -y git
sudo git clone https://github.com/Mark3rr/mnemosyneum /Mnemosyneum   # or/oder: unpack the archive to /Mnemosyneum
cd /Mnemosyneum
sudo scripts/install/mnemosyneum-install.sh --check
sudo scripts/install/mnemosyneum-install.sh --all --dry-run \
     --archive /srv/<disk1>/Archive --private /srv/<disk2>/Private --public /srv/<disk2>/Public
sudo scripts/install/mnemosyneum-install.sh --all \
     --archive /srv/<disk1>/Archive --private /srv/<disk2>/Private --public /srv/<disk2>/Public
```

🇬🇧 The package contains no personal data (no knowledge objects, chats or
credentials); the `secrets` phase generates new ones.
🇩🇪 Das Paket enthält keine persönlichen Daten (keine Wissensobjekte, Chats
oder Zugangsdaten); die Phase `secrets` erzeugt Geheimnisse neu.
