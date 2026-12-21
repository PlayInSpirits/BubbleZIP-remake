"""Close all child processes when a profile worker stops, including Xray."""
import ctypes as C
from ctypes import wintypes as W

def contain():
    kernel=C.WinDLL('kernel32',use_last_error=True)
    kernel.CreateJobObjectW.restype=W.HANDLE
    kernel.SetInformationJobObject.argtypes=[W.HANDLE,C.c_int,W.LPVOID,W.DWORD]
    kernel.AssignProcessToJobObject.argtypes=[W.HANDLE,W.HANDLE]
    kernel.GetCurrentProcess.restype=W.HANDLE
    handle=kernel.CreateJobObjectW(None,None)
    if not handle:raise C.WinError(C.get_last_error())
    # JOBOBJECT_EXTENDED_LIMIT_INFORMATION, Windows x64, LimitFlags at byte 16.
    buf=C.create_string_buffer(144)
    W.DWORD.from_buffer(buf,16).value=0x2000
    if not kernel.SetInformationJobObject(handle,9,buf,len(buf)):raise C.WinError(C.get_last_error())
    if not kernel.AssignProcessToJobObject(handle,kernel.GetCurrentProcess()):raise C.WinError(C.get_last_error())
    return handle
