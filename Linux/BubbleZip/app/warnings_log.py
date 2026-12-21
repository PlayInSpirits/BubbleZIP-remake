import fcntl
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from settings import STATE


def warn(message, directory=STATE):
    try:
        log = directory / 'warnings.log'
        with (directory / 'warnings.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            lines = log.read_text().splitlines()[-99:] if log.exists() else []
            lines.append(f'{datetime.now(timezone.utc).isoformat()} WARNING {message}')
            with tempfile.NamedTemporaryFile('w', dir=directory, delete=False) as tmp:
                tmp.write('\n'.join(lines) + '\n')
            os.replace(tmp.name, log)
    except OSError:
        pass
