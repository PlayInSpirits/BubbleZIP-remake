"""Client entry point inside a Sandboxie box. Never start outside it."""
import os,sys,subprocess,json
from pathlib import Path
from guard import require
require()
name,exe,port,zone,lang=sys.argv[1:6]
meta=json.loads(bytes.fromhex(sys.argv[6]).decode())
os.environ.pop('BUBBLE_PROFILE',None)
from agent_route import HOSTS,inject,node_args,auth_env,strip_sensitive
from profile_catalog import syntax_kind
base=syntax_kind(name)
if meta['base']!=base or (meta['desktop'] and base!='claude'):sys.exit(1)
desktop=meta['desktop']
env={k:v for k,v in os.environ.items() if not k.lower().endswith('_proxy')}
home=Path(env['LOCALAPPDATA'])/'BubbleZipClient'/(name+'-desktop' if desktop else name)
home.mkdir(parents=True,exist_ok=True)
if name!='t3':
    url='http://127.0.0.1:'+str(int(port))
    env.update(HTTP_PROXY=url,HTTPS_PROXY=url,ALL_PROXY=url,NO_PROXY='localhost,127.0.0.1',
               TZ=zone,LANG=lang.replace('-','_')+'.UTF-8',LANGUAGE=lang,NODE_USE_ENV_PROXY='1')
if desktop or name=='t3':strip_sensitive(env)
if name=='t3':
    for key in ('CODEX_HOME','CLAUDE_CONFIG_DIR'):env.pop(key,None)
if base in ('chatgpt','claude','antigravity') and not desktop:auth_env(env,name,base,meta.get('codex_home',''))
if name in HOSTS:
    inject(env,json.dumps(meta['routes'],separators=(',',':')))
    for key in list(env):
        if key.startswith(('HERDR_','HC_')):env.pop(key,None)
args=[exe];flags=0
if name=='t3':
    from t3_host import prepare
    from agent_route import BIN
    env=prepare(env,home,BIN)
    args+=['--user-data-dir='+str(home/'app'),'--disable-quic']
elif base in ('claude','herdrcli','zcodecli') and not desktop:
    flags=subprocess.CREATE_NEW_CONSOLE
    if base=='herdrcli':args.extend(['--session','bubblezip'])
    if base=='zcodecli' and exe.lower().endswith('.cjs'):
        import shutil
        node=shutil.which('node.exe')
        if not node:sys.exit('Node.js is required for zcode.cjs')
        args=node_args(node,exe)
elif base=='herdr':
    env.update(HC_SESSION='bubblezip',HERDR_APP_HOME=str(home/'config'),HERDR_APP_NO_UPDATE='1')
else:args+=['--proxy-server='+url,'--disable-quic','--lang='+lang,'--user-data-dir='+str(home/'app'),
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1']
sys.exit(subprocess.call(args,env=env,creationflags=flags,cwd=Path.home()))
