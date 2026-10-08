"""Tables in the Tkinter preview and guide wrap long cells instead of cutting them off."""
from notion_feed_reader.tk_ui.preview import TABLE_SEP, fit_columns, table_row_lines


def test_columns_fit_and_nothing_is_cut_off():
    keys, action = "Ctrl+C / Ctrl+X / Ctrl+V", "Copy / cut / paste (Ctrl+C on the table copies the selected row)"
    widths = fit_columns([len(keys), len(action)], 60)
    assert sum(widths) <= 60 and widths[0] == len(keys)  # the widest column gave way
    lines = table_row_lines([keys, action], widths)
    assert len(lines) == 2 and all(len(line) <= sum(widths) + len(TABLE_SEP) for line in lines)
    words = " ".join(line.split(TABLE_SEP)[1].strip() for line in lines)
    assert words == action and "…" not in "".join(lines)
    assert lines[1].startswith(" " * len(keys) + TABLE_SEP)  # continuation stays in its column


def test_columns_keep_natural_width_when_there_is_room():
    assert fit_columns([5, 12], 80) == [5, 12]
    assert table_row_lines(["F1", "Open this guide"], [5, 15]) == ["F1    │ Open this guide"]
