"""Notion back ends."""
from __future__ import annotations

from typing import Protocol

from notion_feed_reader.models import Block, Entry, Feed, TreeNode


class NotionSource(Protocol):
    """Interface implemented by both back ends."""

    def whoami(self) -> str: ...

    def list_workspaces(self) -> list[TreeNode]: ...

    def list_children(self, node: TreeNode) -> list[TreeNode]: ...

    def load_feed(self, target_id: str) -> Feed: ...

    def load_body(self, entry: Entry) -> list[Block]: ...


class NotionError(RuntimeError):
    pass


class AuthError(NotionError):
    pass


class NetworkError(NotionError):
    """Notion could not be reached (no connection, DNS, proxy, timeout): saved copies can stand in."""
