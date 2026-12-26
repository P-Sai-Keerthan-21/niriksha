"""Creates the PostgreSQL data folder on a computer that has none yet.

Never touches an existing one. The new folder gets its final name only when it is
complete, so an interrupted setup can simply be repeated.

``initdb`` can only read a password from a file. It gets a throwaway one; the real one
is set before the server first runs, as a verifier, and never lies on the disk.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import os
import secrets
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

from app.db.commands import CommandRunner, SubprocessRunner
from app.db.config_check import check_pg_hba, check_postgresql_conf
from app.db.credentials import SecretValue, _restrict_to_current_user, save_protected_secret
from app.db.errors import ProvisioningError
from app.db.paths import PG_HOST, PG_PORT, PostgresPaths

logger = logging.getLogger("tn.setup")

OWNER = "tnpg_owner"
_ITERATIONS = 4096
_HBA = (
    "# Only this computer, only with a password.\n"
    f"host    all    all    {PG_HOST}/32    scram-sha-256\n"
    "host    all    all    ::1/128         scram-sha-256\n")
SetPassword = Callable[[PostgresPaths, Path, str], None]


def needs_setup(paths: PostgresPaths) -> bool:
    """False if a data folder or its password exists: neither is ever replaced."""
    pending = _pending(paths)
    if pending.exists():  # an earlier setup was interrupted
        if paths.data_dir.exists() and not paths.owner_secret_file.exists():
            os.rename(pending, paths.owner_secret_file)
        else:
            pending.unlink()
    folder, password = paths.data_dir.exists(), paths.owner_secret_file.exists()
    if folder != password:
        raise ProvisioningError(
            "the database folder and its password do not belong together; restore the missing "
            "one from a backup. Nothing was changed")
    return not folder


def _pending(paths: PostgresPaths) -> Path:
    """The password before its folder is in place, so that a crash can be told apart."""
    return paths.owner_secret_file.with_name("db-owner.pending.secret")


def create_cluster(
    paths: PostgresPaths, runner: CommandRunner | None = None,
    set_password: SetPassword | None = None,
) -> None:
    if not needs_setup(paths):
        raise ProvisioningError("this computer already has a database folder")
    paths.validate_executables()
    initdb = paths.bin_dir / "initdb.exe"
    if not initdb.is_file():
        raise ProvisioningError("initdb.exe is missing")
    paths.data_dir.parent.mkdir(parents=True, exist_ok=True)
    paths.log_dir.mkdir(exist_ok=True)
    new = paths.data_dir.with_name(f"pgdata.new-{secrets.token_hex(4)}")
    password_file = new.with_name(f"{new.name}.tmp")
    try:
        password_file.touch(exist_ok=False)
        _restrict_to_current_user(password_file)
        password_file.write_text(secrets.token_urlsafe(32), encoding="ascii")
        done = (runner or SubprocessRunner()).run([
            str(initdb), "-D", str(new), "-U", OWNER, "--pwfile", str(password_file),
            "-A", "scram-sha-256", "-E", "UTF8", "--locale", "C", "--data-checksums",
        ], 180)
        password_file.unlink()
        if done.returncode != 0:
            raise ProvisioningError(f"initdb failed (code {done.returncode})")
        _configure(new, paths.log_dir)
        password = SecretValue(secrets.token_urlsafe(32))
        (set_password or _set_password)(paths, new, verifier(password))
        save_protected_secret(_pending(paths), password)
        try:
            os.rename(new, paths.data_dir)
        except OSError:
            _pending(paths).unlink()  # written a moment ago, and of no use alone
            raise ProvisioningError("the new database folder could not be put in place") from None
        os.rename(_pending(paths), paths.owner_secret_file)
    finally:
        password_file.unlink(missing_ok=True)
        if new.is_dir():
            shutil.rmtree(new, ignore_errors=True)
    logger.info("created the database folder")


def _configure(folder: Path, log_dir: Path) -> None:
    settings = (
        "\n# Added by the application\n"
        f"listen_addresses = '{PG_HOST}'\nport = {PG_PORT}\nunix_socket_directories = ''\n"
        "password_encryption = 'scram-sha-256'\nlogging_collector = on\n"
        f"log_directory = '{log_dir.as_posix().replace(chr(39), chr(39) * 2)}'\n"
        "log_filename = 'postgresql-%Y-%m-%d.log'\nlog_statement = 'none'\n"
        "timezone = 'Asia/Kolkata'\nlog_timezone = 'Asia/Kolkata'\n")
    conf = folder / "postgresql.conf"
    text = conf.read_text(encoding="utf-8") + settings
    check_postgresql_conf(text)
    check_pg_hba(_HBA)
    conf.write_text(text, encoding="utf-8", newline="\n")
    (folder / "pg_hba.conf").write_text(_HBA, encoding="utf-8", newline="\n")


def verifier(password: SecretValue, salt: bytes | None = None) -> str:
    """What PostgreSQL stores for a SCRAM-SHA-256 password (RFC 5803)."""
    salt = salt or secrets.token_bytes(16)
    salted = hashlib.pbkdf2_hmac("sha256", password.reveal().encode("ascii"), salt, _ITERATIONS)
    stored = hashlib.sha256(hmac.digest(salted, b"Client Key", "sha256")).digest()
    server = hmac.digest(salted, b"Server Key", "sha256")
    coded = [base64.b64encode(part).decode("ascii") for part in (salt, stored, server)]
    return f"SCRAM-SHA-256${_ITERATIONS}:{coded[0]}${coded[1]}:{coded[2]}"


def _set_password(paths: PostgresPaths, folder: Path, value: str) -> None:
    """In single-user mode: no port is open while the throwaway password still counts."""
    done = subprocess.run(
        [str(paths.postgres), "--single", "-D", str(folder), "-c", "logging_collector=off",
         "postgres"],
        input=f"ALTER ROLE {OWNER} PASSWORD '{value}'\n".encode("ascii"), timeout=60, check=False,
        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        env={k: v for k, v in os.environ.items() if not k.upper().startswith("PG")},
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    # A failed statement does not change the exit code.
    if done.returncode != 0 or b"ERROR" in done.stderr or b"FATAL" in done.stderr:
        raise ProvisioningError("the database password could not be set")
