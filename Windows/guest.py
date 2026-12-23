"""Client entry point inside a Sandboxie box. Never start the executable outside it."""
import os,sys,ctypes,subprocess
from pathlib import Path
from guard import require
require()
name,exe,port,zone,lang=sys.argv[1:6]
desktop=name=='claude' and sys.argv[6:]==['desktop']
url='http://127.0.0.1:'+port
env={k:v for k,v in os.environ.items() if not k.lower().endswith('_proxy')}
env.update(HTTP_PROXY=url,HTTPS_PROXY=url,ALL_PROXY=url,NO_PROXY='localhost,127.0.0.1',
           TZ=zone,LANG=lang.replace('-','_')+'.UTF-8',LANGUAGE=lang,NODE_USE_ENV_PROXY='1')
home=Path(env['LOCALAPPDATA'])/'BubbleZipClient'/(name+'-desktop' if desktop else name)
home.mkdir(parents=True,exist_ok=True)
if name=='chatgpt':
    env.update(CODEX_HOME=str(home/'codex'))
    for k in ('OPENAI_API_KEY','CODEX_API_KEY','CODEX_CLI_PATH','CODEX_APP_SERVER_URL'):env.pop(k,None)
from agent_route import HOSTS,inject,node_args
if name in HOSTS:
    inject(env,bytes.fromhex(sys.argv[6]).decode())
    for key in list(env):
        if key.startswith(('HERDR_','HC_')):env.pop(key,None)
args=[exe]
flags=0
if name in ('claude','herdrcli','zcodecli') and not desktop:
    flags=subprocess.CREATE_NEW_CONSOLE
    if name=='herdrcli':args.extend(['--session','bubblezip'])
    if name=='zcodecli' and exe.lower().endswith('.cjs'):
        import shutil
        node=shutil.which('node.exe')
        if not node:sys.exit('Node.js is required for zcode.cjs')
        args=node_args(node,exe)
elif name=='herdr':
    env.update(HC_SESSION='bubblezip',HERDR_APP_HOME=str(home/'config'),HERDR_APP_NO_UPDATE='1')
else:args+=['--proxy-server='+url,'--disable-quic','--lang='+lang,'--user-data-dir='+str(home/'app'),
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1']
sys.exit(subprocess.call(args,env=env,creationflags=flags,cwd=Path.home()))
