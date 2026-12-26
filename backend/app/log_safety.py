"""Keeps exception text out of the sidecar's own log.

Database errors quote the offending value ('invalid input syntax for type
integer: "98..."'), so a logged traceback could contain case data.
"""

from __future__ import annotations

import logging
import traceback


class ExceptionTextFilter(logging.Filter):
    """Replaces a logged traceback with the exception type and where it was raised."""

    def filter(self, record: logging.LogRecord) -> bool:
        if record.exc_info:
            kind, _error, trace = record.exc_info
            frames = traceback.extract_tb(trace)
            where = f" at {frames[-1].filename}:{frames[-1].lineno}" if frames else ""
            name = kind.__name__ if kind is not None else "unknown error"
            record.msg = f"{record.getMessage().strip()} [{name}{where}]"
            record.args = ()
            record.exc_info = None
            record.exc_text = None
        return True
