"""Herdr has only loopback. Agents use the same isolated broker as T3."""
import argparse
import asyncio
import fcntl
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from settings import profile_paths, write
from t3_host import clean_env, plan, verify_network

HOSTS=('herdr','herdrcli')


def resolve(host, candidate=None, discover=False):
    from installation import executable
    if not discover and not candidate:
        saved=profile_paths(host)[0]/'desktop-path'
        if saved.is_file():
            candidate=saved.read_text().rstrip('\n')
    path=Path(candidate).expanduser() if candidate else executable(host,discover=discover)
    if not path.is_absolute() or not path.is_file() or not os.access(path,os.X_OK):
        raise ValueError('Выберите исполняемый файл Herdr.')
    return path


def save(host, candidate):
    path=resolve(host,candidate)
    write(profile_paths(host)[0]/'desktop-path',str(path)+'\n')
    return str(path)


def inside(host,binary):
    verify_network()
    cmd=[binary]
    if host=='herdrcli':
        terminal=next((x for x in ('foot','kitty','alacritty') if shutil.which(x)),None)
        if not terminal:raise ValueError('Установите foot, kitty или alacritty.')
        cmd=[terminal]+(['-e'] if terminal=='alacritty' else [])+[binary,'--session','bubblezip']
    os.execv('/usr/bin/setpriv',['setpriv','--no-new-privs','--inh-caps=-all','--ambient-caps=-all',
                                 '/usr/bin/dbus-run-session','--',*cmd])


async def run(host,binary):
    from agent_routes import prepare,routing
    from updater import lease
    active=lease()
    if not active:raise ValueError('Идёт обновление BubbleZip.')
    state=profile_paths(host)[0]
    state.mkdir(mode=0o700,parents=True,exist_ok=True)
    env=clean_env(state,os.environ)
    runtime=env.get('XDG_RUNTIME_DIR')
    if not runtime:raise ValueError('Нет графического сеанса Wayland.')
    with active,(state/'desktop.lock').open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise ValueError('Herdr уже запущен.') from None
        with tempfile.TemporaryDirectory(prefix='bubblezip-herdr-',dir=runtime) as tmp:
            folder=Path(tmp)
            args=plan(binary,folder,state,env,prepare,host)
            async with routing(folder):
                proc=await asyncio.create_subprocess_exec(*args,env=env)
                try:return await proc.wait()
                finally:
                    if proc.returncode is None:
                        proc.kill()
                        await proc.wait()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--host',required=True,choices=HOSTS)
    parser.add_argument('--inside')
    cli=parser.parse_args()
    os.umask(0o077)
    try:
        if cli.inside:inside(cli.host,cli.inside)
        return asyncio.run(run(cli.host,resolve(cli.host)))
    except (OSError,ValueError,RuntimeError) as exc:
        msg=str(exc) if isinstance(exc,ValueError) else 'Не удалось запустить Herdr. Проверьте путь и Wayland.'
        if not cli.inside and shutil.which('notify-send'):
            subprocess.run(['notify-send','BubbleZip',msg])
        print(msg,file=sys.stderr)
        return 1


if __name__=='__main__':sys.exit(main())
