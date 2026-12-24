"""Per-profile local state and explicit account selection for macOS clients.

Only paths are stored. No credential contents are inspected or copied.
Native credential stores (e.g. Keychain) and third-party launcher behavior are
not claimed isolated; use separately authenticated named profiles and test on Mac.
"""
import os
from pathlib import Path


SENSITIVE = ('OPENAI_API_KEY','OPENAI_BASE_URL','OPENAI_API_BASE','CODEX_API_KEY','CODEX_BASE_URL','CODEX_CLI_PATH','CODEX_APP_SERVER_URL',
             'ANTHROPIC_API_KEY','ANTHROPIC_AUTH_TOKEN','ANTHROPIC_BASE_URL','CLAUDE_CODE_OAUTH_TOKEN','CLAUDE_CONFIG_DIR',
             'GOOGLE_APPLICATION_CREDENTIALS','GOOGLE_API_KEY','GEMINI_API_KEY','AGY_TOKEN','ANTIGRAVITY_AUTH_TOKEN','CODEX_HOME',
             'SSH_AUTH_SOCK','SSH_AGENT_PID','DOCKER_HOST','GPG_AGENT_INFO',
             'DBUS_SESSION_BUS_ADDRESS','DBUS_STARTER_ADDRESS','LD_PRELOAD',
             'DYLD_INSERT_LIBRARIES','PYTHONHOME','PYTHONPATH')


def client_state(profile,home=None):
    import re
    if not re.fullmatch(r'(?:chatgpt|claude|antigravity)(?:-[a-f0-9]{16})?|herdr|herdrcli|zcode|zcodecli|t3',profile):raise ValueError('Неизвестный каталог клиента.')
    root=private_directory(Path(home or Path.home())/'Library/Application Support/BubbleZipClient')
    # Earlier installations may have created this integration-owned directory with a looser umask.
    if root.stat().st_mode&0o077:root.chmod(0o700)
    return private_directory(root/profile)

def migrate_legacy(profile,old,home=None):
    new=client_state(profile,home)
    # Same-filesystem directory rename only, never inspect/copy token files.
    for key in ('app','desktop-app','config','cache','data','state','home','claude','codex','desktop-config','desktop-cache','desktop-data','desktop-state','desktop-home','desktop-claude'):
        src=Path(old)/key;dst=new/key
        if src.is_symlink() or dst.is_symlink():raise ValueError('Недопустимая ссылка на старые данные.')
        if not src.exists() or dst.exists():continue
        if not src.is_dir() or src.stat().st_uid!=os.getuid() or src.stat().st_mode&0o022:
            raise ValueError('Небезопасный старый каталог клиента BubbleZip.')
        try:src.rename(dst)
        except OSError as e:raise ValueError('Не удалось перенести локальные настройки без копирования. Старые данные сохранены.') from e
    return new

def private_directory(path):
    p=Path(path)
    if any(x.is_symlink() for x in (p,*p.parents)):raise ValueError('Недопустимая ссылка на каталог авторизации BubbleZip.')
    if not p.exists():p.mkdir(parents=True, mode=0o700, exist_ok=True)
    s=p.stat()
    if not p.is_dir() or s.st_uid!=os.getuid() or s.st_mode & 0o022:
        raise ValueError('Небезопасный каталог авторизации BubbleZip.')
    return p


def codex_home(path):
    from codex_accounts import valid_home
    p=valid_home(path)
    if not p:raise ValueError('В выбранном CODEX_HOME нет безопасной локальной авторизации Codex.')
    return p


def environment(profile, base, state, cfg, env, *, desktop=False, cli=False):
    """Apply known profile-specific state before sandboxed exec; never read token files."""
    env=dict(env)
    state=Path(state)
    custom=profile!=base
    if custom or desktop or base in ('chatgpt','claude','antigravity'):
        for k in SENSITIVE:env.pop(k,None)
        suffix='desktop-' if desktop else ''
        for var,folder in [('XDG_CONFIG_HOME','config'),('XDG_CACHE_HOME','cache'),
                           ('XDG_DATA_HOME','data'),('XDG_STATE_HOME','state')]:
            env[var]=str(private_directory(state/(suffix+folder)))
        # Be conservative about named CLI programs with undocumented XDG behavior.
        if custom or base=='antigravity':
            env['HOME']=str(private_directory(state/(suffix+'home')))
            env['CFFIXED_USER_HOME']=env['HOME']
        if base=='claude':
            env['CLAUDE_CONFIG_DIR']=str(private_directory(state/(suffix+'claude')))
        if base=='chatgpt':
            selected=cfg.get('codex_home')
            if selected:env['CODEX_HOME']=str(codex_home(selected))
            else:env['CODEX_HOME']=str(private_directory(state/'codex'))
    return env
