"""Offline proxy and subprocess routing checks for the shared Windows/macOS code.

Run on the build host with PYTHONPATH=. python -B tests/agents.py in Windows/.
Neither native Windows filtering nor sandbox-exec is simulated by this test.
"""
import contextlib, http.server, json, os, ssl, subprocess, tempfile, threading
from pathlib import Path
from unittest.mock import patch


class Proxy(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args):pass

    def do_GET(self):
        assert self.path=='/health'
        self.send_response(200,'BubbleZip '+self.server.revision.hex())
        self.end_headers()

    def do_CONNECT(self):
        assert self.path=='ipinfo.io:443'
        self.send_response(200)
        self.end_headers()
        with context.wrap_socket(self.connection,server_side=True) as sock:
            with sock.makefile('rb') as f:
                assert f.readline().startswith(b'GET /country ')
                http.client.parse_headers(f)
            sock.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\n'+self.server.country.encode())


def must_block(name):
    try:
        routes.command(name)
    except (ValueError, KeyError, OSError):
        return
    raise AssertionError('unsafe launch: '+name)


with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as stack:
    root=Path(tmp)
    os.environ.update(HOME=tmp,PROGRAMDATA=tmp)
    import agent_route as routes,route_guard as guard,service,settings
    assert len(set(settings.PROFILES.values()))==7
    for name in routes.HOSTS:
        assert set(routes.allowed_ports(name)) == ({settings.PROFILES[name]} if name!='t3' else set())
    for name in routes.AGENTS.values():
        assert routes.allowed_ports(name)==[settings.PROFILES[name]]
    key,cert=root/'key',root/'cert'
    subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1',
                    '-keyout',key,'-out',cert,'-subj','/CN=ipinfo.io',
                    '-addext','subjectAltName=DNS:ipinfo.io'],check=True,capture_output=True)
    context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert,key)
    os.environ['SSL_CERT_FILE']=str(cert)
    servers={}
    custom=root/'Другие программы с пробелами/Агенты'
    custom.mkdir(parents=True)
    for i,(command,profile) in enumerate(routes.AGENTS.items()):
        country='SG' if command=='agy' else 'DE'
        fallback=root/command
        fallback.write_text('#!/bin/sh\nexit 88\n')
        fallback.chmod(0o755)
        file=custom/command
        file.write_text('#!/bin/sh\nexit 0\n')
        file.chmod(0o755)
        line='socks5://127.0.0.1:'+str(24000+i)
        guard.pin(guard.identity(line),country,True)
        folder=settings.DATA/profile
        cfg=dict(settings.DEFAULT,country=country)
        cfg['client' if profile=='claude' else 'agent_cli']=str(file)
        settings.write(folder/'settings.json',json.dumps(cfg))
        settings.write(folder/'proxy',line)
        proxy=stack.enter_context(http.server.ThreadingHTTPServer(('127.0.0.1',0),Proxy))
        proxy.revision=service.revision(profile)
        proxy.country=country
        routes.PROFILES[profile]=proxy.server_port
        servers[command]=proxy
        threading.Thread(target=proxy.serve_forever,daemon=True).start()
        stack.callback(proxy.shutdown)
    os.environ['PATH']=tmp
    os.environ['HTTP_PROXY']='http://127.0.0.1:1'
    os.environ['ALL_PROXY']='http://127.0.0.1:2'
    routes.inject(os.environ,routes.snapshot())
    for name,profile in routes.AGENTS.items():
        exe,env=routes.command(name)
        assert Path(exe)==custom/name
        expected='http://127.0.0.1:'+str(servers[name].server_port)
        assert env['BUBBLE_PROFILE']==profile and env['PATH'].split(os.pathsep)[0]==tmp
        assert 'BUBBLE_AGENT_ROUTES' not in env
        assert all(env[k]==expected for k in ('http_proxy','HTTP_PROXY','HTTPS_PROXY','ALL_PROXY'))
        child=subprocess.check_output(['/usr/bin/printenv','HTTPS_PROXY'],env=env,text=True)
        assert child.strip()==expected
    (custom/'agy').rename(custom/'перенесён')
    must_block('agy')
    (custom/'перенесён').rename(custom/'agy')
    servers['codex'].country='FR'
    must_block('codex')
    servers['agy'].country='RU'
    must_block('agy')
    servers['claude'].revision=b'changed'
    must_block('claude')
    with patch.dict(os.environ,BUBBLE_AGENT_ROUTES='{}'):
        for name in routes.AGENTS:must_block(name)
print('Per-agent CONNECT, inherited proxy, changed country, RU, stale and missing profiles OK')
