#!/bin/bash
set -eu
cd -- "$(dirname -- "$0")"
. ./app/platform.sh
fail() {
  printf '%s\n' "$1" >&2
  if command -v zenity >/dev/null; then zenity --error --no-markup --title=BubbleZip --width=470 --text="$1" || true
  elif command -v kdialog >/dev/null; then kdialog --error "$1" || true
  elif command -v notify-send >/dev/null; then notify-send BubbleZip "$1" || true; fi
  exit 1
}
[ "$(id -u)" != 0 ] || fail "Запустите установку от обычного пользователя без sudo."
[ "$(uname -m)" = x86_64 ] || fail "Нужен Linux x86-64."
[ -n "${WAYLAND_DISPLAY:-}${DISPLAY:-}" ] || fail "Запустите из сеанса Wayland или локального X11."
[ -c /dev/net/tun ] || fail "Недоступен /dev/net/tun."
systemctl --user show-environment >/dev/null 2>&1 || fail "Требуется пользовательский systemd."
(cd app && sha256sum -c ../SHA256SUMS) >/dev/null || fail "Файлы повреждены. Распакуйте архив повторно."
ID=unknown
ID_LIKE=
if [[ -f /etc/os-release ]]; then . /etc/os-release; fi
manager=$(family "$ID" "${ID_LIKE:-}")
if [[ ${1:-} == --ask ]]; then
  question "Установить или обновить BubbleZip для ${PRETTY_NAME:-Linux}? Профили сохранятся. Панель перезапустится." || exit 0
