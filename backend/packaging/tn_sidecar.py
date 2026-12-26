"""The packaged program. One file that takes the place of ``python -m <module>``.

    tn-sidecar.exe                       the service that the desktop app starts
    tn-sidecar.exe --child <module> ...  opens one untrusted file, with limits
    tn-sidecar.exe --admin <command>     database administration, as app.db.admin
"""

from __future__ import annotations

import runpy
import sys

CHILDREN = ("app.investigation.file_probe", "app.parsers.table_child", "app.ocr.page_child")


def main() -> int:
    if sys.argv[1:2] == ["--child"]:
        if len(sys.argv) < 3 or sys.argv[2] not in CHILDREN:
            return 2
        module = sys.argv[2]
        sys.argv = [module, *sys.argv[3:]]
        runpy.run_module(module, run_name="__main__")
        return 0
    if sys.argv[1:2] == ["--admin"]:
        from app.db import admin
        sys.argv = ["tn-sidecar --admin", *sys.argv[2:]]
        return admin.main()
    if len(sys.argv) > 1:
        return 2
    from app import server
    return server.main()


if __name__ == "__main__":
    sys.exit(main())
