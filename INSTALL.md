# Mnemosyneum installieren

Voraussetzung: frischer Debian-12-Server (optional OpenMediaVault 7),
mindestens 16 GB RAM, Internetzugang; NVIDIA-GPU empfohlen.

```bash
tar xzf mnemosyneum-*.tar.gz && sudo mv mnemosyneum-*/ /Mnemosyneum
cd /Mnemosyneum
sudo scripts/install/mnemosyneum-install.sh --check
sudo scripts/install/mnemosyneum-install.sh --all --dry-run \
     --archive /srv/<platte1>/Archive --private /srv/<platte2>/Private --public /srv/<platte2>/Public
sudo scripts/install/mnemosyneum-install.sh --all \
     --archive /srv/<platte1>/Archive --private /srv/<platte2>/Private --public /srv/<platte2>/Public
```

Das Paket enthält keine persönlichen Daten: keine Wissensobjekte, keine
importierten Chats, keine Zugangsdaten. Geheimnisse (.env, API-Schlüssel)
erzeugt die Phase `secrets` neu. Eigene Dashboard-Kacheln:
`services/system/mnemo-tools/dashboard/dashboard-custom.js`
(Anleitung im Wiki „Eigene Dashboard-Kacheln“).

VPN für unterwegs: Generator für iPhone/Mac-Profile unter
`https://<server-ip>/vpn-profil/` (IPSec, „immer außer im Heim-WLAN“),
Anleitung für WireGuard und iOS-Automationen auf derselben Seite.
