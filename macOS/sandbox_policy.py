"""macOS Seatbelt policy: direct network denied; only pinned local routes allowed."""
import json, subprocess, sys
from pathlib import Path
from settings import DATA, ROOT, profile_paths, profile_ports, profile_port, menu_path
from agent_route import HOSTS, snapshot


def policy(profile, *, routes=None, accounts=()):
    rules=['(version 1)','(allow default)','(deny network*)']
    routes=(json.loads(snapshot(profile)) if routes is None and profile in HOSTS else (routes or {}))
    # Covers both existing and any profiles created while this session runs.
    rules.append('(deny file-read* file-write* (subpath '+json.dumps(str(DATA),ensure_ascii=False)+'))')
    # Deny every other account subtree, including profiles created after launch.
    root=DATA.parent.parent/'BubbleZipClient'
    permitted={root/profile,*[root/r['profile'] for r in routes.values()]}
    from codex_accounts import valid_home
    for candidate in (*accounts,*[r.get('codex_home','') for r in routes.values()]):
        if not candidate:continue
        account=valid_home(candidate)
        if account is None:raise ValueError('Выбранная авторизация Codex недоступна.')
        if account.is_relative_to(DATA):raise ValueError('CODEX_HOME внутри закрытого каталога секретов BubbleZip; перенесите авторизацию отдельно от настроек.')
        if account.is_relative_to(root):permitted.add(account)
    q=lambda path:json.dumps(str(path),ensure_ascii=False)
    # Seatbelt path filter: root metadata is needed for path traversal, but
    # listing it and other account contents is not. Any unsupported syntax
    # stops the native preflight; there is no direct fallback.
    exclusions=''.join('(require-not (subpath '+q(path)+'))' for path in sorted(permitted))
    rules.append('(deny file-read* file-write* (require-all (subpath '+q(root)+')(require-not (literal '+q(root)+'))'+exclusions+'))')
    rules.append('(deny file-read-data file-write* (literal '+q(root)+'))')
    if profile in HOSTS:
        # No obvious delegation to native external process managers for these host shells.
        for command in ('/bin/launchctl','/usr/bin/open','/usr/bin/osascript'):
            rules.append('(deny process-exec (literal '+json.dumps(command)+'))')
    ports=set() if profile=='t3' else {profile_port(profile)}
    for row in routes.values():
        port=row['port']
        if profile_port(row['profile'])!=port:raise ValueError('Несогласованный маршрут агента.')
        ports.add(port)
    for port in sorted(ports):rules.append(f'(allow network-outbound (remote ip "localhost:{port}"))')
    return ''.join(rules)


def run_preflight(jail,preflight):
    check=subprocess.run([*jail,sys.executable,'-I','-B',str(ROOT/'probe.py'),json.dumps(preflight,separators=(',',':'))],capture_output=True,timeout=35*max(1,len(preflight)))
    if check.returncode:raise ValueError('Проверка сети, страны или выбранного брокера не пройдена. Запуск отменён.')
    return check.stdout.decode(errors='replace').strip()
