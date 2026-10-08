import json

from notion_feed_reader.export import ExportOptions
from notion_feed_reader.preferences import LIMITS, Preferences


def test_defaults_when_store_is_empty():
    prefs = Preferences.load(lambda key: None)
    assert prefs == Preferences()
    assert prefs.theme == "system" and prefs.recent_limit == 15


def test_reads_existing_keys_and_qsettings_strings():
    # QSettings hands back strings; export options were stored as a JSON string.
    store = {"theme": "ocean", "interpret_markdown": "false", "hover_preview": "true",
             "hover_delay_ms": "900", "recent_limit": "25",
             "export_options": json.dumps({"fmt": "html", "per_entry": True, "unknown": 1}),
             "export_dir": "C:/Exports"}
    prefs = Preferences.load(store.get)
    assert (prefs.theme, prefs.interpret_markdown, prefs.hover_preview) == ("ocean", False, True)
    assert prefs.hover_delay_ms == 900 and prefs.recent_limit == 25
    assert prefs.export_options == ExportOptions(fmt="html", per_entry=True)
    assert prefs.export_dir == "C:/Exports"


def test_invalid_values_are_corrected():
    store = {"theme": "neon", "hover_delay_ms": "5", "preview_font_size": 99, "recent_limit": "lots",
             "export_options": "{broken", "reopen_last": "maybe"}  # a key older versions saved: ignored
    prefs = Preferences.load(store.get)
    assert prefs.theme == "system"
    assert prefs.hover_delay_ms == LIMITS["hover_delay_ms"][0]
    assert prefs.preview_font_size == LIMITS["preview_font_size"][1]
    assert prefs.recent_limit == 15
    assert prefs.export_options == ExportOptions()


def test_account_settings_defaults_and_validation():
    prefs = Preferences.load(lambda key: None)
    assert prefs.remember_sign_in and prefs.auto_sign_in and prefs.clear_browser_on_sign_out
    assert prefs.login_method == "browser"
    odd = Preferences.load({"login_method": "carrier-pigeon", "auto_sign_in": "false"}.get)
    assert odd.login_method == "browser" and odd.auto_sign_in is False
    assert Preferences.load({"login_method": "integration"}.get).login_method == "integration"


def test_clean_start_by_default():
    # Older versions saved reopen_last = true for everyone; it must not switch reopening back on.
    prefs = Preferences.load({"reopen_last": "true"}.get)
    assert prefs.reopen_last_feed is False
    assert Preferences.load({"reopen_last_feed": "true"}.get).reopen_last_feed is True


def test_round_trip_through_a_store():
    store: dict = {}
    prefs = Preferences(theme="dark", hover_delay_ms=1200, preview_font_size=14,
                        recent_limit=30, export_options=ExportOptions(fmt="html", include_body=False),
                        export_dir="D:/notes", remember_sign_in=False, auto_sign_in=False,
                        login_method="session_token", clear_browser_on_sign_out=False)
    prefs.save(store.__setitem__)
    assert store["export_options"]["fmt"] == "html"  # saved as a plain dict
    assert Preferences.load(store.get) == prefs


def test_change_log_settings():
    from pathlib import Path
    from notion_feed_reader.changelog import default_log_dir
    prefs = Preferences.load(lambda key: None)
    assert prefs.changelog_enabled and prefs.changelog_rows and prefs.changelog_feeds
    assert not prefs.changelog_always and prefs.changelog_folder == default_log_dir()
    custom = Preferences.load({"changelog_dir": "D:/Logs", "changelog_enabled": "false"}.get)
    assert custom.changelog_folder == Path("D:/Logs") and custom.changelog_enabled is False
    store: dict = {}
    custom.save(store.__setitem__)
    assert Preferences.load(store.get) == custom
