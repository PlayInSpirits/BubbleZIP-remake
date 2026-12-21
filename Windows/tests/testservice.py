import os,tempfile,sys
os.environ['PROGRAMDATA']=tempfile.mkdtemp()
import service,bubble,settings,time,threading,socket
from settings import DATA,write
from pathlib import Path
listener=socket.socket()
listener.bind(('127.0.0.1',0))
listener.listen()
def upstream():
 with listener.accept()[0] as c:
  c.settimeout(8)
  req=c.recv(4096)
  assert req.startswith(b'CONNECT example.test:443 ')
  c.sendall(b'HTTP/1.1 200 OK\r\n\r\n')
  assert c.recv(4)==b'PING'
  c.sendall(b'PONG')
threading.Thread(target=upstream,daemon=True).start()
p=DATA/'chatgpt'
write(p/'proxy','http://127.0.0.1:'+str(listener.getsockname()[1]))
write(p/'settings.json','{"country":"SG","zone":"Asia/Singapore","language":"en-SG","doh":""}')
try:
 service.tick()
 print("worker started",flush=True)
 time.sleep(2)
 if not bubble.current('chatgpt'):
  print('exit code',service.workers['chatgpt'][1].poll(),flush=True)
  import subprocess
  subprocess.run([sys.executable,'-B',str(settings.ROOT/'bubble.py'),'chatgpt'],timeout=5)
 bubble.ensure('chatgpt')
 with socket.create_connection(('127.0.0.1',37463),6) as c:
  c.sendall(b'CONNECT example.test:443 HTTP/1.0\r\n\r\n')
  f=c.makefile('rb')
  assert b'200' in f.readline()
  while f.readline()!=b'\r\n':pass
  c.sendall(b'PING')
  assert f.read(4)==b'PONG'
 print('CONNECT OK',flush=True)
 service.workers['chatgpt'][1].kill()
 service.workers['chatgpt'][1].wait()
 service.tick()
 bubble.ensure('chatgpt')
 print('restart OK')
finally:service.shutdown('chatgpt')
