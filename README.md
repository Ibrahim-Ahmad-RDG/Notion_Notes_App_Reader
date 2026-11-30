# Notion Notes Reader

> **New here?** Read the step-by-step **[Getting started guide](notion_feed_reader/assets/guide/GETTING_STARTED.md)**,
> which covers signing in, finding, reading and writing notes, filtering, exporting and change logs. The
> same guide is
> built into the app: **Help → Getting started guide** (F1). It opens automatically the first time you
> start the app.

A desktop tool for browsing, reading, **writing**, filtering and exporting notes kept in **Notion**, such
as release notes, meeting notes, project updates or any other database or page, to **Markdown**, **HTML**
or **Word** (.docx). The window is laid out like Evernote: workspaces, note cards, and the open note,
which you can edit in place with formatting as you type. It also keeps **change logs**: what changed in your workspaces between refreshes, and
who changed it. Everything you open is saved in a local **SQLite** database, so it can be read **offline**.

It signs in to Notion as *you*, so it can see everything your account can see, including pages
other organisations have shared with you as a **guest** in their workspace.

It comes in two editions with the same features. They share the Notion access, export and
credential code:

| Edition | Launch | Needs |
|---------|--------|-------|
| **PyQt6** | `run.bat` or `python -m notion_feed_reader` | `requirements.txt` (PyQt6 + QtWebEngine, ~200 MB) |
| **Tkinter** | `run_tk.bat` or `python -m notion_feed_reader.tk_ui` | `requirements-tk.txt` (no Qt; Tkinter ships with Python) |

## Quick start

**Without Python:** run the Windows executable. No installation is needed.

| File | Edition | Size |
|------|---------|------|
| `NotionNotesReader.exe` | Tkinter, single file | ~17 MB |
| `NotionNotesReader-Qt-<version>.zip` → `NotionNotesReader-Qt\NotionNotesReader-Qt.exe` | PyQt6, unzip and run | ~500 MB unpacked (includes Chromium) |

