"""Profile-local resolver and optional Xray adapter."""
import base64, json, os, re, secrets, socket, subprocess, sys, time, uuid
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit, parse_qs, unquote, quote
from ipaddress import ip_address

CORE=Path(__file__).with_name('xray.exe')
DEFAULT_DOH='https://9.9.9.9/dns-query'
def dns_args(url):
    url=url or DEFAULT_DOH
    u=urlsplit(url)
    if (u.scheme!='https' or not u.hostname or not u.path or u.username is not None
        or u.fragment or u.port==0 or any(c.isspace() for c in url)):
        raise ValueError('Укажите HTTPS-адрес DNS, например https://1.1.1.1/dns-query')
    if url==DEFAULT_DOH:
        return ['-u',url,'--fallback','https://149.112.112.112/dns-query']
    try: ip_address(u.hostname)
    except ValueError: return ['-u',url,'-b',DEFAULT_DOH]
    return ['-u',url]

def outbound(line):
    u=urlsplit(line)
    if not u.hostname or any(c.isspace() for c in u.netloc):
        raise ValueError
    account=unquote(u.username or '')
    endpoint=dict(address=u.hostname,port=u.port or 443)
    if u.port==0: raise ValueError
    if u.scheme in ('http','https','socks5'):
        if u.path not in ('','/') or u.query or u.fragment:
            raise ValueError('Для HTTPS-подписки нажмите «Серверы».')
        if not u.port: endpoint['port']={'http':80,'https':443,'socks5':1080}[u.scheme]
        if u.username is not None:
            endpoint['users']=[{'user':account,'pass':unquote(u.password or '')}]
        out=dict(protocol='socks' if u.scheme=='socks5' else 'http',settings=dict(servers=[endpoint]))
        if u.scheme=='https':
            out['streamSettings']=dict(security='tls',tlsSettings=dict(serverName=u.hostname,useSystemCA=True))
        return out
    if u.scheme!='vless' or not account or u.password is not None: raise ValueError
    q={k:v[0] for k,v in parse_qs(u.query).items()}
    net=q.get('type','tcp')
    security=q.get('security','none')
    if security not in ('none','tls','reality') or net not in ('tcp','raw','ws','grpc','xhttp','httpupgrade'):
        raise ValueError('Транспорт VLESS не поддерживается.')
    if q.get('allowInsecure') in ('1','true'):
        raise ValueError('Проверку сертификата отключать нельзя.')
    stream=dict(network=net,security=security)
    if security!='none':
        tls=dict(serverName=q.get('sni',u.hostname),fingerprint=q.get('fp','chrome'))
        if security=='reality':
            if not q.get('pbk'): raise ValueError
            tls.update(publicKey=q['pbk'],shortId=q.get('sid',''),spiderX=q.get('spx',''))
        elif q.get('alpn'): tls['alpn']=q['alpn'].split(',')
        stream[security+'Settings']=tls
    host=q.get('host',q.get('sni',u.hostname))
    path=q.get('path','/')
    if net=='ws':stream['wsSettings']=dict(path=path,host=host)
    elif net=='grpc':stream['grpcSettings']=dict(serviceName=q.get('serviceName',''),authority=q.get('authority',''),multiMode=q.get('mode')=='multi')
    elif net=='xhttp':stream['xhttpSettings']=dict(path=path,host=host,mode=q.get('mode','auto'))
    elif net=='httpupgrade':stream['httpupgradeSettings']=dict(path=path,host=host)
    elif q.get('headerType','none')!='none':raise ValueError('Заголовок TCP не поддерживается.')
    endpoint['users']=[dict(id=str(uuid.UUID(account)),encryption=q.get('encryption','none'),flow=q.get('flow',''))]
    return dict(protocol='vless',settings=dict(vnext=[endpoint]),streamSettings=stream)

