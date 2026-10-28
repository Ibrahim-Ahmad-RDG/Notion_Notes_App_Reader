"""Images in notes: downloading them for the preview and editor, and telling local files from web links.

Image blocks carry a ``url``: a web link (an external image, a signed Notion file link, or Notion's
``/image/`` address for files stored in Notion), or - while a note is being edited - a file on this
computer, which is uploaded to Notion when the note is saved.

Downloads go through the Notion client's ``fetch_image`` (only Notion's own image address is fetched
with the sign-in; anything else is fetched without credentials) and are kept in a small in-memory
cache, so moving between notes does not download the same picture again.
"""
from __future__ import annotations

import mimetypes
import threading
from collections import OrderedDict
from pathlib import Path
from typing import Optional
from urllib.parse import unquote, urlparse

import requests

MAX_BYTES = 20 * 1024 * 1024   # larger pictures are not downloaded or uploaded
UPLOAD_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
                ".webp": "image/webp", ".bmp": "image/bmp", ".svg": "image/svg+xml", ".heic": "image/heic"}
FILE_FILTER = "Images (*.png *.jpg *.jpeg *.gif *.webp *.bmp *.svg)"
NOTION_HOSTS = ("notion.so", "notion.com", "notion.site")


class ImageError(Exception):
    """A picture could not be downloaded or uploaded (shown to the user)."""


def is_local(url: str) -> bool:
    """A file on this computer (a path or a file:// link), i.e. an image still to be uploaded."""
    if not url:
        return False
    if url.lower().startswith("file:"):
        return True
    return "://" not in url and not url.startswith(("attachment:", "data:")) and Path(url).suffix.lower() in UPLOAD_TYPES


def local_path(url: str) -> Path:
    if url.lower().startswith("file:"):
        path = unquote(urlparse(url).path)
        if len(path) > 2 and path[0] == "/" and path[2] == ":":  # /C:/... on Windows
            path = path[1:]
        return Path(path)
    return Path(url)


def is_notion_host(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return any(host == h or host.endswith("." + h) for h in NOTION_HOSTS)


def content_type(name: str, data: bytes = b"") -> str:
    if data.startswith(b"\x89PNG"):
        return "image/png"
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return UPLOAD_TYPES.get(Path(name).suffix.lower()) or mimetypes.guess_type(name)[0] or "application/octet-stream"


def read_local(url: str) -> tuple[str, bytes]:
    """(file name, contents) of a local image, checked for size."""
    path = local_path(url)
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise ImageError(f"The picture {path.name} could not be found: {exc}") from exc
    if size > MAX_BYTES:
        raise ImageError(f"The picture {path.name} is too large ({size // (1024 * 1024)} MB; "
                         f"up to {MAX_BYTES // (1024 * 1024)} MB).")
    return path.name, path.read_bytes()


def download(url: str, session: Optional[requests.Session] = None, timeout: float = 20.0) -> bytes:
    """Download a picture. Pass ``session`` only for Notion's own addresses (it carries the sign-in)."""
    if urlparse(url).scheme not in ("http", "https"):
        raise ImageError("Only web links can be downloaded.")
    getter = session.get if session is not None else requests.get
    try:
        resp = getter(url, timeout=timeout, stream=True, headers={"Accept": "image/*"})
    except requests.RequestException as exc:
        raise ImageError(f"Could not download the picture: {exc}") from exc
    with resp:
        if resp.status_code >= 400:
            raise ImageError(f"Could not download the picture ({resp.status_code}).")
        data = bytearray()
        for chunk in resp.iter_content(64 * 1024):
            data += chunk
            if len(data) > MAX_BYTES:
                raise ImageError("The picture is too large to show.")
    return bytes(data)


class ImageCache:
    """Downloaded pictures by link, newest kept, about ``limit`` bytes in all (thread-safe)."""

    def __init__(self, limit: int = 80 * 1024 * 1024) -> None:
        self.limit = limit
        self._items: OrderedDict[str, bytes] = OrderedDict()
        self._failed: set[str] = set()
        self._size = 0
        self._lock = threading.Lock()

    def get(self, url: str) -> Optional[bytes]:
        with self._lock:
            data = self._items.get(url)
            if data is not None:
                self._items.move_to_end(url)
            return data

    def put(self, url: str, data: bytes) -> None:
        with self._lock:
            if url in self._items:
                return
            self._items[url] = data
            self._size += len(data)
            while self._size > self.limit and len(self._items) > 1:
                _, old = self._items.popitem(last=False)
                self._size -= len(old)

    def failed(self, url: str) -> bool:
        with self._lock:
            return url in self._failed

    def mark_failed(self, url: str) -> None:
        with self._lock:
            self._failed.add(url)

    def clear_failures(self) -> None:
        with self._lock:
            self._failed.clear()


def fetch(source, url: str, cache: ImageCache) -> bytes:
    """The picture at ``url``: from the cache, the computer, or downloaded through ``source``."""
    data = cache.get(url)
    if data is not None:
        return data
    if is_local(url):
        data = read_local(url)[1]
    elif source is not None and hasattr(source, "fetch_image"):
        data = source.fetch_image(url)
    else:
        data = download(url)
    cache.put(url, data)
    return data
