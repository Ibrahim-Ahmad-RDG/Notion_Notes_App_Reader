# Changelog

## [2.9.2] - 2026-11-30

### Added
- **Automatic builds and releases (GitHub Actions).** Every change is tested on Windows and macOS, and
  each new version is built and published on GitHub automatically, with its release notes.
- **macOS builds (early).** Releases now include `NotionNotesReader-macOS-<version>.zip` (Tkinter
  edition) and `NotionNotesReader-Qt-macOS-<version>.zip` (PyQt6 edition). They are not signed: the first
  time, right-click the app and choose *Open*. On a Mac the update bar opens the release page instead of
  installing.

## [2.9.1] - 2026-11-30

### Fixed
- **Sidebar Recent list** (both editions): the time each page was opened was cut off on laptop screens.
  Times are now shorter (*5m ago*, *3h ago*, *4d ago*, *12 Nov*) and the time column is sized to fit
  them at your screen's text size; hover a page for the full time.

## [2.9.0] - 2026-11-30

### Added
- **Tick notes for export in card view** (both editions). Each card has a tick box in its top-right
  corner: click it (or select a card and press **Space**) to tick the note without opening it. **Tick
  shown** and **Untick all** now show in card view too, and a card's right-click menu has *Tick for
  export*, *Tick all shown* and *Untick all*. Export uses the ticked notes as before.
- **Updates** (both editions):
  - A bar along the top of the window says when a new version is out, with *What's new*, *Install* and
    ✕. **Help → Check for updates…** checks straight away.
  - **Settings → Updates**: check every time the app starts, once a day (default), once a week or never;
    and when there is a new version, tell me (default), download it then ask, or download it and install
    when I close the app. *Skip this version* stops reminders for that version; *Stop skipping* undoes it.
  - Installing downloads the new build from the app's GitHub releases only, checks its size and
    checksum, then closes the app, replaces it and opens it again. Settings, sign-in and saved notes are
    kept. Run from the source code, the app shows new versions and opens the release page instead.

## [2.8.1] - 2026-11-30

### Changed
- **Note cards fit the screen** (both editions). On a narrow note list, such as a 14-inch laptop, cards
  are no longer squashed: each card shows its **title in bold** (wrapping onto a second line rather than
  being cut off), and the date, status and other field labels move onto another row when there is no
  room. Margins, padding and gaps follow the width of the note list and the screen's text size.
- Cards also show the values of other choice fields (e.g. *Area*, *Tags*) as small grey labels, up to
  five labels per card.

## [2.8.0] - 2026-10-30

### Added
- **Manage notes** (both editions, in databases where you can edit). Right-click a card or table row,
  or use the *File* menu:
  - **Duplicate note** opens a copy (its fields and page content, titled *… (copy)*) in the editor as a
    new note.
  - **Set a field…** gives one field the same value on every ticked note (or the selected one), e.g.
    *Status → Done*.
  - **Delete…** moves the ticked notes (or the selected one) to Notion's Trash, after asking; they can be
    restored from Trash in Notion.
  - **File → Manage notes…** (Ctrl+Shift+M) lists every note of the database with search, sortable
    columns and tick boxes, and the same actions.
- **Profile picture in the sidebar** (both editions): your Notion profile photo, a picture from this
  computer, or your initials, chosen in *Settings → Account*.

### Fixed
- PyQt6 edition: *Settings → Account* showed `<br>` instead of line breaks when the account name included
  an email address.

## [2.7.0] - 2026-10-29

### Added
- **Blue and Purple themes** (both editions): a deep blue or purple sidebar beside a light note list and
  white notes, with a matching accent, laid out like the Evernote style. Pick them in *View → Theme* or
  *Settings → Appearance*.

## [2.6.1] - 2026-10-29

### Fixed
- **Dark, Sepia, Ocean and High contrast themes**: the sidebar and the note list had the same
  background, so they ran together. Each theme's sidebar is now a shade darker, as in Light (both
  editions).

## [2.6.0] - 2026-10-29

