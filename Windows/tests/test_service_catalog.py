"""Catalog changes are picked up by service supervisor without native processes."""
import os,tempfile,json
from unittest.mock import patch,MagicMock
tmp=tempfile.TemporaryDirectory();os.environ.update(PROGRAMDATA=tmp.name,HOME=tmp.name)
import service,settings
from profile_catalog import add
profile=add('chatgpt','dynamic service')
p,_=settings.profile_paths(profile)
settings.write(p/'proxy','fixture');settings.write(p/'settings.json',json.dumps(settings.DEFAULT))
proc=MagicMock();proc.poll.return_value=None
with patch.object(service.subprocess,'Popen',return_value=proc) as start:
    service.tick()
    assert start.call_args.args[0][-1]==profile and profile in service.workers
    service.tick();start.assert_called_once()
    settings.write(p/'settings.json',json.dumps(dict(settings.DEFAULT,zone='Europe/Berlin')))
    service.tick();assert start.call_count==2;proc.terminate.assert_called_once()
    (settings.DATA/'profile-catalog.json').write_text('{}')
    service.tick();assert profile not in service.workers
print('Dynamic profile service lifecycle and removed worker shutdown OK')
