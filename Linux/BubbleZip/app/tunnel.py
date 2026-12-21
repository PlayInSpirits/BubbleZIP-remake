import ctypes
import os
from pathlib import Path
import sys

library = ctypes.CDLL(str(Path(__file__).with_name('libtun2proxy.so')))
token = os.environ.pop('BUBBLE_TOKEN')
args = 'tun2proxy-bin ' + ' '.join(sys.argv[1:])
args = args.replace('socks5://127.', f'socks5://b:{token}@127.')
run = library.tun2proxy_run_with_cli_args
run.argtypes = [ctypes.c_char_p, ctypes.c_ushort, ctypes.c_bool]
sys.exit(run(args.encode(), 1500, True))
