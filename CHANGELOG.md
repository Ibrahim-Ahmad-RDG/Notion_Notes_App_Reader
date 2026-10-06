# Changelog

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
