"""Entry point of the Tkinter .exe.

The same executable also runs the Notion sign-in window when started with
``--browser-login`` (see notion_feed_reader.tk_ui.login.helper_command).
"""
import sys


def run() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "--browser-login":
        from notion_feed_reader.tk_ui.browser_login import main as login_main
        return login_main(sys.argv[2:])
    from notion_feed_reader.tk_ui.app import main
    return main()


if __name__ == "__main__":
    raise SystemExit(run())
