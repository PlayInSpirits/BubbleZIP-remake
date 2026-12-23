"""Rootless offline fixture for the BubbleZip launchers.

The test has only loopback and an empty /home. The temporary CA is bound inside
that namespace only. No account, external server or real proxy is involved.
"""
from pathlib import Path
import contextlib
import json
import os
import socket
import ssl
import subprocess as sp
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

home = Path.home()
custom = home/'Другие программы с пробелами/Агенты'
agents = {'antigravity':'agy', 'chatgpt':'codex', 'claude':'claude'}
script = Path(__file__).resolve()
panel = home/'.local/opt/bubblezip-panel'
fixture = Path('/tmp/fixture')
vless_id = '11111111-2222-4333-8444-555555555555'
urls = ['socks5://127.0.0.1:20701','http://127.0.0.1:20702',
        'https://127.0.0.1:20703',
        'vless://'+vless_id+'@127.0.0.1:20704?security=none&type=tcp#demo']


urls.extend(f'socks5://127.0.0.1:{port}' for port in (20705,20706,20707))


def sandbox():
    with tempfile.TemporaryDirectory() as work:
        w=Path(work)
        sp.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1',
                '-keyout',w/'key','-out',w/'crt','-subj','/CN=offline.test',
                '-addext','subjectAltName=IP:1.1.1.1,IP:127.0.0.1'], check=True, capture_output=True)
        ca=Path('/etc/ssl/certs/ca-certificates.crt').resolve()
        runtime='/run/user/'+str(os.getuid())
        cmd=['/usr/bin/bwrap','--die-with-parent','--unshare-user','--unshare-net','--unshare-ipc',
             '--unshare-pid','--cap-add','CAP_NET_ADMIN','--ro-bind','/','/','--proc','/proc','--dev-bind','/dev','/dev',
             '--tmpfs','/dev/shm','--tmpfs','/run','--tmpfs','/tmp','--tmpfs',home,
             '--ro-bind',w,fixture,'--ro-bind',w/'crt',ca,
             '--ro-bind',script.parents[1]/'BubbleZip/app',panel,'--ro-bind',script,'/tmp/test.py',
             '--perms','0700','--dir',runtime,'--chdir','/tmp',
             '/bin/sh','-ec','ip addr add 1.1.1.1/32 dev lo; exec setpriv --inh-caps=-all --ambient-caps=-all /usr/bin/python -B /tmp/test.py --inside']
        return sp.run(cmd, env={'PATH':'/usr/bin:/bin','HOME':str(home),'USER':home.name,
            'DEBUG_PROXY':os.environ.get('DEBUG_PROXY',''),'LC_ALL':'C.UTF-8','QT_QPA_PLATFORM':'offscreen','XDG_RUNTIME_DIR':runtime},timeout=150).returncode


class Trace(BaseHTTPRequestHandler):
    def do_POST(self):self.do_GET()
    def do_GET(self):
        if self.path.startswith('/repo.git'):
            path,_,query=self.path.partition('?')
            env=dict(os.environ,GIT_PROJECT_ROOT=str(home),GIT_HTTP_EXPORT_ALL='1',PATH_INFO=path,QUERY_STRING=query,REQUEST_METHOD=self.command,CONTENT_TYPE=self.headers.get('Content-Type',''),CONTENT_LENGTH=self.headers.get('Content-Length','0'),REMOTE_USER='test')
            proc=sp.run(['git','http-backend'],input=self.rfile.read(int(env['CONTENT_LENGTH'])),env=env,capture_output=True,check=True)
            self.send_response_only(200);self.send_header('Content-Length',str(len(proc.stdout.split(b'\r\n\r\n',1)[1])));self.flush_headers()
            self.wfile.write(proc.stdout)
            print('git',self.command,self.server.answer,flush=True)
            return
        if self.path=='/skill':
            print('skill',self.server.answer,flush=True)
        country,ip=self.server.answer
        body=f'loc={country}\nip={ip}\ncolo=LAB\n'.encode()
        if self.path=='/subscription':
            body=self.server.subscription
        self.send_response(200)
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def log_message(self,*a):
        pass