### Added
- **Hide or show the sidebar** (both editions): the sidebar button left of the page title, *View → Show
  sidebar* or **Ctrl+\** hides the left panel for more room to read, and shows it again. The app
  remembers your choice.
- **View → Reset layout** (both editions): puts the sidebar, the pane splits and the window back as they
  were on first start, with the window centred on the screen.

## [2.5.0] - 2026-10-29

### Added
- **Refresh from the Guest workspaces heading** (both editions): the ⟳ button is now on the
  **Guest workspaces** heading too, not only on **Workspaces**.
- **Right-click a workspace to refresh it** (both editions): *Refresh this workspace* loads just that
  workspace's pages again, without reloading every workspace. Teamspaces offer *Refresh this teamspace*,
  pages with sub-pages *Refresh sub-pages*, and every right-click menu in the workspace lists has
  *Refresh workspaces* (F5).

## [2.4.2] - 2026-10-29

### Fixed
- **Light theme**: the sidebar and the note list had the same grey, so they ran together. The sidebar is
  now a shade darker, as in the other designs (both editions).

## [2.4.1] - 2026-10-29

### Changed
- **A new About window** (*Help → About*) in both editions, in the app's theme: the app icon, name and
  version, what the app does at a glance, and who is signed in, where the settings are kept and what it
  runs on. **Copy details** copies them (handy for a bug report), and a link opens the
  **Getting started guide**.

## [2.4.0] - 2026-10-29

### Added
- **Refresh and reload buttons** (both editions): a ⟳ button on the sidebar's **Workspaces** heading
  refreshes the workspace lists (same as F5), and a ⟳ button beside **Filters** reloads the open page or
  database from Notion (same as Ctrl+R). Until now both were only in the **View** menu.

## [2.3.1] - 2026-10-28

### Changed
- The sidebar's account header shows your **email address on its own line**, under your name (both
  editions). A very long address is shortened in the middle; the PyQt6 edition shows it in full on hover.

## [2.3.0] - 2026-10-28

### Added
- **Pictures in notes**, in both editions:
  - **Shown in the note**: pictures stored in Notion and pictures from the web are downloaded in the
    background and shown in place, scaled to fit, with their captions (until now they were a link).
  - **Shown while editing**: the editor shows each picture (the PyQt6 edition in full width, the Tkinter
    edition as a thumbnail).
  - **Added from your computer**: the picture button and *Insert → Image from computer…*;
    *Image from a link…* still adds a web picture. In the PyQt6 edition you can also **paste** a picture
    (e.g. a screenshot) or **drag** picture files into the note.
  - **Uploaded on save**: with an integration token, through Notion's File Upload API; with
    *Sign in with Notion*, the way Notion's web app uploads files. Pictures already stored in Notion keep
    their file, and their captions are kept.
  - New in this version and tested only against simulated Notion responses: try it on a page you own
    first. If an upload fails, the message says why.
- Privacy: the Notion sign-in is only sent to Notion's own picture address; pictures from other sites are
  downloaded without it, and uploads go straight to the storage address Notion gives.

### Changed
- The Tkinter edition uses **Pillow** to show JPEG, WebP and other pictures (`requirements-tk.txt`);
  without it, PNG and GIF pictures still show.

## [2.2.0] - 2026-10-28

### Changed
- **Redesigned Settings**, in both editions (designed as a mockup first): sections listed on the left with
  icons instead of tabs; each page has a title, a line saying what it is for, and its settings in rounded
  cards (*Start-up and Recent*, *Saved data*, *Signed in*, *Sign-in options*, *Theme*, *Reading*,
  *File*, *Content*, *When to write a log*, *Where*, *Saved copies*, *On this computer*); a footer with
  **Restore defaults** as a link and a green **OK**.
- **Theme pictures**: Settings → Appearance shows a small picture of the app in each theme; click one to
  choose it.
- **Right-click menus** (and the menu bar's menus): line icons beside the commands (Open in Notion,
  Copy, Edit note, Pin, Export…), the theme's colours, and rounded corners in the PyQt6 edition.
- **Check boxes** are green with a white tick in both editions.
- The icon drawings now live in the app (`notion_feed_reader/icon_shapes.py`) and are shared by both
  editions.

