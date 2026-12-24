"""Simulate Sandboxie configuration commands without touching Windows."""
import os,tempfile,sys
tmp=tempfile.TemporaryDirectory()
os.environ["PROGRAMDATA"]=tmp.name
import sandbox as s
values={(s.box('claude'),'UseRuleSpecificity'): ['y']}
def ini(op,section,key,*args):
    k=(section,key)
    if op=='query':return values.get(k,[])
    if op=='set':values[k]=list(args)
    elif op=='append':values[k]+=args
    else:raise AssertionError(op)
s.ini=ini
s.subprocess.run=lambda *a,**kw:None
s.local_drives=lambda:['C:\\','D:\\','F:\\']
for disks in [False,True,False]:
    sys.argv=['sandbox.py']+(['--disks'] if disks else [])
    s.configure()
    for profile in s.PROFILES:
        b=s.box(profile)
        assert values.get((b,'OpenFilePath'),[])==(s.local_drives() if disks else [])
        assert values[b,'UseRuleSpecificity']==['n']
        assert values[b,'NetworkAccess']==s.rules(profile)
        assert values[b,'ClosedFilePath']==[str(s.DATA)]
    values[b,'NetworkAccess'].pop()
    try:s.verify(profile)
    except ValueError:pass
    else:raise AssertionError('missing block accepted')
# A changed credential deny or overly broad drive allow-list must fail closed.
s.configure()
b=s.box('claude')
for key,bad in [('ClosedFilePath',[]),('UseRuleSpecificity',['y']),('OpenFilePath',['C:\\unsafe'])]:
    old=values.get((b,key),[]);values[b,key]=bad
    try:s.verify('claude')
    except ValueError:pass
    else:raise AssertionError(key+' accepted')
    values[b,key]=old
print('rules OK')
