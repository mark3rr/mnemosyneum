#!/bin/zsh
cd "${0:A:h}" && ~/.platformio/penv/bin/python wlan-einrichten.py
echo; read -r "?Eingabetaste zum Schließen "