## [2.1.1] - 2026-10-28

### Fixed
- Tkinter edition: the note editor's formatting bar wraps into even rows of compact buttons (a wide
  button no longer stretched the buttons in the rows below it, and the last button is no longer cut off).
- Tkinter edition: **Cards / Table** and **Filters** keep their full width when the note list is narrow;
  the search box takes the space that is left.

### Changed
- Guide screenshots retaken with the new icons.

## [2.1.0] - 2026-10-28

### Changed
- **Tkinter edition: drawn line icons** instead of emoji and symbol characters, sharp at every display
  scale (16, 20, 24 and 32 px, chosen from Windows' scaling) and coloured for the current theme:
  - Sidebar: **New note** (plus), **Offline library**, **Change logs** and **Settings**; workspaces,
    teamspaces, pages, databases and pinned items in *Recent* and the workspace trees. Pages with their
    own emoji in Notion keep it.
  - Note list: **Filters** and the **Cards / Table** switch.
  - Note bar: **Edit**, **Open in Notion**, **Export…**, and a lock for **Read only**.
  - Formatting bar: inline code, link, bulleted and numbered lists, to-do, quote, callout, code block,
    table, divider and image (bold, italic, strikethrough and H1–H3 stay as letters).
- The icons are drawn once by `tools/make_tk_icons.py` and stored as small masks in the app (about
  20 KB); Tk 8.6 cannot load SVG, so the app turns them into coloured PNGs itself.

## [2.0.1] - 2026-10-28

### Fixed
- **Saving notes with "Sign in with Notion"** failed with `saveTransactions failed (400): Something went
  wrong`, followed by `submitTransaction failed (404)`. Notion's web API has changed: writes now go to
  `saveTransactionsFanout` with the workspace header, and field values (and block properties such as a
  to-do's tick or a code block's language) must be written with Notion's `updateBlockPropertyValue`
  operation instead of a plain `set`. The retired `submitTransaction` fallback is removed. When Notion
  still refuses a save, the message now includes Notion's own explanation (its `debugMessage`) instead of
  only "Something went wrong".

### Changed
- **Tkinter edition matches the new design** more closely: one consistent look in every theme (the native
  "vista" style is no longer used for *Light*), slim scroll bars without arrows that hide when there is
  nothing to scroll, flat tool buttons, a segmented **Cards / Table** switch, soft text-box outlines that
  turn green with the focus, flat tabs in Settings, and the note editor laid out like the PyQt6 edition
  (formatting bar on top, white page with a borderless title, grey footer with Cancel / Save to Notion).
  The sidebar gives *Guest workspaces* more room.

## [2.0.0] - 2026-10-28

A new look for both editions, designed as a mockup first and then built.

### Changed
- **Redesigned interface**, in both editions:
  - A **dark sidebar** with your account (initials, name, how you are connected), a green **New note**
    button, the link box, *Recent*, *Guest workspaces* and *Workspaces*, and **Offline library**,
    **Change logs** and **Settings** at its foot.
  - The **note list** on soft grey: rounded cards with the title, two lines of description, the date
    and a **coloured status label** (green for done, amber for in progress, blue for planned; words
    such as "Released", "In review" or "Backlog" are recognised). The selected card is white with a
    green outline. **Cards / Table** is a segmented switch.
  - The **open note** on white with a slim bar on top: **Edit** (green), **Open in Notion** and
    **Export…**. Larger title, roomier text, quieter field list.
  - **Writing a note**: the formatting bar runs along the top, a bigger title, and **Cancel** /
    **Save to Notion** at the bottom next to an **Unsaved changes** marker.
  - The text toolbar is gone: its commands are in the menus (File, View), the sidebar and the note's bar.
  - Rounded buttons and text boxes, flat tool buttons, slim scroll bars (the sidebar's hide when there is
    nothing to scroll), Segoe UI Variable on Windows 11.
- **Evernote style is the default look** in light mode: *System* now follows Windows with
  *Evernote style* (light) or *Dark*. *Light* and the other themes are still under *View → Theme*, and
  every theme gets the new layout in its own colours.
- Guide screenshots retaken in the new look; guide wording updated.

### Fixed
- PyQt6 edition: clicking a note card now opens that note (the click selected only part of the row, so
  the note on the right did not change).

## [1.18.0] - 2026-10-28

### Added
- **Write and edit notes**, in both editions, where your Notion access allows it:
  - **＋ New note** (`Ctrl+N`) adds a note to a database (or a sub-page to a page); **✏ Edit** (`F2`, or
    double-click a card) edits the selected note in place.
  - Title, the database's fields (select, status, multi-select with their options; text, dates,
    checkboxes, numbers, links), and the note text.
  - **Formatted as you type**, like Evernote: headings, bulleted and numbered lists, to-dos, quotes,
    callouts, code blocks, tables, dividers, links and images. Markdown typed by hand converts as you type
    (`## `, `- `, `1. `, `[] `, `> `, `**bold**`, `*italic*`, `~~strike~~`, `` `code` ``, three backticks
    + Enter, `---` + Enter). Toolbar and **right-click → Format / Insert** for every component.
  - **Save to Notion** (`Ctrl+S`); the list reloads with the note selected; unsaved changes are guarded.
  - **Permissions**: your access to each page or database is checked; with "can view" or "can comment"
    access (common in guest workspaces) New and Edit are disabled with **🔒 Read only** and the reason.
    Offline copies are read-only. Notes whose page has sub-pages, embedded databases or files keep their
    content: only the title and fields can be edited there.
  - Both sign-in methods: Notion's web API (transactions) and the official API (integration token).
  - New in this version: saving has been tested against simulated Notion responses, not yet against
    the live service. If a save fails, the message and `error.log` (Settings → General → Open app
    data folder) say why; try it on a page you own first.