@contextlib.contextmanager
def local_proxies():
    servers=[]
    inbounds=[]
    outbounds=[]
    rules=[]
    sslctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    sslctx.load_cert_chain(fixture/'crt',fixture/'key')
    for n, proto in enumerate(['socks','http','http','vless']):
        http=ThreadingHTTPServer(('1.1.1.1' if n==3 else '127.0.0.1',0),Trace)
        http.socket=sslctx.wrap_socket(http.socket,server_side=True)
        http.answer=[['DE','8.8.8.8'],['DE','8.8.4.4'],['SG','9.9.9.9'],['FR','1.0.0.1']][n]
        threading.Thread(target=http.serve_forever,daemon=True).start()
        servers.append(http)
        name='mock'+str(n)
        inbound=dict(tag=name,listen='127.0.0.1',port=20701+n,protocol=proto,settings={})
        if n==2:
            inbound['streamSettings']=dict(security='tls',tlsSettings=dict(alpn=['http/1.1'],certificates=[
                dict(certificateFile=str(fixture/'crt'),keyFile=str(fixture/'key'))]))
        if n==3:
            inbound['settings']=dict(clients=[dict(id=vless_id)],decryption='none')
        inbounds.append(inbound)
        outbounds.append(dict(tag=name,protocol='freedom',settings=dict(redirect=f'{http.server_address[0]}:{http.server_port}')))
        tags=[name]
        if n>0:
            tags.append(name+'-socks')
            inbounds.append(dict(tag=tags[-1],listen='127.0.0.1',port=20704+n,protocol='socks',settings={}))
        rules.append(dict(type='field',inboundTag=tags,outboundTag=name))
    cfg=dict(log={'loglevel':'debug' if os.environ.get('DEBUG_PROXY') else 'error'},inbounds=inbounds,outbounds=outbounds,routing=dict(rules=rules))
    proc=sp.Popen([panel/'xray','run','-config','stdin:'],stdin=sp.PIPE,stdout=None if os.environ.get('DEBUG_PROXY') else sp.DEVNULL)
    proc.stdin.write(json.dumps(cfg).encode())
    proc.stdin.close()
    try:
        for i in range(60):
            assert proc.poll() is None, 'fixture failed to start'
            with socket.socket() as test:
                if test.connect_ex(('127.0.0.1',20704))==0:
                    break
            time.sleep(.05)
        yield servers
    finally:
        proc.terminate()
        proc.wait(timeout=4)
        for server in servers:
            server.server_close()


def save(profile, number, expected, ok=True):
    script="import sys; sys.path.insert(0,sys.argv[1]); import actions; print(actions.checked_save()['country'])"
    draft=dict(line=urls[number],config=dict(doh='',language='en-SG',country='SG',zone='Asia/Singapore'))
    if profile in agents:
        draft['config']['client' if profile=='claude' else 'agent_cli']=str(custom/agents[profile])
    p=sp.run(['/usr/bin/python','-B','-c',script,str(panel),profile],
             input=json.dumps(draft),text=True,capture_output=True,timeout=45)
    if ok:
        if p.returncode:
            sp.run(['/usr/bin/python','-B',panel/'bubble.py','inspect'],
                   env=dict(os.environ,BUBBLE_PROFILE=profile),
                   text=True,input=json.dumps(dict(line=urls[number],doh='')))
        assert p.returncode==0 and p.stdout.strip()==expected,(p.stdout,p.stderr)
    else:
        assert p.returncode!=0 and expected in p.stderr,p.stderr
    print(profile,urls[number].split(':')[0], 'accepted' if ok else 'blocked', expected,flush=True)


def check_launch(profile,ok=True):
    p=sp.run(['/usr/bin/python','-B',panel/'bubble.py','cli','/usr/bin/echo','ran'],
             env=dict(os.environ,BUBBLE_PROFILE=profile),capture_output=True,text=True,timeout=32)
    assert (p.returncode==0)==ok and ('ran' in p.stdout)==ok,(p.returncode,p.stdout,p.stderr)
    print(profile,'CLI guard','allowed' if ok else 'blocked',flush=True)

