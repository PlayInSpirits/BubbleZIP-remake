import os
lang=os.environ.get('BUBBLE_LANGUAGE','en-SG')
import json
import sys
from pathlib import Path

profile = Path(sys.argv[1])
if not (profile/'SingletonLock').is_symlink():
    prefs = profile/'Default/Preferences'
    prefs.parent.mkdir(parents=True, exist_ok=True)
    data = json.loads(prefs.read_text()) if prefs.exists() else {}
    data.setdefault('intl',{}).update(accept_languages=lang+','+lang[:2],selected_languages=lang+','+lang[:2])
    temp = prefs.with_suffix('.bubble')
    temp.write_text(json.dumps(data))
    temp.replace(prefs)
