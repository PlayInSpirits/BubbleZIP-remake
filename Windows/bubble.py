"""One loopback CONNECT broker per profile. No direct outbound fallback."""
import http.client, http.server, ipaddress, select, socket, ssl, struct, subprocess, sys, time
from urllib.parse import urlsplit
from settings import *
from connection import adapter, DEFAULT_DOH

python=ROOT/'runtime/python.exe'
hidden=getattr(subprocess,'CREATE_NO_WINDOW',0)
def current(name):
    try:
        with socket.create_connection(('127.0.0.1',profile_port(name)),.45) as s:
            s.sendall(b'GET /health HTTP/1.0\r\n\r\n')
            from service import revision
            rev=revision(name)
            return bool(rev and b'200 BubbleZip '+rev.hex().encode() in s.makefile('rb').readline(200))
    except OSError:return False

def running(name):
    if not (DATA/name).is_dir():return False
    from PyQt6.QtCore import QLockFile
    lock=QLockFile(str(DATA/name/'client.lock'))
    lock.setStaleLockTime(0)
    if lock.tryLock(0):
        lock.unlock()
        return False
    return True

def ensure(name):
    for i in range(70):
        if current(name):return
        time.sleep(.15)
    raise ValueError('Bubble не отвечает. Проверьте службу BubbleZipEngine и настройки профиля.')

def exact(s,n):
    buf=b''
    while len(buf)<n:
        chunk=s.recv(n-len(buf))
        if not chunk:raise ConnectionError()
        buf+=chunk
    return buf

def via(proxy,host,port):
    h,p,auth=proxy
    s=socket.create_connection((h,p),10)
    try:
        s.sendall(b'\x05\x01\x02')
        if exact(s,2)!=b'\x05\x02':raise ConnectionError()
        s.sendall(auth)
        if exact(s,2)!=b'\x01\x00':raise ConnectionError()
        try:
            ip=ipaddress.ip_address(host)
            addr=bytes([1 if ip.version==4 else 4])+ip.packed
        except ValueError:
            name=host.encode('idna')
            addr=bytes([3,len(name)])+name
        s.sendall(b'\x05\x01\x00'+addr+struct.pack('!H',port))
        reply=exact(s,4)
        if reply[:2]!=b'\x05\x00':raise ConnectionError()
        size=exact(s,1)[0] if reply[3]==3 else {1:4,4:16}[reply[3]]
        exact(s,size+2)
        return s
    except Exception:
        s.close()
        raise

def resolve(proxy,url,host):
    if not url:return host
    try:return str(ipaddress.ip_address(host))
    except ValueError:pass
    import dns.message,dns.rdatatype
    u=urlsplit(url)
    q=dns.message.make_query(host+'.' if not host.endswith('.') else host,'A')
    conn=http.client.HTTPSConnection(u.hostname,u.port or 443,timeout=12)
    with via(proxy,u.hostname,u.port or 443) as raw:
        conn.sock=ssl.create_default_context().wrap_socket(raw,server_hostname=u.hostname)
        try:
            conn.request('POST',u.path+('?'+u.query if u.query else ''),q.to_wire(),
                         {'Content-Type':'application/dns-message','Accept':'application/dns-message'})
            r=conn.getresponse()
            if r.status!=200:raise ConnectionError()
            answer=dns.message.from_wire(r.read(65536))
            if not q.is_response(answer):raise ConnectionError()
            return answer.resolve_chaining().answer[0].address
        finally:conn.close()

class Handler(http.server.BaseHTTPRequestHandler):
    rbufsize=0
    def log_message(self,*args):pass
    def do_GET(self):
        if self.path!='/health':return self.send_error(405)
        self.send_response(200,'BubbleZip '+self.server.revision.hex())
        self.end_headers()
    def do_CONNECT(self):
        try:
            u=urlsplit('//'+self.path)
            if not u.hostname or not u.port or u.username:raise ValueError()
            target=resolve(self.server.proxy,self.server.doh,u.hostname)
            remote=via(self.server.proxy,target,u.port)
        except Exception as exc:
            if os.name=='nt':
                from diagnostics import event
                event('broker',f'{self.server.server_port}: CONNECT {type(exc).__name__}, errno={getattr(exc,"errno",None)}',True)
            return self.send_error(502)
        with remote:
            self.send_response(200,'Connection established')
            self.end_headers()
            pair=[remote,self.connection]
            remote.settimeout(45)
            self.connection.settimeout(45)
            while True:
                ready=select.select(pair,[],[],900)[0]
                if not ready:return
                for s in ready:
                    data=s.recv(65536)
                    if not data:return
                    pair[1-pair.index(s)].sendall(data)

class Server(http.server.ThreadingHTTPServer):
    allow_reuse_address=False
    def handle_error(self,*args):pass

def serve(name):
    from job import contain
    job=contain()
    state=profile_paths(name)[0]
    cfg=read(state)
    validate(cfg)
    from route_guard import identity,pin
    pin(identity((state/'proxy').read_text().strip().splitlines()[-1]),cfg['country'])
    from service import revision
    rev=revision(name)
    with adapter(state/'proxy',None) as proxy,Server(('127.0.0.1',profile_port(name)),Handler) as server:
        server.proxy=proxy
        server.doh=cfg.get('doh',DEFAULT_DOH)
        server.revision=rev
        server.timeout=1
        while revision(name)==rev:
            server.handle_request()
            with socket.create_connection(proxy[:2],timeout=2):pass

if __name__=='__main__':
    try:serve(sys.argv[1])
    except Exception as exc:
        if os.name=='nt':
            from diagnostics import event
            event('broker',f'{sys.argv[1]}: {type(exc).__name__}, errno={getattr(exc,"errno",None)}',True)
        raise
