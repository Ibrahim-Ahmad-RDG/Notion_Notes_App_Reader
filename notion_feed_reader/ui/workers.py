"""Run blocking Notion calls off the GUI thread."""
from __future__ import annotations

import threading
import traceback
from typing import Any, Callable, Optional

from PyQt6.QtCore import QObject, QRunnable, QThreadPool, pyqtSignal

# Notion clients keep shared caches and are not thread-safe, so calls through
# the active client are serialised.
SOURCE_LOCK = threading.Lock()


class TaskSignals(QObject):
    done = pyqtSignal(object)
    failed = pyqtSignal(object)  # the exception
    progress = pyqtSignal(int, int, str)


class Task(QRunnable):
    """Runs ``fn(*args, **kwargs)`` in the thread pool.

    If ``report_progress`` is set, ``fn`` receives a ``progress(done, total, text)``
    callable and a ``cancelled()`` callable as keyword arguments.
    """

    def __init__(self, fn: Callable, *args: Any, report_progress: bool = False,
                 lock: Optional[threading.Lock] = SOURCE_LOCK, **kwargs: Any) -> None:
        super().__init__()
        self.fn, self.args, self.kwargs = fn, args, kwargs
        self.report_progress = report_progress
        self.lock = lock
        self.signals = TaskSignals()
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    def run(self) -> None:
        kwargs = dict(self.kwargs)
        if self.report_progress:
            kwargs["progress"] = self.signals.progress.emit
            kwargs["cancelled"] = self._cancel.is_set
        try:
            if self.lock:
                with self.lock:
                    result = self.fn(*self.args, **kwargs)
            else:
                result = self.fn(*self.args, **kwargs)
        except Exception as exc:  # reported to the GUI
            exc.traceback_text = traceback.format_exc()  # type: ignore[attr-defined]
            self.signals.failed.emit(exc)
        else:
            self.signals.done.emit(result)


class TaskRunner(QObject):
    """Starts tasks and keeps them alive until they finish."""

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.pool = QThreadPool.globalInstance()
        self._active: set[Task] = set()

    def start(self, task: Task, on_done: Optional[Callable] = None,
              on_failed: Optional[Callable] = None, on_progress: Optional[Callable] = None) -> Task:
        self._active.add(task)
        if on_done:
            task.signals.done.connect(on_done)
        if on_failed:
            task.signals.failed.connect(on_failed)
        if on_progress:
            task.signals.progress.connect(on_progress)
        task.signals.done.connect(lambda _=None, t=task: self._active.discard(t))
        task.signals.failed.connect(lambda _=None, t=task: self._active.discard(t))
        task.setAutoDelete(False)
        self.pool.start(task)
        return task

    def run(self, fn: Callable, *args: Any, on_done: Optional[Callable] = None,
            on_failed: Optional[Callable] = None, **kwargs: Any) -> Task:
        return self.start(Task(fn, *args, **kwargs), on_done, on_failed)
