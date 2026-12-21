"""Client entry point inside a Sandboxie box. Never start the executable outside it."""
import os,sys,ctypes,subprocess
from pathlib import Path
from guard import require
require()
name,exe,port,zone,lang=sys.argv[1:]
url='http://127.0.0.1:'+port
env={k:v for k,v in os.environ.items() if not k.lower().endswith('_proxy')}
env.update(HTTP_PROXY=url,HTTPS_PROXY=url,ALL_PROXY=url,NO_PROXY='localhost,127.0.0.1',
           TZ=zone,LANG=lang.replace('-','_')+'.UTF-8',LANGUAGE=lang,NODE_USE_ENV_PROXY='1')
home=Path(env['LOCALAPPDATA'])/'BubbleZipClient'/name
home.mkdir(parents=True,exist_ok=True)
if name=='chatgpt':
    env.update(CODEX_HOME=str(home/'codex'))
    for k in ('OPENAI_API_KEY','CODEX_API_KEY','CODEX_CLI_PATH','CODEX_APP_SERVER_URL'):env.pop(k,None)
args=[exe]
flags=0
if name=='claude':flags=subprocess.CREATE_NEW_CONSOLE
else:args+=['--proxy-server='+url,'--disable-quic','--lang='+lang,'--user-data-dir='+str(home/'app'),
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1']
sys.exit(subprocess.call(args,env=env,creationflags=flags,cwd=Path.home()))
