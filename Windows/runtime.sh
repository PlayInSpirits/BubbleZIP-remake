#!/bin/bash
set -eu
cd "$(dirname "$0")"
test ! -e runtime
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
curl -fsSL https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip -o "$tmp"
printf "%s  %s\n" 4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3 "$tmp" | sha256sum -c -
unzip -qo "$tmp" -d runtime
printf 'python312.zip\n.\n..\nimport site\n' > runtime/python312._pth
uv pip install --target runtime --python-version 3.12 --python-platform x86_64-pc-windows-msvc --no-deps PyQt6==6.8.1 PyQt6-Qt6==6.8.2 PyQt6-sip==13.10.0 tzdata==2026.6 dnspython==2.7.0
rm -f runtime/bin/{pylupdate6,pyuic6}
