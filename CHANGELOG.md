# Changelog

## [1.1.0] - 2026-10-06 (branch `feature/v1.1.0-tkinter`, not yet released)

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