- **Evernote-style layout**, in both editions: workspaces on the left, **note cards** in the middle (title,
  date and status, the description), the open note on the right. **Cards / Table** switches to the table
  with every field (remembered).
- **Theme "Evernote style"**: white note area, soft grey panes, Evernote green (a deeper shade where white
  text sits on it, for contrast).
- The guide has a new step, "Write and edit notes", with a screenshot; shortcuts updated.

### Fixed
- "> 💡 text" (how callouts are written out) is read back as a callout, not a quote.
- Tests: an occasional Tk start-up failure in the test run (Python 3.14 Tcl) is retried; a racy wait in
  the Tkinter change-log test.

## [1.17.0] - 2026-10-27

### Added
- **Change logs include notes' page content in full.** When a note's page content changes, the log shows
  the full text as it is now and as it was before, and lists the lines that were added and removed,
  instead of only "page content changed". A new note's page content is included in full.
  - Only new notes and notes whose last-edited time moved are downloaded; unchanged notes reuse the text
    saved last time (at most 150 downloads per database per check; the rest follow on the next one).
  - An edit that changed neither the fields nor the page content (for example a comment) says so.
  - Works for workspace refreshes and for loading or reloading a page or database (now checked in the
    background).
  - **Settings → Change log → Compare each note's page content…** (on by default) turns it off.
  - The first refresh after updating records each note's page content; it is not reported as changed.

## [1.16.2] - 2026-10-13

### Fixed
- **Change logs showed field values only partly, ending in "…"**: values were cut to 120 characters when
  a snapshot was taken. Logs now carry every field's full text. Short values stay on one line
  ("Status: In progress → Done"); long ones are written in full on their own lines ("Before:" /
  "After:"), and a new note with long fields lists one field per line.
- The first refresh after updating does not report a field as edited just because its full text now
  appears where an older snapshot had cut it off; real changes are still listed.

## [1.16.1] - 2026-10-09

### Fixed
- **"Untitled page" in fields that link to other pages** (relations, and page mentions inside text such as
  Description), in the table, previews, exports, offline copies and change logs. Notion stores such a
  link as the other page's id only, and its title was shown only once that page had been opened. The
  linked pages are now fetched together when a database loads (with the workspace id, which guests
  need), and on demand elsewhere. A linked page that is not shared with your account reads
  "Linked page".
