#!/bin/bash
# Fixed package names only. Never pass profile data to the package manager.
family() {
  case " $* " in
    *" arch "*|*" manjaro "*|*" omarchy "*) echo arch ;;
    *" ubuntu "*|*" debian "*|*" linuxmint "*|*" pop "*) echo debian ;;
    *" fedora "*|*" rhel "*|*" centos "*) echo fedora ;;
    *" suse "*|*" opensuse"*|*" sles "*) echo suse ;;
    *) echo unknown ;;
  esac
}
plan() {
  local manager=$1 item
  shift
  packages=()
  case $manager in
    arch) cmd=(/usr/bin/pacman -S --needed --noconfirm) ;;
    debian) cmd=(/usr/bin/apt-get -y --no-remove install) ;;
    fedora) cmd=(/usr/bin/dnf -y install) ;;
    suse) cmd=(/usr/bin/zypper --non-interactive install) ;;
    *) cmd=();return ;;
  esac
  for item in "$@"; do
    case "$manager:$item" in
      arch:qt) packages+=(python python-pyqt6 qt6-wayland) ;;
      debian:qt) packages+=(python3 python3-pyqt6 qt6-wayland) ;;
      fedora:qt) packages+=(python3 python3-qt6 qt6-qtwayland) ;;
      suse:qt) packages+=(python3 python3-PyQt6 qt6-wayland) ;;
      *:bwrap) packages+=(bubblewrap) ;;
      fedora:ip) packages+=(iproute) ;;
      *:ip) packages+=(iproute2) ;;
      *:setpriv) packages+=(util-linux) ;;
      debian:dbus-run-session) packages+=(dbus-daemon) ;;
      fedora:dbus-run-session) packages+=(dbus-daemon) ;;
      *:dbus-run-session) packages+=(dbus) ;;
      debian:notify-send) packages+=(libnotify-bin) ;;
      suse:notify-send) packages+=(libnotify-tools) ;;
      *:notify-send) packages+=(libnotify) ;;
      *:xdg-open) packages+=(xdg-utils) ;;
      *:curl) packages+=(curl) ;;
      debian:locale) packages+=(locales) ;;
      fedora:locale) packages+=(glibc-locale-source) ;;
      suse:locale) packages+=(glibc-locale) ;;
      arch:locale) packages+=(glibc) ;;
      *:tzdata) packages+=(tzdata) ;;
      *:terminal) packages+=(xterm) ;;
      *:browser) packages+=(chromium) ;;
    esac
  done
}
detect_missing() {
  missing=()
  if ! command -v localedef >/dev/null || [[ ! -f /usr/share/i18n/locales/en_SG ]]; then missing+=(locale); fi
  for tool in bwrap ip curl setpriv dbus-run-session notify-send xdg-open; do
    command -v "$tool" >/dev/null || missing+=("$tool")
  done
  [[ -f /usr/share/zoneinfo/Asia/Singapore ]] || missing+=(tzdata)
  /usr/bin/python3 -I -c 'from PyQt6 import QtWidgets,QtNetwork' 2>/dev/null || missing+=(qt)
  if ! command -v xterm >/dev/null && ! command -v kitty >/dev/null && ! command -v alacritty >/dev/null && ! { [[ -n ${WAYLAND_DISPLAY:-} ]] && command -v foot >/dev/null; }; then missing+=(terminal); fi
  local exe
  for exe in chromium chromium-browser google-chrome-stable google-chrome brave-browser microsoft-edge-stable; do
    local candidate
    candidate=$(command -v "$exe") || continue
    [[ $candidate != /snap/* ]] || continue
    if head -c 4096 "$candidate" | grep -aq '/snap/bin/'; then continue; fi
    return 0
  done
  missing+=(browser)
}
question() {
  if command -v zenity >/dev/null; then zenity --question --no-markup --title=BubbleZip --width=480 --text="$1"
  elif command -v kdialog >/dev/null; then kdialog --yesno "$1"
  elif /usr/bin/python3 -I -c 'from PyQt6 import QtWidgets' 2>/dev/null; then
    /usr/bin/python3 -I -c 'import sys;from PyQt6.QtWidgets import QApplication,QMessageBox; app=QApplication([]);exit(0 if QMessageBox.question(None,"BubbleZip",sys.argv[1])==QMessageBox.StandardButton.Yes else 1)' "$1"
  elif [[ -t 0 ]]; then
    read -r -p "$1 [y/N] " answer && [[ "$answer" == y ]]
  else
    fail "Для графической установки нужен Zenity или KDialog. Запустите установщик из терминала."
  fi
}
