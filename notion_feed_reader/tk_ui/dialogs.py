"""Export options and progress dialogs for the Tkinter edition."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable, Optional

from notion_feed_reader.export import ExportOptions


class _Modal(tk.Toplevel):
    def __init__(self, master: tk.Misc, title: str) -> None:
        super().__init__(master)
        self.title(title)
        self.transient(master)
        self.resizable(False, False)
        self.body = ttk.Frame(self, padding=14)
        self.body.pack(fill="both", expand=True)

    def _place(self) -> None:
        self.update_idletasks()
        m = self.master
        x = m.winfo_rootx() + max(0, (m.winfo_width() - self.winfo_reqwidth()) // 2)
        y = m.winfo_rooty() + max(0, (m.winfo_height() - self.winfo_reqheight()) // 3)
        self.geometry(f"+{x}+{y}")
        self.grab_set()


class ExportDialog(_Modal):
    def __init__(self, master: tk.Misc, checked_count: int, visible_count: int, last: ExportOptions) -> None:
        super().__init__(master, "Export release notes")
        self.result: Optional[ExportOptions] = None
        self.fmt = tk.StringVar(value=last.fmt)
        self.scope = tk.StringVar(value="checked" if last.checked_only and checked_count else "visible")
        self.layout = tk.StringVar(value="many" if last.per_entry else "single")
        self.props = tk.BooleanVar(value=last.include_properties)
        self.body_var = tk.BooleanVar(value=last.include_body)
        self.markdown = tk.BooleanVar(value=last.interpret_markdown)

        def group(title: str, var: tk.StringVar, options: list[tuple[str, str, bool]]) -> None:
            box = ttk.LabelFrame(self.body, text=title, padding=(10, 6))
            box.pack(fill="x", pady=(0, 10))
            for label, value, enabled in options:
                rb = ttk.Radiobutton(box, text=label, value=value, variable=var)
                rb.pack(anchor="w")
                if not enabled:
                    rb.state(["disabled"])

        group("Format", self.fmt, [("Markdown (.md)", "markdown", True),
                                   ("HTML (.html, standalone page)", "html", True)])
        group("Which release notes", self.scope, [(f"Ticked entries ({checked_count})", "checked", checked_count > 0),
                                                  (f"All entries currently shown ({visible_count})", "visible", True)])
        group("Layout", self.layout, [("One combined document with a table of contents", "single", True),
                                      ("One file per release note, plus an index file", "many", True)])
        ttk.Checkbutton(self.body, text="Include database properties (version, dates, status…)",
                        variable=self.props).pack(anchor="w")
        ttk.Checkbutton(self.body, text="Include page content (downloads each page)",
                        variable=self.body_var).pack(anchor="w")
        md = ttk.Checkbutton(self.body, variable=self.markdown,
                             text="Format Markdown typed into Notion as plain text (## headings, - lists, **bold**…)")
        md.pack(anchor="w")
        sync = lambda *_: md.state(["!disabled"] if self.body_var.get() else ["disabled"])  # noqa: E731
        self.body_var.trace_add("write", sync)
        sync()

        buttons = ttk.Frame(self.body)
        buttons.pack(fill="x", pady=(14, 0))
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="right")
        ttk.Button(buttons, text="Export…", command=self._ok, default="active").pack(side="right", padx=(0, 6))
        self.bind("<Return>", lambda _e: self._ok())
        self.bind("<Escape>", lambda _e: self.destroy())
        self._place()

    def _ok(self) -> None:
        self.result = ExportOptions(
            fmt=self.fmt.get(),
            per_entry=self.layout.get() == "many",
            checked_only=self.scope.get() == "checked",
            include_properties=self.props.get(),
            include_body=self.body_var.get(),
            interpret_markdown=self.markdown.get(),
        )
        self.destroy()

    def show(self) -> Optional[ExportOptions]:
        self.wait_window(self)
        return self.result


class ProgressDialog(_Modal):
    def __init__(self, master: tk.Misc, title: str, on_cancel: Callable[[], None]) -> None:
        super().__init__(master, title)
        self.label = ttk.Label(self.body, text="Preparing…", width=60)
        self.label.pack(anchor="w")
        self.bar = ttk.Progressbar(self.body, mode="indeterminate", length=420)
        self.bar.pack(fill="x", pady=10)
        self.bar.start(12)
        self.cancel_btn = ttk.Button(self.body, text="Cancel", command=self._cancel)
        self.cancel_btn.pack(anchor="e")
        self._on_cancel = on_cancel
        self.protocol("WM_DELETE_WINDOW", self._cancel)
        self._place()

    def update_progress(self, done: int, total: int, text: str) -> None:
        if str(self.bar["mode"]) == "indeterminate":
            self.bar.stop()
            self.bar.configure(mode="determinate")
        self.bar.configure(maximum=max(total, 1), value=done)
        self.label.configure(text=text)

    def _cancel(self) -> None:
        self.cancel_btn.state(["disabled"])
        self.label.configure(text="Cancelling…")
        self._on_cancel()
