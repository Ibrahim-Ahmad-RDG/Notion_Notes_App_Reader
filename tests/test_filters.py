from datetime import datetime, timezone

from notion_feed_reader.feed_view import (
    OPERATORS, FieldFilter, distinct_values, field_kind, filters_from_json, filters_to_json, passes,
)
from notion_feed_reader.models import Entry, Feed

TYPES = {"Version": "text", "Status": "status", "Tags": "multi_select", "Release date": "date",
         "Build": "number", "Hotfix": "checkbox", "Owner": "person"}


def _feed():
    def e(i, version, status, tags, date, build, hotfix, owner):
        return Entry(id=f"e{i}", title=f"Release {version}", created_time=datetime(2026, 1, i, tzinfo=timezone.utc),
                     properties={"Version": version, "Status": status, "Tags": tags, "Release date": date,
                                 "Build": build, "Hotfix": hotfix, "Owner": owner})
    return Feed(id="db", title="DW", property_names=list(TYPES), property_types=TYPES, entries=[
        e(1, "1.0.0", "Released", "Backend,Security", "2026-01-10", "100", "No", "Ana"),
        e(2, "1.1.0", "Released", "Frontend", "2026-02-10 → 2026-02-12", "110", "Yes", "Ben, Ana"),
        e(3, "1.2.0", "In testing", "", "2026-03-10", "", "No", "Ben"),
    ])


def _ids(feed, filters, text=""):
    return [e.id for e in feed.entries if passes(feed, e, text, filters)]


def test_kinds_and_values():
    feed = _feed()
    assert [field_kind(feed, f) for f in ("Title", "Status", "Tags", "Release date", "Build", "Hotfix",
                                          "Created", "Owner")] == \
        ["text", "choice", "multi", "date", "number", "checkbox", "date", "multi"]
    assert distinct_values(feed, "Status") == ["In testing", "Released"]
    assert distinct_values(feed, "Tags") == ["Backend", "Frontend", "Security"]
    assert distinct_values(feed, "Owner") == ["Ana", "Ben"]
    assert distinct_values(feed, "Hotfix") == ["Yes", "No"]
    assert all("is empty" in OPERATORS[k] for k in ("text", "choice", "multi", "date", "number"))


def test_choice_multi_text_filters():
    feed = _feed()
    assert _ids(feed, [FieldFilter("Status", "is", "released")]) == ["e1", "e2"]
    assert _ids(feed, [FieldFilter("Status", "is not", "Released")]) == ["e3"]
    assert _ids(feed, [FieldFilter("Tags", "contains", "Security")]) == ["e1"]
    assert _ids(feed, [FieldFilter("Tags", "does not contain", "Security")]) == ["e2", "e3"]
    assert _ids(feed, [FieldFilter("Tags", "is empty")]) == ["e3"]
    assert _ids(feed, [FieldFilter("Owner", "contains", "Ana")]) == ["e1", "e2"]
    assert _ids(feed, [FieldFilter("Title", "contains", "1.")]) == ["e1", "e2", "e3"]
    assert _ids(feed, [FieldFilter("Version", "is", "1.2.0")]) == ["e3"]


def test_date_number_checkbox_filters_and_and_combination():
    feed = _feed()
    assert _ids(feed, [FieldFilter("Release date", "is on or after", "2026-02-11")]) == ["e2", "e3"]
    assert _ids(feed, [FieldFilter("Release date", "is on or before", "2026-02-10")]) == ["e1", "e2"]
    assert _ids(feed, [FieldFilter("Release date", "is", "2026-02-11")]) == ["e2"]  # inside the range
    assert _ids(feed, [FieldFilter("Created", "is", "2026-01-03")]) == ["e3"]
    assert _ids(feed, [FieldFilter("Build", ">", "100")]) == ["e2"]
    assert _ids(feed, [FieldFilter("Build", "is empty")]) == ["e3"]
    assert _ids(feed, [FieldFilter("Hotfix", "is", "Yes")]) == ["e2"]
    both = [FieldFilter("Status", "is", "Released"), FieldFilter("Hotfix", "is", "No")]
    assert _ids(feed, both) == ["e1"]
    assert _ids(feed, both, text="nothing matches") == []
    # Unfinished filters (no value yet) hide nothing.
    assert _ids(feed, [FieldFilter("Status", "is", "")]) == ["e1", "e2", "e3"]


def test_filters_round_trip_and_drop_unknown_fields():
    feed = _feed()
    saved = filters_to_json([FieldFilter("Status", "is", "Released"), FieldFilter("Gone", "is", "x"),
                             FieldFilter("Build", "contains", "1")])
    assert filters_from_json(feed, saved) == [FieldFilter("Status", "is", "Released")]
    assert filters_from_json(feed, "garbage") == []
