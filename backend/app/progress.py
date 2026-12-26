"""What the program is working on right now, for the officer who started it.

Real steps only, reported by the code that does the work. Kept in memory, never stored:
codes, counts and our own ids, no case content.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from enum import StrEnum
from uuid import UUID, uuid4

from app.investigation.query_models import _Model


class Work(StrEnum):
    SCAN = "SCAN"
    IMPORT = "IMPORT"
    OCR = "OCR"
    QUESTION = "QUESTION"
    DOCUMENT = "DOCUMENT"


class Step(StrEnum):
    READING_FILES = "READING_FILES"
    CHECKING_FILE = "CHECKING_FILE"
    READING_ROWS = "READING_ROWS"
    READING_PAGES = "READING_PAGES"
    SAVING = "SAVING"
    UNDERSTANDING = "UNDERSTANDING"  # reading the question
    CHOOSING = "CHOOSING"  # the model chooses the search
    SEARCHING = "SEARCHING"
    CHECKING = "CHECKING"  # each statement against the evidence
    COLLECTING = "COLLECTING"
    WRITING = "WRITING"


class Activity(_Model):
    id: UUID
    work: Work
    step: Step
    target_id: UUID | None
    done: int
    total: int | None  # None: not known, so no percentage may be shown
    seconds: int


class Running:
    def __init__(self, user_id: UUID, case_id: UUID, work: Work, step: Step,
                 target_id: UUID | None) -> None:
        self.id, self.user_id, self.case_id = uuid4(), user_id, case_id
        self.work, self.step_now, self.target_id = work, step, target_id
        self.done, self.total = 0, None
        self._began = time.monotonic()

    done: int
    total: int | None

    def step(self, step: Step, total: int | None = None) -> None:
        self.step_now, self.done, self.total = step, 0, total

    def advance(self, count: int = 1) -> None:
        self.done += count

    def counted[T](self, items: Iterable[T]) -> Iterator[T]:
        for item in items:
            yield item
            self.done += 1

    def view(self) -> Activity:
        done, total = self.done, self.total
        return Activity(id=self.id, work=self.work, step=self.step_now, target_id=self.target_id,
                        done=min(done, total) if total is not None else done, total=total,
                        seconds=int(time.monotonic() - self._began))


class Progress:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._running: dict[UUID, Running] = {}

    @contextmanager
    def of(self, user_id: UUID, case_id: UUID, work: Work, step: Step,
           target_id: UUID | None = None) -> Iterator[Running]:
        running = Running(user_id, case_id, work, step, target_id)
        with self._lock:
            self._running[running.id] = running
        try:
            yield running
        finally:
            with self._lock:
                del self._running[running.id]

    def list(self, user_id: UUID, case_id: UUID) -> list[Activity]:
        with self._lock:
            mine = [one for one in self._running.values()
                    if (one.user_id, one.case_id) == (user_id, case_id)]
        return [one.view() for one in mine]
