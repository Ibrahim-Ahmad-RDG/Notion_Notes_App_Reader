# Getting started with Notion Notes Reader

Notion Notes Reader shows the **Digital Warrants release notes** that Altodata keeps in Notion, and exports
them as Markdown or HTML documents. It signs in to Notion as *you*, so it sees exactly what your account
can see, including the pages Altodata has shared with you as a **guest**.

This guide takes you through it step by step. Open it at any time with **Help → Getting started guide**
or **F1**.

## Step 1: Start the app

There are two versions of the app. They look slightly different but work the same way.

- **NotionNotesReader.exe** (Tkinter version): double-click it. Nothing needs installing.
- **NotionNotesReader-Qt** (PyQt6 version): unzip `NotionNotesReader-Qt-<version>.zip`, open the folder
  and double-click **NotionNotesReader-Qt.exe**.

The first time you run it, Windows may show *"Windows protected your PC"*, because the app is not
code-signed. Click **More info**, then **Run anyway**.

The first time you start the app, this guide opens. Click **Continue to sign in** when you are ready.

## Step 2: Sign in to Notion

The sign-in window has three tabs. Use **Sign in with Notion** unless you have a reason not to.

![The sign-in window](images/sign_in.png)

### Option A: Sign in with Notion (recommended)

1. On the **Sign in with Notion** tab:
   - **Tkinter version:** click **Open Notion sign-in window…**. A Notion login window opens.
   - **PyQt6 version:** the Notion login page is shown inside the sign-in window.
2. Type the **email address Altodata invited**, for example your work address, and click **Continue**.
3. Type the **login code** Notion emails you, and click **Continue** again.
4. When Notion shows your pages, you are signed in:
   - **Tkinter version:** the Notion window closes by itself and the app checks your session.
   - **PyQt6 version:** the status line says *Signed in as …*. Click **Continue**.

> If **Continue with Google** or **Continue with Microsoft** is blocked inside the sign-in window, use the
> email login code instead (step 3), or Option B below.

### Option B: Session token

Use this only if Option A does not work for you.

1. Sign in to Notion as usual in **Chrome** or **Edge**.
2. Press **F12** to open the developer tools.
3. Open **Application → Cookies → https://app.notion.com** (or **www.notion.so**).
4. Find the cookie named **token_v2** and copy its **Value**.
5. In the app, open the **Session token** tab, paste the value into **token_v2** and click **Continue**.

> Treat the token like a password: it gives full access to your Notion account. Never share it.

### Option C: Integration token

Only if Altodata gives you an *integration token* (it starts with `ntn_` or `secret_`). Paste it into the
**Integration token** tab and click **Continue**.

### Keep me signed in

Leave **Keep me signed in on this computer** ticked and the app remembers your sign-in in Windows
Credential Manager, so you don't have to sign in next time. Untick it on a shared computer.

## Step 3: Find the release notes

The left panel has three sections.

![The main window](images/overview.png)

1. **Guest workspaces**: workspaces you were invited to as a guest, such as **Altodata**. Each one is
   already open and shows the pages and databases shared with you.
2. **Double-click** the release notes database (🗃) to load it into the table.
3. **Workspaces**: lists workspaces you are a member of. If you are only a guest, it shows
   *None of your own — see Guest workspaces*.
4. **Recent**: everything you open is listed here, grouped by workspace. Double-click to open it again.
   Right-click an item to **Pin to top**.

You can also paste a Notion link into the box at the top of the left panel and click **Load**.

> The app reopens the last release notes automatically the next time you start it.

## Step 4: Read the release notes

- Each **row** is one release note. Click a **column header** to sort by it; click again to reverse the
  order. The newest release comes first.
- **Click a row** to show the whole note in the preview pane below the table.
- **Hover** over a row, or over a page in the left panel, to see a quick preview without clicking. Move the
  mouse into the preview to scroll it or click its links.
- **Double-click a row** to open that release note in Notion.
- Text that Altodata's developers pasted as Markdown (such as `## Fixes`, `- item` or `**bold**`),
  including in the **Description** field, is shown properly formatted.

## Step 5: Filter the release notes

![Filters and the hover preview](images/filters.png)

- **Quick filter:** type in the box above the table, for example a version number or a ticket number.
  Every column is searched.
- **Filters:** click **Filters** and build conditions with **Where *field* *condition* *value***, for
  example:
  - *Release date* **is on or after** `2026-09-01`
  - *Status* **is** `Released`
  - *Description* **contains** `warrant`
- Click **+ Add filter** for more conditions. A release note must match all of them. **Clear all** removes
  them.
- The value lists offer the values that exist in the database. Dates are written as `YYYY-MM-DD`.
- Filters are remembered for each database.

## Step 6: Export to Markdown or HTML

1. Optional: tick the release notes you want using the box in the first column (**Tick shown** ticks
   every row currently shown).
2. Click **Export…** in the toolbar, or press **Ctrl+E**.
3. Choose:
   - **Format:** Markdown (`.md`) or HTML (a stand-alone web page).
   - **Which release notes:** the ticked ones, or all the ones shown, with your filters applied.
   - **Layout:** one document with a table of contents, or one file per release note plus an index.
4. Click **Export…**, choose where to save, and the app offers to open the result.

![The export window](images/export.png)

## Step 7: Settings and themes

Open **File → Settings…** (or **Ctrl+,**, or the **Settings…** toolbar button).

![Settings: Account tab](images/settings.png)

- **General:** reopen the last release notes at start-up, how many recent items to keep, and clear the
  recent list or saved filters.
- **Account:** who you are signed in as, **Sign in… / Switch account…**, **Sign out**, and login options:
  keep me signed in, sign in automatically, and which tab the sign-in window opens on.
- **Appearance:** **Theme** (System, Light, Dark, Sepia, Ocean, High contrast), preview text size,
  Markdown formatting and hover previews.
- **Export:** the defaults for the export window and your default export folder.

Click **Apply** or **OK** to save. **Restore defaults** resets the form only.

## Signing out and switching account

- **Sign out:** the toolbar's **Sign out** button, or **Settings → Account → Sign out**. The saved
  sign-in is removed from this computer.
- **Switch account:** **Settings → Account → Switch account…**, then sign in with the other account.

## Troubleshooting

- **Altodata is not listed under Guest workspaces.** Make sure you signed in with the email address
  Altodata invited, then click **Refresh workspaces**. You can also paste a link to the release notes page
  into the box at the top of the left panel.
- **"Session expired" or "Sign in again".** Notion has ended your session. Sign in again (Step 2).
- **Google or Microsoft sign-in is blocked.** Use the email login code, or the session token (Option B).
- **Something went wrong.** The app shows a message and saves the details to
  `%APPDATA%\NotionDWFeedReader\error.log`. **Settings → General → Open app data folder** opens it.
- **The app is slow to start the first time.** The single-file version unpacks itself on the first start;
  later starts are quicker.

## Keyboard shortcuts

| Keys | Action |
|------|--------|
| F1 | Open this guide |
| Ctrl+E | Export |
| Ctrl+R | Reload the current release notes |
| F5 | Refresh workspaces |
| Ctrl+, | Settings |
| Ctrl+Q | Exit |
| Space | Tick or untick the selected row (Tkinter version) |
| Alt+F / Alt+V / Alt+H | Open the File, View or Help menu (Tkinter version) |
