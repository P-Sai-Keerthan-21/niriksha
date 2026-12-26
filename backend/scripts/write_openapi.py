"""Writes docs/api/openapi-current.json, the contract that the desktop tests check against."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

from app.api import SecretValue, create_app

TARGET = Path(__file__).resolve().parents[2] / "docs" / "api" / "openapi-current.json"


def main() -> None:
    contract = create_app(MagicMock(), SecretValue("x" * 43)).openapi()
    TARGET.write_text(json.dumps(contract, indent=1, ensure_ascii=False) + "\n",
                      encoding="utf-8", newline="\n")
    print(f"{len(contract['paths'])} paths written")


if __name__ == "__main__":
    main()
