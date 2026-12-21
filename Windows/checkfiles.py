from pathlib import Path
import hashlib
root=Path(__file__).parent
for entry in (root/'files.sha256').read_text(encoding='utf8').splitlines():
    expected,name=entry.split('  ',1)
    if hashlib.sha256((root/name).read_bytes()).hexdigest()!=expected:raise SystemExit(2)
if hashlib.sha256((root.parent/'Sandboxie.exe').read_bytes()).hexdigest()!='5ae95088171a4b57fc0263add36a576e3218abc2ab2e93197d82b84f2892773d':raise SystemExit(3)