- Change logs: the first refresh after updating does not report every such field as edited
  ("Untitled page → real title"); real changes are still listed.

## [1.16.0] - 2026-10-09

### Added
- **Offline library (SQLite)**, in both editions. Everything loaded from Notion is saved in a local SQLite
  database (`offline.sqlite3` in the app data folder, kept per account): the workspace tree, each page or
  database with its notes, and each note's page content that was opened.
  - When Notion cannot be reached, the app answers from the saved copies: start-up opens the last
    account's copies, saved feeds are marked *saved copy* with their date, and the status bar says
    *Offline*. **Refresh workspaces (F5)** reconnects.
  - **File → Save for offline use** (`Ctrl+Shift+S`) saves the page content of every note in the current
    page or database.
  - **View → Offline library…** (`Ctrl+Shift+O`) lists the saved copies (notes, page content saved, date)
    and opens or deletes them.
  - **Settings → Offline**: switch saving on or off, save every note's content automatically when a feed
    loads, see the space used, delete every saved copy.
- **Change logs name people more reliably**: editors' names are fetched with the workspace id (guests
  need it for Notion to return names), each log says which signed-in account checked it, and the
  summary says how many changes Notion did not attribute.

### Changed
- A lost connection fails after one retry instead of four, so the app switches to saved copies quickly.
- Change logs are only written online (saved copies cannot show what changed in Notion).

## [1.15.0] - 2026-10-08

### Changed
- **Clean start.** Closing the app now clears the page or database on screen (housekeeping), and the app
  starts on an empty page: *Please select a feed to get started*, with a hint on where to pick one. This
  also drops anything a previous session left half-loaded, such as items still shown as "Untitled".
- Signing out, or switching account, returns to the same empty page.

### Added
- **Settings → General → Reopen what I was viewing last time**, off by default, to carry on where you
  left off. It replaces the old *Reopen the last page or database* option, which was on for everyone;
  that saved value is no longer used, so every install starts clean until the new box is ticked.

## [1.14.1] - 2026-10-08

### Fixed
- **Databases shown as "Untitled"** until another page had been opened. Linked databases, and some
  databases shared with guests, name their collection only on their view, and guests get nothing back
  when the workspace id is left out. The title is now read from the view, fetched with the workspace id,
  and as a last resort from the database's own page chunk.
- **Guide and change logs showed text only partly:**
  - Tables (such as Keyboard shortcuts) cut cells off at 30 characters in the Tkinter edition. Long cells
    now wrap inside their column, sized to the window, and re-flow when the window is resized.
  - Guide paragraphs kept the line breaks of the source file, so text broke mid-sentence. It now flows to
    the window's width (line breaks typed into Notion are still kept).
  - In the PyQt6 guide, screenshots were wider than the text pane, which scrolled sideways. They are now
    scaled to fit, and the shortcuts table has cell spacing and borders.
  - The change-log list cut off long workspace and page names: they wrap (PyQt6), or the list is wider
    and scrolls sideways (Tkinter).

## [1.14.0] - 2026-10-08

### Added
- **Change logs**, in both editions, for your own and guest workspaces:
  - **Refresh workspaces** compares every workspace with the previous refresh in the background (you can
    keep browsing) and writes a Markdown log for each one that changed: pages and databases added,
    renamed or removed, and database notes added, edited (old → new value of each field) or removed.
  - **Loading or reloading** a page or database does the same for that one feed.
  - **Who made each change**: pages and notes now carry Notion's *created by* and *last edited by*, so
    each change is attributed and the summary counts changes per person. Notion does not record who
    removed something, so removals are not attributed.
  - File names show the workspace and the time: `Change log - Acme Corp (guest) - 2026-10-08
    14-32-05.md`, or `Change log - Acme Corp (guest) · Release Notes - … .md` for a single feed.
  - A workspace you lose access to gets a final "no longer available" log.
  - **View → Change logs…** (`Ctrl+L`, also on the toolbar): logs newest first, filtered by workspace,
    with a formatted preview, and Open / Open folder / Delete.
  - **Settings → Change log**: turn logs on or off for refreshes and for loads, compare database notes
    or only the page list, write a log even when nothing changed, and choose the log folder (default
    `Documents\Notion Notes Reader\Change logs`).
  - Snapshots are kept per account in the app data folder.