fi
detect_missing
if (( ${#missing[@]} )); then
  plan "$manager" "${missing[@]}"
  [[ ${#cmd[@]} -gt 0 && -x ${cmd[0]} ]] || fail "Установите недостающие компоненты и повторите запуск. Нужны: ${missing[*]} (qt — Python 3.10+ и PyQt6, browser — Chromium или Chrome, terminal — xterm или kitty)."
  if [[ " ${missing[*]} " == *" browser "* && " $ID $ID_LIKE " == *" ubuntu "* ]]; then
    fail "Установите обычный Chrome или Chromium в формате DEB, затем повторите запуск. Snap внутри BubbleZip не поддерживается."
  fi
  question "Отсутствуют компоненты. Установить системные пакеты через $manager?

${cmd[*]} ${packages[*]}

Потребуется пароль администратора." || exit 0
  if [[ -x /usr/bin/pkexec ]]; then
    /usr/bin/pkexec "${cmd[@]}" "${packages[@]}" || fail "Установка пакетов отменена или недоступна. Проверьте репозитории. Команда для терминала: sudo ${cmd[*]} ${packages[*]}"
  elif [[ -t 0 ]]; then sudo "${cmd[@]}" "${packages[@]}" || fail "Не удалось установить зависимости."
  else fail "Выполните в терминале: sudo ${cmd[*]} ${packages[*]}"; fi
  detect_missing
  (( ${#missing[@]} == 0 )) || fail "Остались недоступны: ${missing[*]}"
fi
/usr/bin/python3 -I -c 'import sys,ctypes;sys.exit(1) if sys.version_info<(3,10) else ctypes.CDLL("./app/libtun2proxy.so")' || fail "Нужны системный Python 3.10+ и совместимая glibc (2.34+)."
bwrap --unshare-user --unshare-net --unshare-pid --cap-add CAP_NET_ADMIN --ro-bind / / --dev-bind /dev /dev --proc /proc /usr/bin/python3 -I -c 'import fcntl,struct,os; fd=os.open("/dev/net/tun",os.O_RDWR);fcntl.ioctl(fd,0x400454ca,struct.pack("16sH",b"bzprobe",1))' || fail "Система не разрешила создание изолированной сети TUN. Установка остановлена. Проверьте ограничения Bubblewrap и пользовательских пространств имён."
if [[ ${1:-} == --preflight ]]; then echo "Preflight OK: $manager"; exit 0; fi
base="$HOME/.local/opt/bubblezip"
units="$HOME/.config/systemd/user"
apps="$HOME/.local/share/applications"
auto="$HOME/.config/autostart"
native=0
if [[ -f "$units/antigravity-bubble.service" ]]; then
  native=1
  base="$HOME/.local/opt/bubblezip-panel"
fi
# Manual updates must not replace program files while a Bubble session is active.
# The built-in updater already owns this same exclusive lease in --no-open mode.
if [[ ${1:-} != --no-open ]]; then
  install -d -m700 "$HOME/.local/share/bubblezip"
  if [[ -L "$HOME/.local/share/bubblezip/launch.lck" ]]; then fail "Недопустимый файл блокировки BubbleZip."; fi
  exec {manual_gate}>>"$HOME/.local/share/bubblezip/launch.lck"
  flock -n -x "$manual_gate" || fail "Закройте все клиенты, T3 Code и Herdr через BubbleZip перед обновлением."
fi
/usr/bin/python3 -B ./app/profile_units.py check || fail "Сначала закройте дополнительные профили BubbleZip."
if systemctl --user is-active --quiet bubblezip-claude-desktop.service; then fail "Сначала закройте Claude Desktop через BubbleZip."; fi
for service in bubblezip.service bubblezip-claude.service bubblezip-chatgpt.service bubblezip-herdr.service bubblezip-herdrcli.service antigravity-bubble.service; do
  if [[ -n $(systemctl --user show "$service" -p StatusText --value 2>/dev/null) ]]; then
    fail "Сначала закройте запущенные через BubbleZip приложения."
  fi
done
if [[ ${1:-} == --no-open && -f "app/updater.py" ]]; then
  /usr/bin/python3 -B -c 'import sys; sys.path.insert(0,"app"); import updater; sys.exit(1 if updater.busy() else 0)' || exit 4
fi
/usr/bin/python3 -B ./app/retired.py "$base" --apply || fail "Не удалось безопасно вывести из работы прежние ярлыки и службы. Установка остановлена."
mkdir -p "$base" "$units" "$apps" "$auto"
install -d -m700 "$HOME/.local/share/bubblezip"
cp -R --remove-destination app/. "$base/"
chmod +x "$base/agent.py" "$base/xray" "$base/.dns/dnsproxy" "$base/browser.sh"
if ((native)); then
  touch "$base/native"
  override="$units/antigravity-bubble.service.d"
  mkdir -p "$override"
  cat > "$override/90-bubblezip.conf" <<UNIT
[Service]
Environment=BUBBLE_PROFILE=antigravity
ExecStart=
ExecStart=/usr/bin/python3 -B "$base/bubble.py" standby
UNIT
fi
for profile in antigravity claude chatgpt; do
  if [[ $profile == antigravity && $native == 1 ]]; then continue; fi
  name=bubblezip
  if [[ $profile == chatgpt ]]; then name=bubblezip-chatgpt; fi
  if [[ $profile == claude ]]; then name=bubblezip-claude; fi
  cat > "$units/$name.service" <<UNIT
[Unit]
Description=BubbleZip network
PartOf=graphical-session.target
After=graphical-session-pre.target
ConditionPathExists=%h/.local/share/$name/proxy

[Service]
Type=notify
Environment=BUBBLE_PROFILE=$profile
ExecStart=/usr/bin/python3 -B "$base/bubble.py" standby
ExecReload=/usr/bin/kill -USR1 \$MAINPID
Restart=always
RestartSec=3
TimeoutStartSec=22
TimeoutStopSec=5
KillMode=control-group
UMask=0077

[Install]
WantedBy=graphical-session.target
UNIT
done
cat > "$units/bubblezip-claude-desktop.service" <<UNIT
[Unit]
Description=BubbleZip Claude Desktop isolated session
PartOf=graphical-session.target
After=graphical-session-pre.target
ConditionPathExists=%h/.local/share/bubblezip-claude/proxy

[Service]
Type=exec
Environment=BUBBLE_PROFILE=claude
ExecStart=/usr/bin/python3 -E -s -B "$base/bubble.py" app claude-desktop
Restart=no
TimeoutStopSec=5
KillMode=control-group
UMask=0077
UNIT
desktop() {
  cat > "$1" <<DESKTOP
[Desktop Entry]
Type=Application
Name=$2
Exec=/usr/bin/python3 -B "$base/$3" $4
Icon=$base/icon.svg
Categories=Network;
Terminal=false
DESKTOP
}
id=bubblezip
if ((native)); then id=bubblezip-panel; fi
/usr/bin/python3 -B "$base/shortcut.py"
desktop "$apps/$id.desktop" BubbleZip gui.py ''
if [[ -f "$auto/$id.desktop" ]]; then sed -i "/^Hidden=/d;/^\[Desktop Entry\]$/a Hidden=true" "$auto/$id.desktop"; fi
/usr/bin/python3 -B "$base/profile_catalog.py" || fail "Не удалось перенести метаданные профилей."
/usr/bin/python3 -B "$base/profile_units.py" || fail "Не удалось восстановить дополнительные службы."
/usr/bin/python3 -B "$base/sandbox_scope.py" || fail "Не удалось настроить ограничения ChatGPT."
systemctl --user daemon-reload
for variable in WAYLAND_DISPLAY DISPLAY XAUTHORITY; do
  if [[ -n ${!variable:-} ]]; then systemctl --user import-environment "$variable"; fi
done
for name in bubblezip bubblezip-claude bubblezip-chatgpt; do
  if [[ $name == bubblezip && $native == 1 ]]; then
    systemctl --user try-restart antigravity-bubble.service
    continue
  fi
  systemctl --user enable "$name.service"
  if [[ -s "$HOME/.local/share/$name/proxy" ]]; then systemctl --user restart "$name.service"; fi
done
/usr/bin/python3 -B "$base/profile_units.py" restart || fail "Не удалось перезапустить дополнительные профили."
echo "BubbleZip установлен."
if [[ -n ${manual_gate:-} ]]; then flock -u "$manual_gate"; exec {manual_gate}>&-; fi
if [[ ${1:-} != --no-open ]]; then
  /usr/bin/python3 - "$base/gui.py" <<'PYEND'
import os,sys,signal,time
from pathlib import Path
lock=Path(os.environ['XDG_RUNTIME_DIR'])/'bubblezip-panel.lock'
if lock.exists():
    try:
        pid=int(lock.read_text().splitlines()[0])
        if os.fsencode(sys.argv[1]) in Path(f'/proc/{pid}/cmdline').read_bytes().split(b'\0'):
            os.kill(pid,signal.SIGTERM)
            time.sleep(.4)
    except (OSError,ValueError,IndexError): pass
PYEND
  systemd-run --user --collect --quiet /usr/bin/python3 -B "$base/gui.py" || exec /usr/bin/python3 -B "$base/gui.py"
fi
