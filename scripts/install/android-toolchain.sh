#!/usr/bin/env bash
# =============================================================================
# android-toolchain.sh -- Android-Build-Toolchain auf dem Mnemosyneum-Server
# -----------------------------------------------------------------------------
# Zweck:   JDK + Android-SDK (cmdline-tools, platform-tools, platform, build-
#          tools) + Gradle, damit der Server Android-Apps bauen kann -- zunächst
#          die Fire-TV-App (apps/android/MnemoTV), siehe ADR-0199.
# Lauf:    sudo scripts/install/android-toolchain.sh   (einmalig; idempotent)
# Ablage:  /opt/android-sdk (SDK), /opt/gradle (Gradle). Beides systemweit.
# Doku:    docs/wiki/03-system/android-toolchain.md
# Quellen: dl.google.com (SDK), services.gradle.org (Gradle) -- müssen erreichbar
#          sein. Lädt nichts Fremdes aus, führt nur offizielle Pakete aus.
# Abhäng.: Debian/Ubuntu (apt), curl, unzip.
# =============================================================================
set -euo pipefail

# --- Versionen (bewusst gepinnt; zusammen getestet) --------------------------
CMDLINE_ZIP="commandlinetools-linux-11076708_latest.zip"   # cmdline-tools 12.0
PLATFORM="platforms;android-34"
BUILDTOOLS="build-tools;34.0.0"
GRADLE_VER="8.7"
SDK_DIR="/opt/android-sdk"
GRADLE_DIR="/opt/gradle"
PROFIL="/etc/profile.d/android.sh"

echo "== 1. JDK 17 + Werkzeuge =="
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq openjdk-17-jdk-headless unzip curl

echo "== 2. Android cmdline-tools nach $SDK_DIR =="
mkdir -p "$SDK_DIR/cmdline-tools"
if [ ! -x "$SDK_DIR/cmdline-tools/latest/bin/sdkmanager" ]; then
  tmp=$(mktemp -d)
  curl -fsSL "https://dl.google.com/android/repository/$CMDLINE_ZIP" -o "$tmp/cli.zip"
  unzip -q "$tmp/cli.zip" -d "$tmp"
  rm -rf "$SDK_DIR/cmdline-tools/latest"
  mv "$tmp/cmdline-tools" "$SDK_DIR/cmdline-tools/latest"   # SDK erwartet .../latest/
  rm -rf "$tmp"
fi

echo "== 3. SDK-Pakete (Lizenzen akzeptieren, platform-tools/$PLATFORM/$BUILDTOOLS) =="
export ANDROID_SDK_ROOT="$SDK_DIR" ANDROID_HOME="$SDK_DIR"
export JAVA_HOME="$(dirname "$(dirname "$(readlink -f "$(command -v java)")")")"
SDKM="$SDK_DIR/cmdline-tools/latest/bin/sdkmanager"
# `yes |` schließt die Pipe, sobald sdkmanager genug gelesen hat -> yes bekommt
# SIGPIPE (Exit 141). Unter `set -o pipefail` würde das die Zeile abbrechen,
# obwohl die Lizenzen angenommen sind. Darum hier bewusst tolerant.
yes 2>/dev/null | "$SDKM" --sdk_root="$SDK_DIR" --licenses >/dev/null 2>&1 || true
"$SDKM" --sdk_root="$SDK_DIR" "platform-tools" "$PLATFORM" "$BUILDTOOLS" >/dev/null

echo "== 4. Gradle $GRADLE_VER nach $GRADLE_DIR =="
if [ ! -x "$GRADLE_DIR/gradle-$GRADLE_VER/bin/gradle" ]; then
  tmp=$(mktemp -d)
  curl -fsSL "https://services.gradle.org/distributions/gradle-$GRADLE_VER-bin.zip" -o "$tmp/g.zip"
  mkdir -p "$GRADLE_DIR"
  unzip -q "$tmp/g.zip" -d "$GRADLE_DIR"
  rm -rf "$tmp"
fi

echo "== 5. Systemweites Profil ($PROFIL) =="
cat > "$PROFIL" <<EOF
# Android-Build-Toolchain (scripts/install/android-toolchain.sh, ADR-0199)
export ANDROID_SDK_ROOT=$SDK_DIR
export ANDROID_HOME=$SDK_DIR
export PATH="\$PATH:$SDK_DIR/platform-tools:$SDK_DIR/cmdline-tools/latest/bin:$GRADLE_DIR/gradle-$GRADLE_VER/bin"
EOF

echo "== Fertig. Prüfen: =="
"$GRADLE_DIR/gradle-$GRADLE_VER/bin/gradle" -version | sed -n '1,4p' || true
echo "SDK: $SDK_DIR  |  Gradle: $GRADLE_DIR/gradle-$GRADLE_VER  |  Profil: $PROFIL (neu einloggen oder 'source $PROFIL')"
