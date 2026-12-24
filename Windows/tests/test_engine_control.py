"""Offline Windows service controls. No real service or client is touched."""
import os
import tempfile
from pathlib import Path
from unittest.mock import patch
import engine_control as control
import updater

with tempfile.TemporaryDirectory() as tmp, patch.object(updater,'BASE',Path(tmp)), \
        patch.object(control,'profile_ports',return_value=['claude','herdr']), \
        patch.object(control,'state',return_value=4), patch.object(control,'event'):
    busy={'BubbleZipClaude','BubbleZipHerdr','BubbleZipT3'}
    order=[]
    def command(section, option):
        if option=='/listpids':
            return b'1\r\n123\r\n' if section in busy else b'0\r\n'
        assert option=='/terminate'
        busy.remove(section)
        order.append(section)
        try:
            control.session_guard()
        except ValueError:
            pass
        else:
            raise AssertionError('Launch was possible during shutdown')
    with patch.object(control,'sandbox_command',side_effect=command), \
            patch.object(control,'service_command',side_effect=order.append):
        control.stop_all()
        assert order==['BubbleZipClaude','BubbleZipHerdr','BubbleZipT3','stop']
    with patch.object(control,'sandbox_command',return_value=b''),patch.object(control,'service_command') as sc:
        try:
            control.stop_all()
        except ValueError:
            pass
        else:
            raise AssertionError('Bad PID list accepted')
        sc.assert_not_called()
    with control.session_guard():
        pass
    for enabled in (False,True):
        with patch.object(control,'automatic',return_value=enabled),patch.object(control,'service_command') as sc:
            control.elevated('engine-auto' if enabled else 'engine-manual')
            sc.assert_called_once_with('config','start=','auto' if enabled else 'demand')
    with patch.object(control.subprocess,'run') as shell:
        shell.return_value.returncode=1
        try:
            control.request('engine-stop')
        except ValueError as exc:
            assert 'UAC' in str(exc)
        else:
            raise AssertionError('UAC refusal ignored')
print('OK: shutdown order, launch gating, unreadable PID list, manual/auto, UAC refusal')