def herdr_command(profile,shell):
    client=home/'herdr-test'
    client.write_text('#!/bin/bash\nset -eu\n'+shell)
    client.chmod(0o755)
    folder=home/'.local/share'/('bubblezip-'+profile)
    folder.mkdir(exist_ok=True,parents=True)
    (folder/'desktop-path').write_text(str(client))
    return [sys.executable,'-B',panel/'herdr_host.py','--host',profile]


def check_routes(profile,shell,starts=0):
    p=sp.run(herdr_command(profile,shell),capture_output=True,text=True,timeout=45)
    assert p.returncode==0 and p.stdout.count('started ')==starts,(profile,p.returncode,p.stdout,p.stderr)
    print(profile, 'agent launches:',starts, flush=True)


def check_disconnect(profile):
    # The fixture has its own PID namespace. Only target this launcher's child TUN.
    marker=home/'ready'
    release=home/'resume'
    shell="""
        export PARENT_NET="$(readlink /proc/self/ns/net)"
        agy disconnect
        ! ip route get 1.1.1.1 >/dev/null 2>&1 || exit 1
    """
    with sp.Popen(herdr_command(profile,shell),
                  stdout=sp.PIPE,stderr=sp.PIPE,text=True) as proc:
        try:
            for i in range(250):
                if marker.exists() or proc.poll() is not None:break
                time.sleep(.05)
            assert marker.is_file()
            pids=Path('/proc',str(proc.pid),'task',str(proc.pid),'children').read_text().split()
            # Agent tunnels are started in isolated Python mode (-I).
            ids=[int(pid) for pid in pids if b'-I\x00-B\x00'+os.fsencode(panel/'tunnel.py')+b'\x00' in Path('/proc',pid,'cmdline').read_bytes()]
            assert len(ids)==1,ids
            os.kill(ids[0],9)
            release.touch()
            out,err=proc.communicate(timeout=20)
            assert proc.returncode==0 and 'isolated after disconnect' in out,(out,err)
            print(profile,'agent lost tunnel, parent still offline',flush=True)
        finally:
            if proc.poll() is None:proc.kill()