- The guide has a new step, "See what changed (change logs)", with a screenshot.

### Changed
- The About box mentions Word export and change logs.
- Tests run with a private home and app data folder, so they never write to the real ones.

## [1.13.0] - 2026-10-08

### Added
- **Export to Word (.docx)**, in both editions, as a third format next to Markdown and HTML:
  - Uses Word's own styles: a Title, Heading 1 for each note (so Word's Navigation Pane lists them), and
    the note's own headings below it. Bulleted lists use List Bullet styles; numbered lists and to-dos are
    written as text, so numbering never runs on from one list to the next.
  - Includes quotes, shaded callouts and code blocks, Word tables (with a bold header row), dividers and
    clickable links.
  - Each note's fields are shown in a two-column table, with Markdown in text fields such as Description
    formatted.
  - One combined document (with a contents list, each note on a new page), or one `.docx` per note plus
    an `Index.docx` linking to them.
- Word is available in the export window, as the export default in Settings, and in the save dialog.
- The guide's export step covers Word.

## [1.12.0] - 2026-10-08

### Added
- **Right-click menus to copy, cut, paste and select all**, in both editions:
  - Text boxes (link box, filters, sign-in fields, Settings): Cut, Copy, Paste, Delete, Select All, with
    entries greyed out when they don't apply. Token (password) fields allow Paste only.
  - Read-only text (preview, hover popups, the guide): Copy and Select All.
  - Notes table: Copy title, Copy row (tab-separated, pastes into Excel as cells), Copy link, Open in
    Notion, Tick/Untick, Tick all shown, Untick all, Copy all shown rows. **Ctrl+C** copies the selected
    row.
  - Workspace, guest and Recent items: **Copy title** next to Copy link.
- **Ctrl+A** selects all in text boxes and the preview (Tkinter edition).
- The Getting started guide has a "Copy, cut and paste" section and the new shortcuts.

### Fixed
- PyQt6: right-clicking inside a hover preview could hide the preview while its menu was open.

## [1.11.0] - 2026-10-07

### Changed
- **Generic for any Notion workspace or project.** The app, the Getting started guide and the README no
  longer refer to a specific organisation or project, and say "notes", "pages" and "databases" instead of
  "release notes":
  - The sign-in window asks for "the Notion account that can see the pages you want to read". For
    integration tokens it points to "the workspace owner".
  - "Use this page as the release-notes source" is now **Load this page in the app** (PyQt6 sign-in
    window).
  - Export window, status messages, menus, Settings and exported documents use generic wording
    ("Export notes", "Which notes", "N note(s)").
  - The guide and its screenshots use neutral sample data, and the troubleshooting section covers any
    missing workspace or page.
- `tools/make_guide_images.py` restores the app window if Windows opens it minimised, and never overwrites
  screenshots with a failed capture.
- A test keeps project-specific names out of everything shipped.

## [1.10.0] - 2026-10-07

### Added
- **Getting started guide**, built into both editions: **Help → Getting started guide** (F1). It is a
  step-by-step tutorial with screenshots, covering starting the app, signing in (all three methods,
  including what to do when Google or Microsoft login is blocked), finding your team's release notes,
  reading, filtering, exporting, settings and themes, signing out, troubleshooting and keyboard
  shortcuts. A contents list lets you jump to any step.
- The guide opens automatically the first time the app starts, with a *Continue to sign in* button.
- A **Step-by-step guide** link in the sign-in window opens the guide at the sign-in step.
- The guide is also in the repository (`notion_feed_reader/assets/guide/GETTING_STARTED.md`, linked from the
  README) for sharing. Its screenshots are generated from sample data by `tools/make_guide_images.py`.
- Markdown image lines (`![caption](file.png)`) are now understood, and local images are shown in the
  previews.

### Changed
- The empty Workspaces section now says "None of your own — see Guest workspaces", which fits on one line.