def config(line,port,password):
    inbound=dict(listen='127.0.0.1',port=port,protocol='socks',
                 settings={'auth':'password','accounts':[{'user':'bubble','pass':password}]})
    return json.dumps(dict(log={'loglevel':'none'},inbounds=[inbound],outbounds=[outbound(line)])).encode()

def check(line):
    if not line.isprintable():raise ValueError('Проверьте ссылку.')
    try: data=config(line,12345,'test')
    except ValueError as exc:
        if str(exc).startswith(('Для ','Транспорт','Проверку','Заголовок')): raise
        raise ValueError('Некорректная ссылка VLESS или прокси.') from None
    if subprocess.run([CORE,'run','-test','-config','stdin:'],input=data,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),capture_output=True,timeout=6).returncode:
        raise ValueError('Xray не принял настройки сервера.')
    return line

@contextmanager
def adapter(secret,credentials):
    line=secret.read_text().strip().splitlines()[-1]
    if not line.startswith(('vless://','http://','https://','socks5://')):
        from urllib.parse import quote
        host,port,user,pwd=line.split(':',3)
        line=f'socks5://{quote(user,safe="")}:{quote(pwd,safe="")}@{host}:{port}'
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        port=s.getsockname()[1]
    password=secrets.token_hex(24)
    data=config(line,port,password)
    proc=subprocess.Popen([CORE,'run','-config','stdin:'],stdin=subprocess.PIPE,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),
                          stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        proc.stdin.write(data)
        proc.stdin.close()
        for _ in range(100):
            if proc.poll() is not None:raise RuntimeError('Xray startup failed')
            try:
                with socket.create_connection(('127.0.0.1',port),timeout=.1):break
            except OSError: time.sleep(.04)
        else: raise RuntimeError('Xray startup timed out')
        yield ('127.0.0.1',port,b'\x01\x06bubble'+bytes([len(password)])+password.encode())
    finally:
        if proc.poll() is None:proc.terminate()
        try:proc.wait(3)
        except subprocess.TimeoutExpired:proc.kill();proc.wait()

def servers(data):
    if len(data)>2097152:raise ValueError
    schemes=('vless://','socks5://','http://','https://')
    if b'://' not in data:
        raw=b''.join(data.removeprefix(b'\xef\xbb\xbf').split())
        data=base64.urlsafe_b64decode(raw+b'='*(-len(raw)%4))
    items=[]
    for line in data.decode('utf-8-sig').splitlines():
        line=line.strip()
        if not line.startswith(schemes):continue
        try:
            u=urlsplit(line)
            label=''.join(c for c in unquote(u.fragment) if c.isprintable()).strip()
            if u.scheme!='vless':
                line=line.partition('#')[0]
            elif u.fragment and not u.fragment.isascii():
                # Keep the visible name in Unicode, even on legacy Windows code pages.
                line=line.partition('#')[0]+'#'+quote(u.fragment,safe='%')
            if not line.isprintable():continue
            outbound(line)
            label=label or u.hostname+(':'+str(u.port) if u.port else '')
            items.append([str(len(items)+1)+' · '+label[:120],line])
        except ValueError:continue
    return items

if __name__=='__main__':
    import urllib.request,gzip
    class SecureRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,req,fp,code,msg,headers,newurl):
            if urlsplit(newurl).scheme!='https':raise ValueError
            return super().redirect_request(req,fp,code,msg,headers,newurl)
    try:
        url=sys.stdin.buffer.readline().decode('utf-8').strip()
        if urlsplit(url).scheme!='https':raise ValueError
        opener=urllib.request.build_opener(SecureRedirect())
        opener.addheaders=[('User-Agent','v2rayN/7 BubbleZip')]
        with opener.open(url,timeout=12) as res:
            body=gzip.GzipFile(fileobj=res) if res.headers.get('Content-Encoding','').lower()=='gzip' else res
            print(json.dumps(servers(body.read(2097153))))
    except Exception:sys.exit(1)
