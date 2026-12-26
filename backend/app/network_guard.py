"""Refuses every connection of this process to another computer (FR-14.2).

An audit hook of Python: once installed it cannot be removed, and it sees each socket
that Python code opens with ``socket``, also in a library. It is a second lock, not a wall:
it does not see connections that a C library makes (PostgreSQL's client has its address
fixed in ``app.db.connection``) or that asyncio starts on Windows (this program starts none).
For real use, a firewall rule of the computer has to forbid the program all outgoing traffic.
"""

from __future__ import annotations

import ipaddress
import sys

_installed = False


class NetworkRefused(ConnectionRefusedError):
    """Shows no address: it could name a person's server."""

    def __init__(self) -> None:
        super().__init__("this program makes no connection to other computers")


def is_local(host: object) -> bool:
    if host in (None, "", "localhost"):
        return True
    try:
        return ipaddress.ip_address(str(host).split("%")[0]).is_loopback
    except ValueError:
        return False


def _hook(event: str, values: tuple[object, ...]) -> None:
    if event in ("socket.connect", "socket.sendto", "socket.sendmsg"):
        address = values[1]
        if isinstance(address, tuple) and not is_local(address[0]):
            raise NetworkRefused
    elif event in ("socket.getaddrinfo", "socket.gethostbyname"):
        # A look-up of a name already leaves the computer.
        host = values[0].decode("ascii", "replace") if isinstance(values[0], bytes) else values[0]
        if not is_local(host):
            raise NetworkRefused


def install() -> None:
    global _installed
    if not _installed:
        sys.addaudithook(_hook)
        _installed = True
