#!/bin/bash
set -eu
case "${1:-}" in
  https://*|http://*|about:blank) ;;
  *) exit 1 ;;
esac
python3 "$(dirname "$(readlink -f "$BROWSER")")/language.py" "$BUBBLE_DATA/browser"
browser=
for name in chromium chromium-browser google-chrome-stable google-chrome brave-browser microsoft-edge-stable; do
    candidate=$(command -v "$name") || continue
    case "$candidate" in /snap/*) continue;; esac
    if head -c 4096 "$candidate" | grep -aq '/snap/bin/'; then continue; fi
    browser=$candidate
    break
done
if [[ -z "$browser" ]]; then
    echo "Install native Chromium or Chrome" >&2
    exit 1
fi
exec "$browser" --ozone-platform="${ELECTRON_OZONE_PLATFORM_HINT:-wayland}" --lang="${BUBBLE_LANGUAGE:-en-SG}" --no-first-run --no-default-browser-check --disable-quic --user-data-dir="$BUBBLE_DATA/browser" "$1"