Build them with `python tools\build_exe.py` (see [Building the executables](#building-the-executables)).
Windows SmartScreen may warn the first time, because the files are not code-signed. Choose
*More info → Run anyway*.

**From source:**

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
  *Load this page in the app* button; pick a page or database from the left panel or paste its link.
- The preview is drawn natively in a text widget rather than as HTML. Tables show as aligned text.
- Settings live in `tk_settings.json` in the app data folder (*Settings → General → Open app data
  folder*). The saved Notion sign-in in Windows Credential Manager is shared with the PyQt6 edition.
- Shortcuts: `Space` ticks the selected row, clicking the ☑ column ticks a row, and clicking a column
  header sorts by that column (click again to reverse).

## Using it

1. **Sign in.** The sign-in window shows the real Notion login page. Sign in with the Notion account
   that can see the pages you want. The app detects the session and shows *Signed in as …*.
   - If *Continue with Google/Microsoft* is blocked inside the embedded browser, use the email +
     login-code option, or the **Session token** tab (instructions are in the app).
   - Tick *Keep me signed in* to store the session in Windows Credential Manager.
2. **Find your notes**, using any of these:
   - In the sign-in browser, open a page or database and click **Load this page in the app**
     (PyQt6 edition).
   - In the **Guest workspaces** section of the left panel, every workspace you are a guest in is
     already open, showing the pages and databases shared with you. Your own workspaces are in the
     **Workspaces** section below it. Double-click a database or page to load it.
   - Paste the page link into the box at the top of the Workspaces panel and press **Load**.

   Closing the app clears the feed on screen (housekeeping), so each start opens on an empty page: *Please
   select a feed to get started*. Tick *Settings → General → Reopen what I was viewing last time* to carry
   on where you left off instead. Everything you open also goes into the **Recent** list
   at the top of the left panel. It is laid out like the Workspaces tree: grouped under each workspace
   (guest workspaces are marked), with when you last opened each item. Double-click to reopen. Right-click
   to *Pin to top* (pinned items are never dropped), open in Notion, copy the link, remove an item, or
   clear the unpinned ones. The 15 most recent unpinned items are kept between sessions.
   The sidebar button left of the page title (*View → Show sidebar*, `Ctrl+\`) hides the left panel for
   more room and shows it again (remembered); *View → Reset layout* puts the sidebar, panes and window back as
   on first start.
3. **Browse.** The middle pane lists the notes as **cards** (title, date and status, the description), or
   as a **table** with every field (*Cards* / *Table*); the selected note opens on the right. In the table,
   each note is a row. Sort by any column (the newest date comes first by
   default) and filter with the search box. Select a row to preview it, or double-click to open it in Notion.
   - **Hover** over a note, or a page in the Workspaces panel, to see a preview without selecting
     it. You can move the mouse into the preview to scroll it or click links. Turn this off with
     *View → Preview on hover*.
   - **Markdown typed into Notion** (for example notes pasted from an IDE as `## Fixes`, `- item`,
     `**bold**`, tables, or a code block set to *Markdown*) is shown formatted, in the preview, on hover
     and in exports. Turn this off with *View → Format Markdown typed in Notion text*.
   - **Filters** adds conditions on the database's own fields, for example *Status is Done*,
     *Date is on or after 2026-09-01*, or *Tags contains Security*. The operators depend on the
     field type, the value pickers offer the values that exist in the database, and every condition must
     match. Filters are remembered for each database.
   - **Themes:** *View → Theme* offers *System* (the default: *Evernote style* in Windows light mode,
     *Dark* in dark mode, switching when Windows does), *Light*, *Dark*, *Sepia*, *Ocean*, *Blue*,
     *Purple*, *High contrast* and *Evernote style* (dark sidebar, grey note list, white notes, green accent;
     *Blue* and *Purple* are laid out the same way, with a deep blue or purple sidebar). Every theme meets WCAG AA
     contrast for text, secondary text, links and selected rows. On Windows 11 the title bar takes the
     theme's colours so it blends into the menu bar (Windows 10 gets a light or dark title
     bar). The choice is remembered.
   - **Settings** (*File → Settings…*, `Ctrl+,` or *Settings* at the foot of the sidebar) brings the options together:
     - *General*: reopen what you were viewing last time (off by default), how many recent items to keep (5–50), clear
       the recent list or saved filters, and open the app data folder (settings and error log).
     - *Account* (also *File → Account & login options…*): who you are signed in as, the method, and
       whether the sign-in is saved. Use *Sign in…* / *Switch account…* and *Sign out* from here. *Profile
       picture*: the sidebar shows your Notion profile photo, a picture from this computer (copied into the
       app data folder), or your initials. Login
       options: keep me signed in (Windows Credential Manager), sign in automatically at start-up, which
       method the sign-in window opens on, and whether signing out also clears the Notion login in the
       sign-in window.
     - *Appearance*: theme, preview text size (8–20 pt, also used on hover), Markdown formatting, preview
       on hover and its delay.
     - *Export*: default format, layout, what to include, and the default export folder.
     - *Change log*: turn change logs on or off (for workspace refreshes and for page/database loads),
       compare database notes or only the page list, write a log even when nothing changed, and the log
       folder.

     *Restore defaults* resets the form, and nothing is saved until you press *Apply* or *OK*.
4. **Write and edit notes** (where your access allows it):
   - **New note** (`Ctrl+N`, the green button in the sidebar) adds a note to the open database (or a sub-page to a page); **Edit** (`F2`,
     or double-click a card) edits the selected one, in place in the right-hand pane.
   - Title, the database's fields (select and status fields offer their options), and the note text,
     **formatted as you type**: Markdown typed by hand (`## `, `- `, `1. `, `[] `, `> `, `**bold**`,
     `` `code` ``, three backticks + Enter, `---` + Enter) turns into headings, lists, to-dos, quotes, bold,
     code and dividers. The formatting bar and *right-click → Format / Insert* add headings, lists, to-dos, quotes,
     callouts, code blocks, tables, dividers, links and pictures. Pictures come from your computer (the
     picture button; in the PyQt6 edition also paste and drag-and-drop) or a web link, are shown in the
     note and the editor, and are uploaded to Notion on save.
   - **Save to Notion** (`Ctrl+S`) writes the note; the list reloads with it selected. Leaving with unsaved
     changes asks first.
   - Access is checked per page or database: with *Can view* or *Can comment* access (common for guests),
     New and Edit are greyed out with *🔒 Read only* and the reason. Offline saved copies are read-only.
   - **Manage notes** (databases): right-click a card or row, or use the *File* menu, to **Duplicate note**
     (a copy opens in the editor as a new note), **Set a field…** (one value on every ticked note, e.g.
     *Status → Done*) or **Delete…** (moves the ticked notes to Notion's Trash, after asking).
     *File → Manage notes…* (`Ctrl+Shift+M`) lists every note with search, sorting and tick boxes and the
     same actions.
     A note whose page holds sub-pages, embedded databases or files can only have its title and fields
     edited, so nothing is lost.
   - Writes use Notion's web API transactions (*Sign in with Notion* / session token) or the official API
     (integration token; it needs the *Insert content* and *Update content* capabilities).
5. **Export** (`Ctrl+E`):
   - Markdown, a standalone HTML page (light and dark theme, table of contents), or a Word document
     (Word's own heading, list and table styles, so the Navigation Pane lists every note)
   - ticked rows, or every row currently shown
   - one combined document, or one file per note plus an index
6. **Change logs** (*View → Change logs…*, `Ctrl+L`):
   - **Refresh workspaces** (⟳ on the Guest workspaces and Workspaces headings, `F5`; right-click a workspace to refresh just that one) compares every workspace, your own and guest ones, with the previous
     refresh in the background. **Loading or reloading** a page or database (⟳ beside Filters, `Ctrl+R`) does the same for
     that one feed.
   - When something changed, a Markdown log is written listing pages and databases added, renamed or
     removed, and database notes added, edited (old → new value for each field, in full) or removed. When a
     note's page content changes, its full text now and before is included, with the lines added and
     removed; a new note's page content is included too (only new and edited notes are downloaded to
     compare, at most 150 per database per check). Each change
     names who made it (Notion's *last edited by*), the summary counts changes per person, and each log
     says which signed-in account checked (*Checked by …*). When Notion keeps an editor private, the
     summary says how many changes it could not attribute. The first time records a starting point.
   - File names show the workspace and the time, e.g. `Change log - Acme Corp (guest) - 2026-10-08
     14-32-05.md` or `Change log - Acme Corp (guest) · Release Notes - 2026-10-08 14-35-10.md`. They are
     saved in `Documents\Notion Notes Reader\Change logs` unless you choose another folder in Settings.
   - The window lists logs newest first, filtered by workspace, with a formatted preview, and can open
     a log, open the folder or delete a log.
   - Snapshots used for the comparison are kept per account in the app data folder (`snapshots\`), so
     switching accounts never reports the other account's workspaces as removed. Up to 25 databases per
     workspace are compared note by note.
7. **Offline library** (*View → Offline library…*, `Ctrl+Shift+O`):
   - Everything loaded is saved in `offline.sqlite3` in the app data folder (SQLite, per account): the
     workspace tree, each page or database with its notes, and each note's page content that was opened.
     *File → Save for offline use* (`Ctrl+Shift+S`) saves the page content of every note at once.
   - When Notion cannot be reached (also at start-up, using the last account), the app answers from the
     saved copies; titles say *saved copy* and the status bar says *Offline*. `F5` reconnects. Change logs
     are only written online.
   - *Settings → Offline*: switch saving off, save every note's content automatically when a feed loads,
     see the space used, or delete every saved copy. Copies are not encrypted; delete them on a shared
     computer.
8. **Updates** (`notion_feed_reader/updates.py`):
   - The app reads the latest release from this repository's GitHub releases (public API, no sign-in;
     nothing about the user or Notion is sent). A newer version shows a bar along the top of the window
     with *What's new*, *Install* and ✕; *Help → Check for updates…* checks at once.
   - *Settings → Updates*: check at every start, daily (default), weekly or never; and when there is a
     new version, notify (default), download then ask, or download and install when the app closes.
     *Skip this version* stops notifications for that version.
   - Installing (built app only) downloads the edition's build (`NotionNotesReader.exe` or
     `NotionNotesReader-Qt-<version>.zip`), only from this repository's releases, checks its size and
     SHA-256, then a small script waits for the app to close, copies it over the installed one and starts
     it again. Run from source, the app shows new versions and opens the release page instead.

### What counts as a "feed"

| You load…                               | The notes are…                        |
|-----------------------------------------|---------------------------------------|
| a database (full page or inline)        | the database rows, with their properties |
| a page that contains an inline database | the rows of the first inline database |
| a page with sub-pages                   | the sub-pages                         |
| any other page                          | that page on its own                  |

## How it works

| Sign-in method     | Back end                      | Notes |
|--------------------|-------------------------------|-------|
| Sign in with Notion / Session token | `notion/internal.py`: Notion's web API (`/api/v3`) using the `token_v2` session cookie | Works for guests. The API is undocumented, so parsers are defensive. |
| Integration token  | `notion/official.py`: the official API (`api.notion.com/v1`) | Needs a workspace owner to create an integration and share the pages with it. |

Both back ends produce the same model (`models.py`), which the exporters (`export/`) render and the
change log (`changelog.py`) snapshots and compares.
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
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest
```

Unexpected errors are written to `error.log` in the app data folder (tracebacks only, never
credentials) and shown in a message box. That matters for the `.exe`, which has no console.

### Building the executables

```bat
.venv\Scripts\python tools\build_exe.py        & rem both editions
.venv\Scripts\python tools\build_exe.py tk     & rem Tkinter only
```

The output goes to `dist\`, which git ignores: build the executables from a tagged release instead of
committing them.

### CI/CD (GitHub Actions)

- **CI** (`.github/workflows/ci.yml`): every push to `main`, `develop`, `feature/*`, `release/*` or
  `hotfix/*`, and every pull request into `main` or `develop`, runs the test suite on Windows.
- **Release** (`.github/workflows/release.yml`): pushing a version tag (`vX.Y.Z`, on `main` after the
  release branch is merged) checks the tag matches `__version__`, runs the tests, builds both editions
  and publishes the GitHub release with the version's CHANGELOG notes and both builds attached. To
  redo a release, run the workflow by hand (*Actions → Release → Run workflow*) with its tag.

### Publishing a release by hand

The Release workflow does this for you. To publish from your own computer instead, after a release is
tagged, pushed and built, publish it on GitHub with its CHANGELOG notes and both builds
(`NotionNotesReader.exe` and `NotionNotesReader-Qt-<version>.zip`) attached:

```bat
.venv\Scripts\python tools\publish_release.py --dry-run   & rem check the notes and files
.venv\Scripts\python tools\publish_release.py
```

It needs the GitHub CLI (`winget install GitHub.cli`, then `gh auth login`). Running it again updates
the notes and replaces the builds.

The guide's screenshots are generated from invented sample data with `tools\make_guide_images.py`
(no Notion account is used). Rerun it after changing the interface. The app icon is generated by `tools\make_icon.py`, which writes
`notion_feed_reader\assets\app.ico`.

### Branching (git-flow)

| Branch            | Purpose |
|-------------------|---------|
| `main`            | Released versions only. Each release is tagged `vX.Y.Z`. |
| `develop`         | Integration branch for the next release. |
| `feature/<name>`  | New work, branched from and merged back into `develop`. |
| `release/vX.Y.Z`  | Release preparation (version bump, notes), merged into `main` and `develop`. |
| `hotfix/vX.Y.Z`   | Urgent fixes branched from `main`, merged into `main` and `develop`. |

See [CHANGELOG.md](CHANGELOG.md) for release history.
