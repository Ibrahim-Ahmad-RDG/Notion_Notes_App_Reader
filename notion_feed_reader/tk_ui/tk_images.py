"""Pictures in the note preview and the note editor (Tkinter edition).

``TkImageLoader`` downloads pictures on a worker thread (through the Notion client, see
notion_feed_reader.images) and calls back on the Tk thread; ``photo`` turns picture bytes into a
Tk image scaled to fit. Pillow reads JPEG, WebP and the rest; without it only PNG and GIF show.
"""
from __future__ import annotations

import base64
import io
import tkinter as tk
from typing import Callable, Optional

from notion_feed_reader import images


class TkImageLoader:
    def __init__(self, runner, get_source: Callable[[], object] = lambda: None) -> None:
        self.runner = runner
        self.get_source = get_source
        self.cache = images.ImageCache()
        self._waiting: dict[str, list[Callable[[], None]]] = {}

    def get(self, url: str) -> Optional[bytes]:
        data = self.cache.get(url)
        if data is None and images.is_local(url):  # pictures added from this computer: read straight away
            try:
                data = images.fetch(None, url, self.cache)
            except (images.ImageError, OSError):
                self.cache.mark_failed(url)
        return data

    def failed(self, url: str) -> bool:
        return self.cache.failed(url)

    def request(self, url: str, on_ready: Callable[[], None]) -> None:
        """Download ``url`` in the background, then call ``on_ready`` (also when it failed)."""
        if url in self._waiting:
            self._waiting[url].append(on_ready)
            return
        self._waiting[url] = [on_ready]

        def finish(_result=None) -> None:
            for callback in self._waiting.pop(url, []):
                callback()

        def failed(_exc) -> None:
            self.cache.mark_failed(url)
            finish()

        self.runner.run(images.fetch, self.get_source(), url, self.cache, on_done=finish, on_failed=failed,
                        lock=None)


def photo(master: tk.Misc, data: bytes, max_width: int) -> Optional[tk.PhotoImage]:
    """A Tk image of the picture, scaled down to ``max_width`` pixels; None if it cannot be read."""
    try:
        from PIL import Image
    except ImportError:
        Image = None
    if Image is not None:
        try:
            with Image.open(io.BytesIO(data)) as img:
                img.seek(0)
                img = img.convert("RGBA")
                if img.width > max_width:
                    img = img.resize((max_width, max(1, round(img.height * max_width / img.width))),
                                     Image.LANCZOS)
                buf = io.BytesIO()
                img.save(buf, "PNG")
            return tk.PhotoImage(master=master, data=base64.b64encode(buf.getvalue()), format="png")
        except Exception:
            return None
    try:  # Tk alone: PNG and GIF
        image = tk.PhotoImage(master=master, data=base64.b64encode(data))
    except tk.TclError:
        return None
    factor = -(-image.width() // max_width)
    return image.subsample(factor, factor) if factor > 1 else image
