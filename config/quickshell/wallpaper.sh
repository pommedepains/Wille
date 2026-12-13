#!/bin/bash
pgrep -f "WallpaperPicker.qml" && exit 0
config_home="${XDG_CONFIG_HOME:-$HOME/.config}"
# After a shader failure the picker goes straight to its static artwork.
if "$config_home/quickshell/wille-degrade.sh" --active shaders 2>/dev/null; then
    export WILLE_FORCE_CPU=1
fi
qs -p "$config_home/quickshell/widgets/WallpaperPicker.qml"
