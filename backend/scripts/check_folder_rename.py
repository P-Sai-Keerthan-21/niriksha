"""Before the project folder is renamed: does any case keep its evidence inside this folder?

    .venv\\Scripts\\python.exe -m scripts.check_folder_rename

A case stores the full path of its evidence folder, and the path is set only once. Prints
numbers only, no case and no path. Changes nothing: the transaction is read-only.
"""

import sys
from pathlib import Path

from app.db.admin import AppAccess, owner_connection
from app.db.credentials import load_protected_secret
from app.db.errors import PostgresSetupError
from app.db.instance_lock import instance_lock
from app.db.lifecycle import PostgresLifecycle
from app.db.paths import default_paths

PROJECT = Path(__file__).resolve().parents[2]


def main() -> int:
    paths = default_paths()
    try:
        with instance_lock(paths.lock_file):
            lifecycle = PostgresLifecycle(paths)
            try:
                lifecycle.start()
                owner = load_protected_secret(paths.owner_secret_file)
                with owner_connection(owner, AppAccess(paths.app_secret_file).database) as db:
                    db.read_only = True
                    folders = [row[0] for row in db.execute("SELECT evidence_folder FROM app.cases")]
            finally:
                lifecycle.shutdown()
    except PostgresSetupError as exc:
        print(f"The check failed: {exc}")
        return 2
    inside = sum(1 for folder in folders if folder and Path(folder).is_relative_to(PROJECT))
    print(f"Cases: {len(folders)}. With evidence inside the project folder: {inside}.")
    print("Stop: these cases would lose their files." if inside else "The folder can be renamed.")
    return 1 if inside else 0


if __name__ == "__main__":
    sys.exit(main())
