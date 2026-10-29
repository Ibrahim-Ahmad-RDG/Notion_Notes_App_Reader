"""Help > About (Tkinter edition): the app icon and version, what it does, and details to copy."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable, Optional

from notion_feed_reader import APP_NAME, about
from notion_feed_reader.resources import PNG_DIR
from notion_feed_reader.tk_ui import theming
from notion_feed_reader.tk_ui.icons import icon_size
from notion_feed_reader.tk_ui.tk_images import photo

EDITION = "Tkinter edition"


class AboutWindow(tk.Toplevel):
    def __init__(self, master: tk.Misc, account: str, settings_path: str, icons,
                 open_guide: Optional[Callable[[], None]] = None) -> None:
        super().__init__(master)
        self.withdraw()
        self.title(f"About {APP_NAME}")
        self.transient(master)
        self.resizable(False, False)
        t = theming.current()
        family = theming.ui_family()
        try:  # sizes below are at 100 % screen scaling
            scale = max(1.0, float(self.tk.call("tk", "scaling")) / (96 / 72))
        except (tk.TclError, ValueError):
            scale = 1.0
        px = lambda n: round(n * scale)  # noqa: E731
        bg = t.surface
        self.configure(background=bg)
        self._images: list[tk.PhotoImage] = []
        self.rows = about.details(account, settings_path, f"Tk {self.tk.call('info', 'patchlevel')}")

        def label(parent, text="", fg=t.text, size=10, weight="normal", **kw) -> tk.Label:
            return tk.Label(parent, text=text, background=parent.cget("background"), foreground=fg,
                            font=(family, size, weight), **kw)

        # The icon, name and version on a band in the accent tint.
        hero = tk.Frame(self, background=t.accent_tint, padx=28, pady=22)
        hero.pack(fill="x")
        logo = photo(self, (PNG_DIR / "app-256.png").read_bytes(), px(72))
        if logo is not None:
            self._images.append(logo)
            tk.Label(hero, image=logo, background=t.accent_tint).pack()
        label(hero, APP_NAME, size=15, weight="bold").pack(pady=(10, 4))
        self.version_label = tk.Label(hero, text=about.version_line(EDITION), background=bg, foreground=t.accent,
                                      font=(family, 9, "bold"), padx=10, pady=1, highlightthickness=1,
                                      highlightbackground=t.border)
        self.version_label.pack()
        label(hero, about.DESCRIPTION, fg=t.muted, wraplength=px(360), justify="center").pack(pady=(10, 0))

        features = tk.Frame(self, background=bg, padx=28, pady=8)
        features.pack(fill="x")
        for icon, title, text in about.FEATURES:
            row = tk.Frame(features, background=bg)
            row.pack(fill="x", pady=3)
            chip = tk.Frame(row, background=t.accent_tint, width=px(32), height=px(32))
            chip.pack_propagate(False)
            chip.pack(side="left", padx=(0, 12))
            image = icons.image(icon, t.accent, icon_size(self, 20))
            self._images.append(image)
            tk.Label(chip, image=image, background=t.accent_tint).pack(expand=True)
            words = tk.Frame(row, background=bg)
            words.pack(side="left", fill="x", expand=True)
            label(words, title, weight="bold").pack(anchor="w")
            label(words, text, fg=t.muted, size=9).pack(anchor="w")

        card = tk.Frame(self, background=t.window, highlightthickness=1, highlightbackground=t.border,
                        padx=14, pady=8)
        card.pack(fill="x", padx=28, pady=(6, 0))
        card.columnconfigure(1, weight=1)
        for i, (key, value) in enumerate(self.rows):
            label(card, key, fg=t.muted, size=9).grid(row=i, column=0, sticky="nw", padx=(0, 12), pady=2)
            font = ("Cascadia Mono", 8) if key == "Settings" else (family, 9)
            tk.Label(card, text=value, background=t.window, foreground=t.text, font=font, wraplength=px(300),
                     justify="left").grid(row=i, column=1, sticky="w", pady=2)

        foot = tk.Frame(self, background=bg, padx=28, pady=18)
        foot.pack(fill="x")
        if open_guide is not None:
            guide = label(foot, "Getting started guide", fg=t.link, cursor="hand2")
            guide.pack(side="left")
            guide.bind("<Button-1>", lambda _e: (self.destroy(), open_guide()))
        ok = ttk.Button(foot, text="OK", style="Accent.TButton", command=self.destroy)
        ok.pack(side="right")
        self.copy_btn = ttk.Button(foot, text="Copy details", command=self.copy_details)
        self.copy_btn.pack(side="right", padx=(0, 8))
        self.bind("<Return>", lambda _e: self.destroy())
        self.bind("<Escape>", lambda _e: self.destroy())

        self.update_idletasks()
        m = master.winfo_toplevel()
        x = m.winfo_rootx() + max(0, (m.winfo_width() - self.winfo_reqwidth()) // 2)
        y = m.winfo_rooty() + max(0, (m.winfo_height() - self.winfo_reqheight()) // 3)
        self.geometry(f"{max(px(460), self.winfo_reqwidth())}x{self.winfo_reqheight()}+{x}+{y}")
        self.deiconify()
        theming.set_title_bar(self, t)
        ok.focus_set()
        self.grab_set()

    def details_text(self) -> str:
        return about.details_text(EDITION, self.rows)

    def copy_details(self) -> None:
        self.clipboard_clear()
        self.clipboard_append(self.details_text())
        self.copy_btn.configure(text="Copied ✓")
