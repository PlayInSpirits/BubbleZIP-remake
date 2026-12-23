#!/bin/bash
set -eu
if pgrep -u "$UID" -x antigravity >/dev/null; then echo 'Сначала закройте Antigravity.'; exit 1; fi
rm -f "$HOME/.local/share/applications/bubblezip-chatgpt.desktop"
for profile in herdr herdrcli; do
  systemctl --user disable --now "bubblezip-$profile.service" || true
  rm -f "$HOME/.local/share/applications/bubblezip-$profile.desktop" "$HOME/.config/systemd/user/bubblezip-$profile.service"
done
systemctl --user disable --now bubblezip-chatgpt.service || true
rm -f "$HOME/.config/systemd/user/bubblezip-chatgpt.service"
systemctl --user stop bubblezip-claude-desktop.service || true
rm -f "$HOME/.config/systemd/user/bubblezip-claude-desktop.service" "$HOME/.local/share/applications/bubblezip-claude-desktop.desktop"
systemctl --user disable --now bubblezip-claude.service
for file in "$HOME/.config/systemd/user/bubblezip-claude.service" "$HOME/.local/share/applications/bubblezip-claude.desktop"; do if [[ -f "$file" ]]; then unlink "$file"; fi; done
systemctl --user daemon-reload
if [[ -f "$HOME/.local/opt/bubblezip-panel/native" ]]; then echo "Локальный Bubble сохранён."; exit 0; fi
systemctl --user disable --now bubblezip.service
shortcut="$HOME/.local/share/applications/antigravity-bubble.desktop"
if grep -q 'bubblezip/actions.py' "$shortcut" 2>/dev/null; then unlink "$shortcut"; fi
rm -f "$HOME/.config/systemd/user/bubblezip.service" "$HOME/.config/autostart/bubblezip.desktop" "$HOME/.local/share/applications/"bubblezip{,-client}.desktop
rm -rf -- "$HOME/.local/opt/bubblezip"
systemctl --user daemon-reload
echo 'Служба удалена. Профиль и прокси сохранены в ~/.local/share/bubblezip.'