def check_menu(servers):
    """Use the packaged panel and HTTPS reader. Save through the real country check,
    without touching the workstation's systemd or desktop shortcuts."""
    import base64
    sys.path.insert(0,str(panel))
    import gui,connection
    from settings import menu_path
    from PyQt6.QtCore import QEventLoop, QTimer
    app=gui.QApplication([])
    gui.icon=gui.QIcon(str(panel/'icon.svg'))
    gui.current=lambda _:False
    gui.QMessageBox.question=lambda *a:gui.QMessageBox.StandardButton.Yes
    gui.QInputDialog.getItem=lambda *a:('Antigravity',True)
    address='https://127.0.0.1:'+str(servers[0].server_port)+'/subscription'
    nodes=[urls[2]+'#Сингапур',urls[0]+'#Германия',urls[1]+'#Германия',urls[3]]
    nodes.extend('vless://'+vless_id+'@127.0.0.1:'+str(30000+i)+'#Берлин '+str(i) for i in range(150))
    payload=('\n'.join(nodes+['bad://host','vless://bad@host',''])+'\n').encode()
    servers[0].subscription=base64.urlsafe_b64encode(payload).rstrip(b'=')
    assert len(connection.servers(payload))==len(nodes)
    assert connection.servers(payload)==connection.servers(servers[0].subscription)
    try:connection.servers(b'x'*2097153)
    except ValueError:pass
    else:raise AssertionError('Oversize subscription accepted')
    w=gui.Panel()
    w.show()
    for active,expected in [(True,'BubbleZip  ●  Bubble работает'),(False,'BubbleZip  ○  Bubble не запущен')]:
        gui.current=lambda _:active
        w.refresh()
        assert w.tray.toolTip()==expected
    def click(button,ok=True):
        loop=QEventLoop()
        timer=QTimer()
        timer.setSingleShot(True)
        timer.timeout.connect(loop.quit)
        timer.start(50000)
        w.job.finished.connect(loop.quit)
        button.click()
        if w.job.state()!=gui.QProcess.ProcessState.NotRunning:loop.exec()
        assert timer.isActive(), 'Operation timed out'
        w.job.finished.disconnect(loop.quit)
        if ok:assert not w.job.exitCode(),w.note.text()
        app.processEvents()
    class CheckedJob(gui.QProcess):
        def start(self,program,args):
            if args[1]==str(panel/'actions.py'):
                assert args[2]=='save'
                script="import sys; sys.path.insert(0,sys.argv[1]); import actions; print(actions.checked_save()['country'])"
                args=['-B','-c',script,str(panel),args[3]]
            super().start(program,args)
    w.job=CheckedJob(w)
    w.job.finished.connect(w.finished)
    w.proxy.setText(address)
    click(w.nodes)
    box=w.picker.combo
    assert w.picker.isVisible() and box.count()==len(nodes),w.note.text()
    assert box.currentIndex()==-1 and not w.picker.line()
    w.savebtn.click()
    assert 'Выберите сервер' in w.note.text()
    box.lineEdit().setText('Германия')
    box.completer().setCompletionPrefix('германия')
    assert box.completer().completionCount()==2
    assert not w.picker.line()
    box.setCurrentIndex(0)
    assert w.picker.line()==urls[2]
    selected={}
    for i,name in enumerate(gui.CLIENTS):
        if name in gui.LOCAL_HOSTS:continue
        w.selector.setCurrentIndex(i)
        if i:
            w.copybtn.click()
            assert box.count()==len(nodes) and w.proxy.text()==address
        k=[0,1,2,3,2][i]
        box.setCurrentIndex(k)
        assert w.picker.line()==urls[[2,0,1,3][k]]
        w.client.clear()
        w.lang.setCurrentText('ru-RU')
        if i==1:w.zone.setCurrentText('Etc/UTC')
        click(w.savebtn)
        assert w.lang.currentText()=='ru-RU'
        if i==0:assert w.zone.currentText()=='Asia/Singapore'
        if i==1:assert w.zone.currentText()=='Etc/UTC'
        assert w.ready() and w.country.text()==['SG','DE','DE','FR'][k],w.note.text()
        assert menu_path(w.state).stat().st_mode & 0o077==0
        assert address not in (w.state/'settings.json').read_text()
        assert w.secret.read_text()==w.picker.line()
        selected[name]=w.picker.line()
    for label in ('Herdr App','Herdr TUI'):
        w.selector.setCurrentText(label)
        assert not w.netbox.isVisible() and w.routes.isVisible()
        w.client.setText(str(home/'herdr-test'))
        w.savebtn.click()
        assert not w.dirty(), w.note.text()
    w.hide()
    w=gui.Panel()
    w.show()
    for i,name in enumerate(gui.CLIENTS):
        if name in gui.LOCAL_HOSTS:continue
        w.selector.setCurrentIndex(i)
        assert w.proxy.text()==address and w.picker.line()==selected[name]
        assert w.picker.combo.count()==len(nodes) and w.nodes.text()=='Обновить'
    for label in ('Herdr App','Herdr TUI'):
        w.selector.setCurrentText(label)
        assert w.client.text()==str(home/'herdr-test')
    w.selector.setCurrentIndex(0)
    servers[0].subscription='\n'.join(reversed(nodes)).encode()
    click(w.nodes)
    assert w.picker.line()==urls[2] and w.picker.combo.currentIndex()==len(nodes)-1
    servers[0].subscription=b'broken'
    click(w.nodes,False)
    assert w.picker.line()==urls[2] and w.picker.combo.count()==len(nodes)
    servers[0].subscription=nodes[1].encode()
    click(w.nodes)
    assert not w.picker.line() and w.picker.combo.currentIndex()==-1 and w.dirty()
    assert w.secret.read_text()==urls[2]
    w.picker.combo.setCurrentIndex(0)
    w.selector.setCurrentIndex(2)
    assert w.picker.line()==selected['chatgpt']
    w.selector.setCurrentIndex(0)
    assert w.picker.line()==urls[0] and w.picker.combo.count()==1
    w.proxy.setText(urls[0])
    assert not w.picker.isVisible() and w.picker.line()==urls[0]
    w.job=CheckedJob(w)
    w.job.finished.connect(w.finished)
    click(w.savebtn)
    assert not menu_path(w.state).exists()
    w.hide()
    print('DE and SG timezone change, explicit time zone and language preserved OK',flush=True)
    print('HTTPS subscription, 154 servers, 3 saved profiles, search, restore, update, removal and direct replacement OK',flush=True)



