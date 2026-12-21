import os,tempfile,sys,subprocess,base64
os.environ['PROGRAMDATA']=tempfile.mkdtemp()
from settings import ROOT,proxy_line,validate,DEFAULT
from connection import servers
v='vless://00000000-0000-4000-8000-000000000001@127.0.0.1:443?security=tls&type=ws&path=%2Fws#demo'
assert servers(v.encode())==servers(base64.b64encode(v.encode()))==[['1 · demo',v]]
for s in [v,'http://demo:test@127.0.0.1:8080','https://demo:test@localhost:443','socks5://127.0.0.1:1080']:
    assert proxy_line(s)==s
validate(DEFAULT)
validate(dict(DEFAULT,doh='https://dns.example/query'))
assert subprocess.call([sys.executable,'-B',ROOT/'guest.py','chatgpt','missing.exe','37463','Asia/Singapore','en-SG'])==11
print('Formats and outside-sandbox refusal OK')
