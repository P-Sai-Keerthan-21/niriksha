"""DPAPI-protected database credentials.

Each credential is stored as a base64 DPAPI blob (CurrentUser scope). It is
decrypted in memory only when needed, and it is never printed, logged,
serialised or placed on a command line.
"""

from __future__ import annotations

import base64
import binascii
import csv
import ctypes
import os
import secrets
import sys
from collections.abc import Callable
from ctypes import wintypes
from pathlib import Path

from app.db.commands import SubprocessRunner
from app.db.errors import CredentialError

Protect = Callable[[bytes], bytes]
Unprotect = Callable[[bytes], bytes]


class SecretValue:
    """An in-memory secret whose text representation is always redacted."""

    __slots__ = ("_value",)

    def __init__(self, value: str) -> None:
        if not value:
            raise CredentialError("database credential is empty")
        self._value = value

    def reveal(self) -> str:
        """Return the plaintext. Call only at the point of use; never log the result."""
        return self._value

    def __repr__(self) -> str:
        return "SecretValue(<redacted>)"

    def __str__(self) -> str:
        return "<redacted>"

    def __reduce__(self) -> None:  # type: ignore[override]
        raise TypeError("SecretValue must not be serialised")


class _DataBlob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def dpapi_protect_current_user(plain: bytes) -> bytes:
    """Encrypt so that only the current Windows user on this machine can decrypt."""
    return _dpapi("CryptProtectData", plain)


def dpapi_unprotect_current_user(blob: bytes) -> bytes:
    """Decrypt a blob protected with CryptProtectData under the current user."""
    return _dpapi("CryptUnprotectData", blob)


def _dpapi(function: str, data: bytes) -> bytes:
    if sys.platform != "win32":
        raise OSError("DPAPI is only available on Windows")
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    buffer = ctypes.create_string_buffer(data, len(data))
    in_blob = _DataBlob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    out_blob = _DataBlob()
    ok = getattr(crypt32, function)(
        ctypes.byref(in_blob), None, None, None, None, 0, ctypes.byref(out_blob)
    )
    if not ok:
        raise OSError(f"{function} failed (error {ctypes.get_last_error()})")
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(out_blob.pbData)


def load_protected_secret(secret_file: Path, unprotect: Unprotect | None = None) -> SecretValue:
    """Read and decrypt a stored credential. Error messages carry no secret data."""
    if not secret_file.is_file():
        raise CredentialError(f"database credential file is missing: {secret_file.name}")
    try:
        encoded = secret_file.read_text(encoding="ascii").strip()
        blob = base64.b64decode(encoded, validate=True)
    except (ValueError, UnicodeDecodeError, binascii.Error):
        raise CredentialError("database credential file is malformed") from None
    decrypt = unprotect if unprotect is not None else dpapi_unprotect_current_user
    try:
        plain = decrypt(blob)
    except OSError:
        raise CredentialError(
            "database credential cannot be decrypted by this Windows user"
        ) from None
    try:
        text = plain.decode("utf-8")
    except UnicodeDecodeError:
        raise CredentialError("database credential has an unexpected encoding") from None
    return SecretValue(text)


def save_protected_secret(
    secret_file: Path, secret: SecretValue, protect: Protect | None = None
) -> None:
    """Encrypt and store a new credential. Refuses to overwrite an existing file.

    Only ciphertext reaches the disk, and only the current user and SYSTEM are
    given access before it is written.
    """
    encrypt = protect if protect is not None else dpapi_protect_current_user
    try:
        blob = encrypt(secret.reveal().encode("utf-8"))
    except OSError:
        raise CredentialError("database credential could not be encrypted") from None
    secret_file.parent.mkdir(parents=True, exist_ok=True)
    partial = secret_file.with_name(f"{secret_file.name}.{secrets.token_hex(4)}.tmp")
    try:
        partial.touch(exist_ok=False)
        _restrict_to_current_user(partial)
        partial.write_text(base64.b64encode(blob).decode("ascii"), encoding="ascii")
        os.rename(partial, secret_file)  # on Windows this fails if the target exists
    except FileExistsError:
        raise CredentialError(
            f"database credential file already exists: {secret_file.name}"
        ) from None
    finally:
        partial.unlink(missing_ok=True)


def _restrict_to_current_user(path: Path) -> None:
    """Drop inherited access and allow only the current user and SYSTEM."""
    system32 = Path(os.environ["SystemRoot"]) / "System32"
    who = SubprocessRunner().run([str(system32 / "whoami.exe"), "/user", "/fo", "csv", "/nh"], timeout=10)
    rows = list(csv.reader(who.stdout.splitlines()))
    if who.returncode != 0 or len(rows) != 1 or not rows[0][-1].startswith("S-1-"):
        raise CredentialError("could not identify the current Windows user")
    # P = protected (nothing inherited), then full access for exactly two accounts.
    # icacls is not used because it leaves entries that are already explicit.
    sddl = f"D:P(A;;FA;;;SY)(A;;FA;;;{rows[0][-1]})"
    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    descriptor = ctypes.c_void_p()
    if not advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW(
        ctypes.c_wchar_p(sddl), wintypes.DWORD(1), ctypes.byref(descriptor), None
    ):
        raise CredentialError("could not build the credential file access list")
    try:
        dacl_only = wintypes.DWORD(0x00000004 | 0x80000000)  # DACL, protected
        if not advapi32.SetFileSecurityW(ctypes.c_wchar_p(str(path)), dacl_only, descriptor):
            raise CredentialError("could not restrict access to the credential file")
    finally:
        kernel32.LocalFree(descriptor)