## [1.9.0] - 2026-10-07

### Changed
- **Renamed to Notion Notes Reader** (was "Notion Release Notes Reader"): window titles, the About box,
  the Windows file details, and the executables `NotionNotesReader.exe` and
  `NotionNotesReader-Qt-<version>.zip`.
- Your saved sign-in, settings, Recent list and filters carry over: the app's data keeps its original
  storage name (`%APPDATA%\NotionDWFeedReader`, Credential Manager entry `NotionDWFeedReader`).

### Fixed
- PyQt6 edition: the app name was shown twice in the window title.

## [1.8.0] - 2026-10-07

### Added
- **Guest workspaces section** in the left panel of both editions, between Recent and Workspaces. It
  lists the workspaces you are a guest in (such as a client's workspace), opened automatically to show the pages and
  databases shared with you. Double-click to load, hover to preview, right-click for Notion links. The
  Workspaces section now lists only workspaces you are a member of, and says so when there are none.

### Fixed
- Guest workspaces were not found at all. Notion does not give guests the workspace record, only a
  membership link, so they are now found through those links and named from Notion's public workspace
  information.
- Pages shared with a guest were dropped because Notion now returns them as plain IDs.
- Recent items from guest workspaces now get the workspace name and the "(guest)" label.
- Reloading a feed while a page was still downloading could leave that page's preview empty.

## [1.7.0] - 2026-10-06

### Added
- **Account** tab in Settings (also *File → Account & login options…*), in both editions:
  - Account status: who you are signed in as, the method (Notion session and host, or integration
    token), and whether the sign-in is saved on this computer.
  - **Sign in… / Switch account…** and **Sign out** buttons. Switching account clears what the previous
    account had loaded.
  - Login options: *Keep me signed in on this computer* (turning it off removes the saved sign-in straight
    away), *Sign in automatically when the app starts*, which method the sign-in window opens on, and
    whether signing out also clears the Notion login in the sign-in window.
- The *Keep me signed in* box in the sign-in window starts from the setting, and your choice there updates
  it.

## [1.6.0] - 2026-10-06

### Changed
- **The title bar blends with the theme** on Windows 11. Its background takes the theme's window colour
  (so it runs into the menu bar and toolbar), with the title in the theme's text colour and a matching
  window border, for the main window and every dialog, and it updates as soon as the theme changes.
  Windows 10 still gets a light or dark title bar.
- Tkinter edition: the menu bar is now drawn in the theme's colours. Windows' own menu bar stayed white in
  every theme. `Alt+F`, `Alt+V` and `Alt+H` open the menus. In dark themes the drop-down menus are dark
  too.

## [1.5.0] - 2026-10-06

### Added
- **Settings** dialog (*File → Settings…*, `Ctrl+,`, toolbar) in both editions, with General, Appearance and
  Export tabs:
  - New options: reopen the last release notes on start-up, Recent list size (5–50), preview text size
    (8–20 pt, also used in hover popups), and hover delay.
  - Existing options gathered in one place: theme, Markdown formatting, hover previews, export defaults and
    the default export folder.
  - Saved-data actions: clear the Recent list (keeps pinned items), clear saved filters, and open the app
    data folder.
  - OK, Cancel, Apply and Restore defaults; invalid values are corrected to the allowed range.
- Existing settings carry over unchanged.

## [1.4.0] - 2026-10-06

### Added
- **Recent list** in the left panel of both editions, laid out like the Workspaces tree. Release notes you
  open are grouped under their workspace (guest workspaces marked), with when you last opened each one.
  Double-click to reopen. Right-click to pin to top, open in Notion, copy the link, remove, or clear the
  unpinned items. Pinned items are kept permanently; otherwise the 15 most recent are kept.
- Feeds now record their workspace and whether they are a database or a page.

### Changed
- The Recent list replaces the small *Recent* drop-down next to the link box. Existing recent items are
  carried over.

## [1.3.1] - 2026-10-06

### Changed
- **High-resolution icon for the Tkinter app.** The window now gives Windows a 256×256 icon for Alt+Tab,
  Task View and the taskbar (it was capped at 32×32 and looked blurry when enlarged), plus a pixel-exact
  small icon for your display scaling. Every dialog uses a sharp icon too.
- The icon is also available as high-resolution PNGs, 16 to 1024 px, in
  `notion_feed_reader/assets/png/`.

### Fixed
- The test suite could silently skip the Tkinter smoke test. It now fails instead on Windows, and the
  icon test runs in its own process.

## [1.3.0] - 2026-10-06

### Added
- **Themes** in *View → Theme*, in both editions: System (follows Windows light or dark mode, live),
  Light, Dark, Sepia, Ocean and High contrast. They cover windows, tables, preview, hover popups, filters,
  dialogs and the Windows title bar. All themes are tested for WCAG AA contrast, and the choice is
  remembered.

## [1.2.1] - 2026-10-06

### Fixed
- Markdown in text fields such as **Description** was shown as raw syntax (`## Fixes`, `- item`,
  `**bold**`). It now renders formatted in the preview, hover popups and exports, and the table cell shows
  clean one-line text ("Fixes · Sync bug · Login ABC-9"). Notion's own bold, italics and links in text
  fields are kept as well.
- Multi-line Markdown inside callouts, quotes, toggles and list items is now formatted too.

## [1.2.0] - 2026-10-06

### Added
- **Hover previews**: hover over a release note, or a page in the Workspaces panel, to see it rendered
  in a popup. Page content loads on demand, and the popup can be scrolled and its links clicked.
- **Markdown typed into Notion is formatted**: headings, lists, to-dos, quotes, tables, code fences,
  bold/italic/strikethrough/code and links that were pasted as plain text, or kept in code blocks set to
  *Markdown*, are shown formatted in the preview, on hover and in exports. This can be switched off in the
  View menu and in the export dialog.
- **Field filters** built from the database's own properties, with operators suited to each field type
  (text, select/status, multi-select/people, date, number, checkbox) and value pickers listing the
  existing values. Filters are remembered for each database.
- **App icon**: a note page with a feed badge, used for windows, the taskbar and the executables.
- **Windows executables** built with `tools/build_exe.py`: `NotionDWReader.exe` (Tkinter, single file)
  and `NotionDWReader-Qt` (PyQt6, folder and zip).
- Unexpected errors are logged to `%APPDATA%\NotionDWFeedReader\error.log` and shown to the user.

## [1.1.0] - 2026-10-06

### Added
- **Tkinter edition** (`python -m notion_feed_reader.tk_ui` / `run_tk.bat`) with the same features as the
  PyQt6 app and no Qt dependency:
  - Notion sign-in window through Edge WebView2 (`pywebview`), run as a helper process; session-token
    and integration-token sign-in are also available
  - workspace browser including guest workspaces, loading by link, and recent sources
  - sortable and filterable release-notes table with ticking
  - native preview of page content (headings, lists, to-dos, code, tables, callouts, links)
  - Markdown/HTML export with progress and cancel
- `requirements-tk.txt` for installing the Tkinter edition without PyQt.

### Changed
- The export job and table logic moved into shared, toolkit-neutral code (`export.run_export`,
  `feed_view`), used by both editions.

## [1.0.1] - 2026-10-06

### Fixed
- Garbled punctuation and workspace icons in the main window (for example in "Sign in…"), caused by a
  mis-encoded source file. Added a test that rejects mis-encoded files.

## [1.0.0] - 2026-10-06

### Added
- PyQt6 desktop app with Notion sign-in through an embedded browser, a pasted session token, or an
  official integration token.
- Access to guest workspaces through the Notion web API session.
- Workspace browser (workspaces, teamspaces, shared pages) and loading by pasted link.
- Release-notes table with sorting, filtering, ticking and a live preview.
- Export to Markdown or standalone HTML, as one combined document or one file per release note.
- Saved sign-in in Windows Credential Manager; recent sources and export preferences are remembered.
- Supports Notion's `app.notion.com` host, with fallback to `www.notion.so`.
- Uses the Windows certificate store for HTTPS (works behind corporate TLS inspection).
