#!/bin/bash
set -eu
umask 077
if [[ $(uname -s) != Darwin || $EUID == 0 ]]; then echo "Запустите на Mac от обычного пользователя."; exit 1; fi
if [[ ! -x /usr/bin/sandbox-exec ]]; then echo 'Недоступен sandbox-exec. Установка остановлена.'; exit 1; fi
base="$HOME/Library/Application Support/BubbleZip"
mkdir -p "$base"
tmp=$(mktemp -d "$base/.setup.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
sed '1,/^__BUBBLE_FILES__$/d' "$0" | /usr/bin/base64 -D > "$tmp/app.zip"
/usr/bin/unzip -q "$tmp/app.zip" -d "$tmp/app"
case $(uname -m) in
  arm64) arch=arm64-v8a ;;
  x86_64) arch=64 ;;
  *) exit 1;;
esac
mv "$tmp/app/xray-$arch" "$tmp/app/xray"
chmod 700 "$tmp/app/xray"
if [[ ! -x "$base/env/bin/python3" ]]; then
  py=''
  for candidate in /Library/Frameworks/Python.framework/Versions/Current/bin/python3 /opt/homebrew/bin/python3 /usr/local/bin/python3 /usr/bin/python3; do
    if [[ -x "$candidate" ]] && "$candidate" -c 'import sys;sys.exit(sys.version_info < (3,10))'; then py=$candidate; break; fi
  done
  if [[ -z "$py" ]]; then echo 'Требуется Python 3.10+ с python.org.'; exit 1; fi
  "$py" -m venv "$base/env"
fi
py="$base/env/bin/python3"
"$py" -m pip install --only-binary=:all: PyQt6==6.8.1 PyQt6-Qt6==6.8.2 PyQt6-sip==13.10.0 dnspython==2.7.0 tzdata
"$tmp/app/xray" version
"$py" -B "$tmp/app/install.py" "${1:-manual}"
if [[ ${1:-} != --update ]]; then /usr/bin/open "$HOME/Applications/BubbleZip/BubbleZip.app"; fi
exit 0
__BUBBLE_FILES__
