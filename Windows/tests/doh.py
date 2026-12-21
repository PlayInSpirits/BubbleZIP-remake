"""Loopback HTTP CONNECT and HTTPS DNS fixture. Pass certificate and key for dns.example."""
import ssl,sys,tempfile,socket,threading,os
from pathlib import Path
import dns.message,dns.rrset
import bubble,connection
listener=socket.socket()
listener.bind(('127.0.0.1',0))
listener.listen()
listener.settimeout(15)
os.environ['SSL_CERT_FILE']=sys.argv[1]
ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
ctx.load_cert_chain(sys.argv[1],sys.argv[2])
def serve():
    for i in [1,2]:
        sock,_=listener.accept()
        sock.settimeout(8)
        head=b''
        while not head.endswith(b'\r\n\r\n'):head+=bubble.exact(sock,1)
        assert head.startswith(b'CONNECT dns.example:443 ')
        sock.sendall(b'HTTP/1.1 200 OK\r\n\r\n')
        with ctx.wrap_socket(sock,server_side=True) as tls:
            f=tls.makefile('rb')
            assert f.readline().startswith(f'POST /dns{i} '.encode())
            headers=bubble.http.client.parse_headers(f)
            q=dns.message.from_wire(f.read(int(headers['Content-Length'])))
            r=dns.message.make_response(q)
            r.answer.append(dns.rrset.from_text('example.test.',60,'IN','A',f'192.0.2.{i}'))
            data=r.to_wire()
            tls.sendall(f'HTTP/1.1 200 OK\r\nContent-Type: application/dns-message\r\nContent-Length: {len(data)}\r\n\r\n'.encode()+data)
t=threading.Thread(target=serve,daemon=True)
t.start()
with tempfile.TemporaryDirectory() as d:
    p=Path(d)/'proxy'
    p.write_text('http://127.0.0.1:'+str(listener.getsockname()[1]))
    with connection.adapter(p,None) as proxy:
        assert bubble.resolve(proxy,'','example.test')=='example.test'
        for i in [1,2]:
            result=bubble.resolve(proxy,f'https://dns.example/dns{i}','example.test')
            print(result)
            assert result==f'192.0.2.{i}'
