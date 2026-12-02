#!/data/data/com.termux/files/usr/bin/bash
# Underdeck en Android, con Termux (gratis, en F-Droid).
# Primera vez: copiá la carpeta de Underdeck al celu y en Termux corré:
#   termux-setup-storage
#   cd ~/storage/downloads/underdeck && bash iniciar_android.sh
cd "$(dirname "$0")"
command -v python >/dev/null || pkg install -y python
command -v termux-open-url >/dev/null || pkg install -y termux-tools
python -m commander_builder --browser
