"""Refuse to start a client unless the Sandboxie driver reports WFP active."""
import ctypes,sys,subprocess
from pathlib import Path

def active():
    try:
        kernel=ctypes.WinDLL('kernel32')
        kernel.GetModuleHandleW.restype=ctypes.c_void_p
        module=kernel.GetModuleHandleW('SbieDll.dll')
        if not module:return False
        dll=ctypes.WinDLL('SbieDll.dll',handle=module)
        flags=ctypes.c_uint32()
        return dll.SbieApi_QueryDrvInfo(0,ctypes.byref(flags),4)==0 and bool(flags.value&1)
    except (AttributeError,OSError):return False

def require():
    if not active():sys.exit(11)
    child=subprocess.run([sys.executable,'-B',str(Path(__file__).resolve())],timeout=10)
    if child.returncode!=47:sys.exit(11)

if __name__=='__main__':sys.exit(47 if active() else 11)
