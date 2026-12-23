"""Unchanged BubbleZip v1.4 relay primitives, imported without reading a default agent config."""
import asyncio
import ipaddress
from warnings_log import warn

def credentials(path):
    lines = path.read_text().strip().splitlines()
    host, port, user, password = lines[-1].strip().split(':', 3)
    ipaddress.IPv4Address(host)
    if not 0 < int(port) < 65536:
        raise ValueError('port')
    auth = bytearray([1])
    for field in (user, password):
        data = field.encode()
        if not 1 <= len(data) <= 255:
            raise ValueError('credential length')
        auth.extend(bytes([len(data)]) + data)
    return host, int(port), auth


async def copy_stream(reader, writer):
    while chunk := await reader.read(65536):
        writer.write(chunk)
        await writer.drain()
    writer.write_eof()


async def relay(reader, writer, proxy, token):
    upstream = None
    tasks = []
    try:
        async def handshake():
            nonlocal upstream
            version, count = await reader.readexactly(2)
            if version != 5 or 2 not in await reader.readexactly(count):
                return
            writer.write(b'\x05\x02')
            expected = b'\x01\x01b' + bytes([len(token)]) + token.encode()
            if await reader.readexactly(len(expected)) != expected:
                return
            writer.write(b'\x01\x00')
            header = await reader.readexactly(4)
            if header[:3] != b'\x05\x01\x00':
                return
            host, port, auth = proxy
            remote, upstream = await asyncio.open_connection(host, port)
            upstream.write(b'\x05\x01\x02')
            if await remote.readexactly(2) != b'\x05\x02':
                warn('SOCKS negotiation failed')
                return
            upstream.write(auth)
            if await remote.readexactly(2) != b'\x01\x00':
                warn('SOCKS authentication failed')
                return
            upstream.write(header)
            return remote
        remote = await asyncio.wait_for(handshake(),15)
        if remote is None:
            return
        tasks = [asyncio.create_task(copy_stream(reader, upstream)),
                 asyncio.create_task(copy_stream(remote, writer))]
        await asyncio.gather(*tasks)
    except (OSError, asyncio.TimeoutError, asyncio.IncompleteReadError) as error:
        warn('SOCKS connection: ' + type(error).__name__)
    finally:
        for task in tasks:
            task.cancel()
        writer.close()
        if upstream:
            upstream.close()