def check_t3_parent():
    """Real T3 host entry, real Bubble broker, fake desktop/provider CLIs; no external network."""
    import shutil
    gcc=shutil.which('cc')
    if not gcc:raise RuntimeError('Для интеграционного теста T3 нужен системный cc.')
    directory=home/'Тестовый T3 Desktop'
    (directory/'resources').mkdir(parents=True,exist_ok=True)
    (directory/'resources/app.asar').write_bytes(b'fixture')
    code=directory/'test.c'
    code.write_text('#include <unistd.h>\nint main(void){execl("/bin/bash","bash","-eu",'
                    '"'+str(directory/'check.sh')+'",(char*)0);return 1;}\n')
    exe=directory/'t3code'
    sp.run([gcc,str(code),'-o',str(exe)],check=True)
    (directory/'check.sh').write_text("""set -euo pipefail
export PARENT_NET="$(readlink /proc/self/ns/net)"
test "$(ip -o link show | wc -l)" = 1
! ip route get 192.0.2.1 >/dev/null 2>&1 || exit 1
! ip -6 route get 2001:db8::1 >/dev/null 2>&1 || exit 1
! test -e /run/bubble.sock
if curl -qfsS --max-time 3 https://1.1.1.1/skill;then exit 1;fi
if git -C "$HOME/project" push https://1.1.1.1/repo.git HEAD:refs/heads/t3; then exit 1;fi

for x in codex claude agy; do test "$(command -v "$x")" = "/run/bubble-bin/$x"; done
/run/bubble-bin/codex ip 8.8.8.8 t3 & a=$!
/run/bubble-bin/claude ip 8.8.4.4 t3 & b=$!
/run/bubble-bin/agy ip 9.9.9.9 t3 & c=$!
wait "$a" && wait "$b" && wait "$c" || exit 1
echo 'T3 mock desktop and all three agents verified'
""")
    runtime=Path(os.environ['XDG_RUNTIME_DIR'])
    with socket.socket(socket.AF_UNIX) as wayland:
        wayland.bind(str(runtime/'wayland-fixture'));wayland.listen()
        result=sp.run([sys.executable,'-B',str(panel/'t3_host.py'),'--desktop',str(exe)],
                       env=dict(os.environ,WAYLAND_DISPLAY='wayland-fixture'),
                       text=True,capture_output=True,timeout=60)
    if result.returncode or 'T3 mock desktop and all three agents verified' not in result.stdout:
        raise AssertionError('T3 integration failed: '+result.stderr[-1800:])

