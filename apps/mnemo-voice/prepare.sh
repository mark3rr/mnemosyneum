#!/bin/sh
# Gets the original core.yaml, applies our changes and makes secrets.yaml with random passwords.
# Nothing that exists already is overwritten.
set -eu
cd "$(dirname "$0")"
URL=https://raw.githubusercontent.com/MichalZaniewicz/esphome-waveshare-esp32-s3-audio-va/v1.5.0/base/core.yaml
SUM=918d0f07f3b89c3f04bebcd3bf37b5ed78cf15cd36e26c76281ce8eb53becf98
if [ ! -f core.yaml ]; then
    curl -fsSL "$URL" -o core.yaml.new
    if command -v sha256sum >/dev/null; then HAVE=$(sha256sum core.yaml.new); else HAVE=$(shasum -a 256 core.yaml.new); fi
    if [ "${HAVE%% *}" != "$SUM" ]; then rm core.yaml.new; echo "core.yaml is not the expected version, stopped." >&2; exit 1; fi
    patch -s core.yaml.new < core.patch
    mv core.yaml.new core.yaml
    echo "core.yaml is ready."
fi
if [ ! -f secrets.yaml ]; then
    random() { LC_ALL=C tr -dc 'a-z0-9' < /dev/urandom | head -c "$1"; }
    umask 077
    { echo "# Setup Wi-Fi of the device, 8 characters or more"
      echo "setup_password: \"$(random 10)\""
      echo "# Updates over Wi-Fi"
      echo "ota_password: \"$(random 32)\""; } > secrets.yaml
    echo "secrets.yaml is ready. Password of the setup Wi-Fi:"
    grep setup_password secrets.yaml
fi
