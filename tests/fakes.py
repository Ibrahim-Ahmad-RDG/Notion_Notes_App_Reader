"""A fake Notion source shared by the GUI smoke tests."""
from datetime import datetime, timezone

from notion_feed_reader.models import Block, Entry, Feed, RichText, TreeNode


FEED_URL = "https://www.notion.so/DW-Release-Notes-0123456789abcdef0123456789abcdef"


class FakeSource:
    def whoami(self):
        return "Test User <test@example.com>"

    def list_workspaces(self):
        return [TreeNode(id="s0", title="My workspace", kind="workspace"),
                TreeNode(id="s1", title="Altodata", kind="workspace", is_guest=True)]

    def list_children(self, node):
        if node.id == "s0":
            return [TreeNode(id="wiki", title="Team wiki", kind="page", has_children=False)]
        return [TreeNode(id="db", title="DW Release Notes", kind="database", has_children=False),
                TreeNode(id="overview", title="DW Overview", kind="page", has_children=False)]

    # "Description" text property holding Markdown pasted into Notion.
    DESCRIPTIONS = {
        1: "",
        2: "**Hotfix** for the `auth` service",
        3: "## Fixes\n- **Sync** bug in warrant export\n- Login issue [DW-9](https://jira.example/DW-9)",
    }

    def load_feed(self, target_id):
        types = {"Version": "text", "Release date": "date", "Description": "text"}

        def mk(i, version, date):
            return Entry(
                id=f"e{i}", title=f"Release {version}", url=f"https://www.notion.so/e{i}",
                properties={"Version": version, "Release date": date, "Description": self.DESCRIPTIONS[i]},
                property_types=types,
                created_time=datetime(2026, 1, i, tzinfo=timezone.utc))

        return Feed(id="db", title="DW Release Notes", url=FEED_URL,
                    property_names=["Version", "Release date", "Description"],
                    property_types=types, kind="database", workspace="Altodata", workspace_id="s1",
                    entries=[mk(1, "1.0.0", "2026-01-10"), mk(2, "1.1.0", "2026-02-10"),
                             mk(3, "1.2.0", "2026-03-10")])

    def load_body(self, entry):
        return [
            Block(type="heading_1", rich_text=[RichText("Changes")]),
            Block(type="bulleted_list_item", rich_text=[RichText(f"Change in {entry.title}")],
                  children=[Block(type="bulleted_list_item", rich_text=[RichText("nested", bold=True)])]),
            Block(type="numbered_list_item", rich_text=[RichText("step one")]),
            Block(type="numbered_list_item", rich_text=[RichText("step two")]),
            Block(type="to_do", rich_text=[RichText("done task")], checked=True),
            Block(type="code", rich_text=[RichText("SELECT 1;")], language="SQL"),
            Block(type="paragraph", rich_text=[RichText("See "), RichText("ticket", href="https://example.com/DW-1")]),
            Block(type="table", has_header_row=True,
                  rows=[[[RichText("Ticket")], [RichText("Status")]], [[RichText("DW-1")], [RichText("Done")]]]),
            Block(type="divider"),
            Block(type="callout", rich_text=[RichText("Heads up")], icon="💡"),
            # Markdown pasted into Notion as plain text, one paragraph per line.
            Block(type="paragraph", rich_text=[RichText("## Pasted heading")]),
            Block(type="paragraph", rich_text=[RichText("- **pasted** bullet")]),
        ]


class WritableSource(FakeSource):
    """FakeSource that also accepts new and edited notes (kept in memory), like a Notion account with edit access."""

    def __init__(self, can_write: bool = True, reason: str = "Your access is “can view”."):
        self.can_write, self.reason = can_write, reason
        self.created: list = []   # (feed id, draft)
        self.updated: list = []   # (entry id, draft)
        self.extra: list[Entry] = []
        self.deleted: list[str] = []         # entry ids moved to Trash
        self.fields_set: list = []           # (entry ids, field, value)

    def permission(self, feed):
        from notion_feed_reader.notes import Permission
        return Permission(self.can_write, "" if self.can_write else self.reason)

    def create_note(self, feed, draft):
        from notion_feed_reader.notes import validate
        draft = validate(feed, draft)
        self.created.append((feed.id, draft))
        new_id = f"new{len(self.created)}"
        self.extra.append(Entry(id=new_id, title=draft.title, url=f"https://www.notion.so/{new_id}",
                                properties={n: draft.fields.get(n, "") for n in feed.property_names},
                                property_types=feed.property_types, blocks=draft.blocks()))
        return new_id

    def update_note(self, feed, entry, draft):
        from notion_feed_reader.notes import validate
        self.updated.append((entry.id, validate(feed, draft)))
        return entry.id

    def delete_notes(self, feed, entries):
        self.deleted += [e.id for e in entries]
        return len(entries)

    def set_field(self, feed, entries, name, value):
        from notion_feed_reader.notes import bulk_value
        value = bulk_value(feed, name, value)
        self.fields_set.append(([e.id for e in entries], name, value))
        return len(entries)

    def load_feed(self, target_id):
        feed = super().load_feed(target_id)
        feed.property_options = {"Version": []}
        feed.entries = [e for e in feed.entries + self.extra if e.id not in self.deleted]
        for ids, name, value in self.fields_set:
            for e in feed.entries:
                if e.id in ids:
                    e.properties[name] = value
        return feed
