"""Executed only inside the selected Sandboxie box."""
import ctypes,sys,http.client,socket,ssl
from guard import require
require()
port=int(sys.argv[1])
for family,ip in [(socket.AF_INET,'1.1.1.1'),(socket.AF_INET6,'2606:4700:4700::1111')]:
    with socket.socket(family,socket.SOCK_STREAM) as s:
        s.settimeout(3)
        try:s.connect((ip,443))
        except OSError as exc:
            if exc.winerror==10013:continue
            if family==socket.AF_INET6 and exc.winerror in (10047,10051,10049):continue
            sys.exit(14)
        sys.exit(12)
c=http.client.HTTPSConnection('127.0.0.1',port,timeout=14,context=ssl.create_default_context())
c.set_tunnel('ipinfo.io',443)
c.request('GET','/country')
r=c.getresponse()
if r.status!=200 or r.read(64).strip()!=sys.argv[2].encode():sys.exit(13)
# Return a specific code so a launcher that reports only its own success fails closed.
sys.exit(47)
