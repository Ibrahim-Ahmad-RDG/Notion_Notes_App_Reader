"""The picture in the sidebar's account header, shared by both editions.

It is your Notion profile photo (fetched once after signing in), a picture from this computer
(copied into the app's data folder, so it stays when the original moves), or your initials.
"""
from __future__ import annotations

import shutil
from pathlib import Path
from typing import Optional

from notion_feed_reader import images

SOURCES = [
    ("notion", "Your Notion profile photo"),
    ("file", "A picture from this computer"),
    ("initials", "Your initials"),
]
PICTURE_FILTER = "Pictures (*.png *.jpg *.jpeg *.gif *.webp *.bmp)"
PICTURE_PATTERNS = ("*.png", "*.jpg", "*.jpeg", "*.gif", "*.webp", "*.bmp")
STEM = "profile-picture"  # the copy in the app's data folder: profile-picture.<ext>


def initials(name: str) -> str:
    words = [w for w in name.replace("@", " ").replace(".", " ").split() if w[:1].isalnum()]
    return "".join(w[0] for w in words[:2]).upper()


def keep_picture(path: str, folder: Optional[Path] = None) -> str:
    """Copy a chosen picture into the app's data folder (replacing the previous one); returns the copy's path."""
    from notion_feed_reader.errors import log_dir
    source = Path(path)
    name, data = images.read_local(str(source))  # checks it exists and is not too large
    if not images.content_type(name, data).startswith("image/"):
        raise images.ImageError(f"{name} is not a picture.")
    folder = folder or log_dir()
    for old in folder.glob(f"{STEM}.*"):
        old.unlink(missing_ok=True)
    target = folder / f"{STEM}{source.suffix.lower() or '.png'}"
    shutil.copyfile(source, target)
    return str(target)


def picture(choice: str, own_file: str, notion_photo: Optional[bytes]) -> Optional[bytes]:
    """The picture to show for the Settings choice, or None for initials."""
    if choice == "file" and own_file:
        try:
            return Path(own_file).read_bytes()
        except OSError:
            return None
    if choice == "notion":
        return notion_photo
    return None


def fetch_notion_photo(source) -> Optional[bytes]:
    """Download your Notion profile photo through the signed-in client (None when there is none).

    Runs in the background after signing in; the client decides which addresses get the sign-in."""
    address = getattr(source, "profile_photo", None)
    url = address() if address else ""
    if not url:
        return None
    try:
        return source.fetch_image(url)
    except Exception:  # no photo is not an error: initials stand in
        return None
