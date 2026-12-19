#!/usr/bin/env bash
# Optional per-user menu entry. Run again after moving the checkout.
set -eu
root="$(dirname "$(readlink -f "$0")")"
dest="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p "$dest"
# Escape characters reserved by the desktop entry Exec field.
launcher="$(printf '%s' "$root/Launch-Embercut.sh" | sed 's/[%]/%%/g; s/[\\"$`]/\\\\&/g')"
cat > "$dest/embercut.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Embercut
GenericName=Video Editor
Comment=Generate scenes, edit videos and arrange soundtracks
Icon=$root/emblem.svg
Exec="$launcher" %f
Terminal=false
Categories=AudioVideo;Video;AudioVideoEditing;
StartupNotify=true
EOF
printf 'Installed %s/embercut.desktop\n' "$dest"
