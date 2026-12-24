"""Executed only inside selected Sandboxie box. Refuse direct TCP/UDP."""
import os,sys,http.client,socket,ssl,json
from guard import require

def direct_denied():
    for family,ip in [(socket.AF_INET,'1.1.1.1'),(socket.AF_INET6,'2606:4700:4700::1111')]:
        for typ in (socket.SOCK_STREAM,socket.SOCK_DGRAM):
            with socket.socket(family,typ) as s:
                s.settimeout(3)
                try:
                    if typ==socket.SOCK_STREAM:s.connect((ip,443))
                    else:s.sendto(b'B',(ip,53))
                except OSError as exc:
                    code=getattr(exc,'winerror',None)
                    if code==10013:continue
                    if family==socket.AF_INET6 and code in (10047,10051,10049):continue
                    return 14
                return 12
    return 47

def main():
    require()
    status=direct_denied()
    if status!=47:return status
    if sys.argv[1]=='local':
        os.environ.pop('BUBBLE_PROFILE',None)
        from agent_route import verify_exit
        try:
            rows=json.loads(bytes.fromhex(sys.argv[2]).decode())
            for row in rows.values():verify_exit(row['port'],row['country'],row['token'])
        except (OSError,ValueError,TypeError,KeyError,http.client.HTTPException):return 13
        return 47
    port=int(sys.argv[1])
    c=http.client.HTTPSConnection('127.0.0.1',port,timeout=14,context=ssl.create_default_context())
    c.set_tunnel('ipinfo.io',443);c.request('GET','/country')
    r=c.getresponse()
    return 47 if r.status==200 and r.read(64).strip()==sys.argv[2].encode() else 13

if __name__=='__main__':sys.exit(main())
