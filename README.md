# Notion DW Release Notes Reader

A desktop tool for reading the **Digital Warrants** release notes that Altodata keeps in Notion,
and exporting them to **Markdown** or **HTML**.

It signs in to Notion as *you*, so it can see everything your account can see, including pages
Altodata has shared with you as a **guest** in their workspace.

It comes in two editions with the same features. They share the Notion access, export and
credential code:

| Edition | Launch | Needs |
|---------|--------|-------|
| **PyQt6** | `run.bat` or `python -m notion_feed_reader` | `requirements.txt` (PyQt6 + QtWebEngine, ~200 MB) |
| **Tkinter** | `run_tk.bat` or `python -m notion_feed_reader.tk_ui` | `requirements-tk.txt` (no Qt; Tkinter ships with Python) |

## Quick start

```bat
run.bat        :: PyQt6 edition
run_tk.bat     :: Tkinter edition
```

The first run creates `.venv` and installs the dependencies. To do it by hand:

```bat
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt       & rem or requirements-tk.txt
.venv\Scripts\python -m notion_feed_reader          & rem or -m notion_feed_reader.tk_ui
```

Requires Python 3.10+ on Windows (it also runs on macOS and Linux).

### Differences in the Tkinter edition

- **Sign in with Notion** opens the Notion login in a separate window (Edge WebView2, via `pywebview`).
  The window closes by itself once you are signed in. Tkinter has no built-in browser, so there is no
  *Use this page* button; pick the release notes from the Workspaces panel or paste the link.
- The preview is drawn natively in a text widget rather than as HTML. Tables show as aligned text.
- Settings live in `%APPDATA%\NotionDWFeedReader\tk_settings.json`. The saved Notion sign-in in
  Windows Credential Manager is shared with the PyQt6 edition.
- Shortcuts: `Space` ticks the selected row, clicking the ☑ column ticks a row, and clicking a column
  header sorts by that column (click again to reverse).

## Using it

1. **Sign in.** The sign-in window shows the real Notion login page. Sign in with the account
   Altodata invited. The app detects the session and shows *Signed in as …*.
   - If *Continue with Google/Microsoft* is blocked inside the embedded browser, use the email +
     login-code option, or the **Session token** tab (instructions are in the app).
   - Tick *Keep me signed in* to store the session in Windows Credential Manager.
2. **Find the release notes**, using any of these:
   - In the sign-in browser, open the release notes page and click
     **Use this page as the release-notes source**.
   - In the **Workspaces** panel, expand the Altodata workspace (marked *guest*) and double-click
     the release notes page or database.
   - Paste the page link into the box at the top of the Workspaces panel and press **Load**.

   The app remembers the last source and reopens it next time (**Recent** lists earlier ones).
3. **Browse.** Each release note is a row. Sort by any column (the newest release date comes first by
   default) and filter with the search box. Select a row to preview it, or double-click to open it in Notion.
4. **Export** (`Ctrl+E`):
   - Markdown or a standalone HTML page (light and dark theme, table of contents)
   - ticked rows, or every row currently shown
   - one combined document, or one file per release note plus an index

### What counts as a "feed"

| You load…                               | Release notes are…                    |
|-----------------------------------------|---------------------------------------|
| a database (full page or inline)        | the database rows, with their properties |
| a page that contains an inline database | the rows of the first inline database |
| a page with sub-pages                   | the sub-pages                         |
| any other page                          | that page on its own                  |

## How it works

| Sign-in method     | Back end                      | Notes |
|--------------------|-------------------------------|-------|
| Sign in with Notion / Session token | `notion/internal.py`: Notion's web API (`/api/v3`) using the `token_v2` session cookie | Works for guests. The API is undocumented, so parsers are defensive. |
| Integration token  | `notion/official.py`: the official API (`api.notion.com/v1`) | Needs Altodata to create an integration and share the page with it. |

Both back ends produce the same model (`models.py`), which the exporters (`export/`) render.
Each GUI is a thin layer over this shared code: `ui/` for PyQt6, `tk_ui/` for Tkinter, plus the
toolkit-neutral table logic in `feed_view.py`.

- Notion moved its web app to `app.notion.com` in 2026. The client uses the host the session came from
  and falls back to `www.notion.so`.
- HTTPS uses the Windows certificate store (`truststore`), so it works behind corporate TLS inspection.
- Credentials are stored only in the OS credential vault (`keyring`), never in files. **Sign out**
  clears them and the embedded browser's cookies.

### Known limitations

- In session mode, formula and rollup properties may come back empty, because Notion calculates them in
  the browser. Integration-token mode returns them.
- Images hosted by Notion are exported as links that need a signed-in Notion session to display.

## Development

```bat
.venv\Scripts\pip install pytest
.venv\Scripts\python -m pytest
```

### Branching (git-flow)

| Branch            | Purpose |
|-------------------|---------|
| `main`            | Released versions only. Each release is tagged `vX.Y.Z`. |
| `develop`         | Integration branch for the next release. |
| `feature/<name>`  | New work, branched from and merged back into `develop`. |
| `release/vX.Y.Z`  | Release preparation (version bump, notes), merged into `main` and `develop`. |
| `hotfix/vX.Y.Z`   | Urgent fixes branched from `main`, merged into `main` and `develop`. |

See [CHANGELOG.md](CHANGELOG.md) for release history.
