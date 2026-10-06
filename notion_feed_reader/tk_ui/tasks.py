"""Run blocking Notion calls on worker threads and hand results back to Tk.

Tk is not thread-safe, so workers never touch widgets: results, errors and
progress go through a queue that the Tk main loop drains every 50 ms.
"""
from __future__ import annotations

import queue
import threading
import traceback
import tkinter as tk
from typing import Any, Callable, Optional

# Notion clients keep shared caches and are not thread-safe, so calls through
# the active client are serialised.
SOURCE_LOCK = threading.Lock()


class Task:
    def __init__(self) -> None:
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    @property
    def cancelled(self) -> bool:
        return self._cancel.is_set()


class TaskRunner:
    def __init__(self, root: tk.Misc, poll_ms: int = 50) -> None:
        self.root = root
        self.poll_ms = poll_ms
        self.queue: "queue.Queue[tuple[Optional[Callable], tuple]]" = queue.Queue()
        self._closed = False
        self.root.after(self.poll_ms, self._poll)

    def run(self, fn: Callable, *args: Any, on_done: Optional[Callable] = None,
            on_failed: Optional[Callable] = None, on_progress: Optional[Callable] = None,
            report_progress: bool = False, lock: Optional[threading.Lock] = SOURCE_LOCK,
            **kwargs: Any) -> Task:
        """Run ``fn(*args, **kwargs)`` in a thread.

        With ``report_progress``, ``fn`` also receives ``progress(done, total, text)``
        and ``cancelled()`` keyword arguments.
        """
        task = Task()
        if report_progress:
            kwargs["progress"] = lambda d, t, s: self.queue.put((on_progress, (d, t, s)))
            kwargs["cancelled"] = lambda: task.cancelled

        def target() -> None:
            try:
                if lock:
                    with lock:
                        result = fn(*args, **kwargs)
                else:
                    result = fn(*args, **kwargs)
            except Exception as exc:  # reported to the GUI
                exc.traceback_text = traceback.format_exc()  # type: ignore[attr-defined]
                self.queue.put((on_failed, (exc,)))
            else:
                self.queue.put((on_done, (result,)))

        threading.Thread(target=target, daemon=True).start()
        return task

    def _poll(self) -> None:
        if self._closed:
            return
        try:
            while True:
                callback, args = self.queue.get_nowait()
                if callback:
                    try:
                        callback(*args)
                    except Exception:
                        traceback.print_exc()
        except queue.Empty:
            pass
        try:
            self.root.after(self.poll_ms, self._poll)
        except tk.TclError:
            self._closed = True  # window destroyed

    def close(self) -> None:
        self._closed = True
