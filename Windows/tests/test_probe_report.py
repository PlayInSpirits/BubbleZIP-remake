"""Simulate all four socket operations without contacting external addresses."""
from unittest.mock import patch, MagicMock
from types import SimpleNamespace
import socket
import probe
from diagnostics import redact

def check(outcomes):
    sock = MagicMock()
    sock.__enter__.return_value = sock
    sock.connect.side_effect = sock.sendto.side_effect = iter(outcomes)
    with patch.object(socket, 'socket', return_value=sock):
        return probe.direct_denied()

blocked = OSError(10013, 'Access denied')
assert check([blocked]*4) == 47
for index, (family, kind, ip, port) in enumerate(probe.TESTS):
    code = check([blocked]*index+[None])
    assert code == probe.DIRECT + index
    with patch('subprocess.run',return_value=SimpleNamespace(returncode=code)), patch('diagnostics.event') as log:
        try:
            probe.run_check('chatgpt', ['37463','SE'], 'check')
        except ValueError as exc:
            assert 'Запуск заблокирован' in str(exc)
        else:
            raise AssertionError('unsafe launch')
        message = redact(log.call_args.args[1])
        assert 'код 12' in message and 'BubbleZipChatgpt' in message
        assert ('IPv4' if family == socket.AF_INET else 'IPv6') in message
        assert ('TCP connect' if kind == socket.SOCK_STREAM else 'UDP sendto') in message
        assert str(port) in message and 'скрыт' not in message
    assert 'Тайм-аут' in probe.describe(check([blocked]*index+[TimeoutError()]))
    assert '10061' in probe.describe(check([blocked]*index+[OSError(10061,'refused')]))
print('Socket failure reports OK')