def inside():
    assert Path.home().is_mount() and not (home/'.codex').exists()
    assert [name for _,name in socket.if_nameindex()]==['lo']
    assert not (home/'.local/state/bubblezip-routes').exists()
    # A test-only address inside the private network, never a host route.
    assert '1.1.1.1/32' in sp.check_output(['ip','-br','addr','show','dev','lo'],text=True)
    bin_dir = home/'.local/bin'
    sp.run(['git','init','-q','--bare',home/'repo.git'],check=True)
    sp.run(['git','init','-q',home/'project'],check=True)
    sp.run(['git','-C',home/'project','-c','user.name=Test','-c','user.email=test@example.invalid','commit','-q','--allow-empty','-m','test'],check=True)
    bin_dir.mkdir(parents=True)
    for name, profile, country in [('agy','antigravity','SG'),('codex','chatgpt','DE'),('claude','claude','DE')]:
        custom.mkdir(parents=True,exist_ok=True)
        fallback=bin_dir/name
        fallback.write_text('#!/bin/sh\nexit 88\n')
        fallback.chmod(0o755)
        file=custom/name
        file.write_text('''#!/bin/bash
set -eu
test "$(dirname "$0")" = "$HOME/Другие программы с пробелами/Агенты"
echo "started $0 $BUBBLE_PROFILE"
test "$BUBBLE_PROFILE" = ''' + profile + '''
test "$PARENT_NET" != "$(readlink /proc/self/ns/net)"
ip route get 1.1.1.1 | grep -q bubble0
trace=$(bash -ec 'curl -q -fsS --noproxy "*" --max-time 4 https://1.1.1.1/cdn-cgi/trace')
grep -Fx loc='''+country+''' <<<"$trace"
if [[ "${1:-}" = ip ]]; then
grep -Fx "ip=$2" <<<"$trace"
curl -qfsS https://1.1.1.1/skill | grep -Fx "ip=$2"
git -C "$HOME/project" push https://1.1.1.1/repo.git "HEAD:refs/heads/$3-$BUBBLE_PROFILE"
fi
if [[ "${1:-}" = disconnect ]]; then
    touch "$HOME/ready"
    until [ -e "$HOME/resume" ]; do sleep .05; done
    sleep .25
    bash -ec '
        for url in https://1.1.1.1/cdn-cgi/trace https://[2606:4700:4700::1111]/; do
            if curl -q -fsS --noproxy "*" --max-time 2 "$url" >/dev/null 2>&1; then exit 1; fi
        done
        ! ip route get 1.1.1.1 >/dev/null 2>&1 || exit 1
        if timeout 4 getent ahostsv4 offline-check.invalid; then exit 1; fi
        echo isolated after disconnect
    '
fi
''')
        file.chmod(0o755)
    with local_proxies() as servers:
        os.environ['WAYLAND_DISPLAY']='wayland-test'
        os.environ['PATH']=str(bin_dir)+':/usr/bin:/bin'
        display=socket.socket(socket.AF_UNIX)
        display.bind(str(Path(os.environ['XDG_RUNTIME_DIR'])/'wayland-test'))
        display.listen()
        foot=bin_dir/'foot'
        foot.write_text('#!/bin/sh\nexec "$@"\n')
        foot.chmod(0o755)
        check_routes('herdr','if codex || claude || agy; then exit 1; fi')
        for profile in ('herdr','herdrcli'):
            check_launch(profile,False)
        save('chatgpt',0,'DE')
        check_launch('chatgpt')
        servers[0].answer=['FR','8.8.8.8']
        check_launch('chatgpt',False)
        save('chatgpt',0,'изменилась',False)
        check_routes('herdrcli','if codex; then exit 1; fi')
        servers[0].answer=['DE','8.8.8.8']
        save('claude',1,'DE')
        save('antigravity',2,'SG')
        save('chatgpt',3,'FR')
        save('chatgpt',0,'DE')
        save('claude',4,'DE')
        save('antigravity',5,'SG')
        check_t3_parent()
        for profile in ('herdr','herdrcli'):
            check_routes(profile,'export TEST_HOST='+profile+"""
                export PARENT_NET="$(readlink /proc/self/ns/net)"
                test "$(ip -o link show | wc -l)" = 1
                if curl -qfsS --max-time 3 https://1.1.1.1/skill;then exit 1;fi
                if git -C "$HOME/project" push https://1.1.1.1/repo.git HEAD:refs/heads/host;then exit 1;fi
                codex ip 8.8.8.8 "$TEST_HOST" & a=$!
                claude ip 8.8.4.4 "$TEST_HOST" & b=$!
                agy ip 9.9.9.9 "$TEST_HOST" & c=$!
                wait "$a" && wait "$b" && wait "$c" || exit 1
            """,starts=3)
        refs=sp.check_output(['git','-C',home/'repo.git','branch','--format=%(refname:short)'],text=True).split()
        print('push results:',refs)
        assert sorted(refs)==sorted(host+'-'+agent for host in ('t3','herdr','herdrcli') for agent in agents)
        check_disconnect('herdr')
        (custom/'agy').rename(custom/'перенесён')
        check_routes('herdr','if agy; then exit 1; fi')
        (custom/'перенесён').rename(custom/'agy')
        save('claude',0,'DE')
        save('antigravity',0,'DE')
        servers[0].answer=['RU','8.8.8.8']
        save('chatgpt',0,'РФ',False)
        servers[0].answer=['DE','8.8.8.8']
        check_menu(servers)
        check_routes('herdr', 'test -z "$(ls -A "$HOME/.local/state/bubblezip-subscriptions")"')
        display.close()
        print('offline scenarios passed')


if __name__=='__main__':
    if len(sys.argv)==1: sys.exit(sandbox())
    inside()
