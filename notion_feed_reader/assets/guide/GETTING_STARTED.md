# Getting started with Notion Notes Reader

Notion Notes Reader lets you browse, read, write, filter and export notes kept in **Notion**, such as
release notes, meeting notes, project updates or any other Notion database or page. You can export them as Markdown,
HTML or Word documents, and keep a log of what changed and who changed it. It signs in to Notion as *you*, so it sees exactly what your account can see, including
pages other organisations have shared with you as a **guest**.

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
2. Type the **email address of your Notion account**, the one that can see the pages you want to read,
   and click **Continue**.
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

Only if a workspace owner gives you an *integration token* (it starts with `ntn_` or `secret_`) and has
shared the pages with that integration. Paste it into the **Integration token** tab and click **Continue**.

### Keep me signed in

Leave **Keep me signed in on this computer** ticked and the app remembers your sign-in in Windows
Credential Manager, so you don't have to sign in next time. Untick it on a shared computer.

## Step 3: Find your notes

The window has three panes, like Evernote: your workspaces on the left, the notes of the page or database
you opened in the middle, and the selected note on the right. The left panel has three sections.

![The main window](images/overview.png)

1. **Guest workspaces**: workspaces you were invited to as a guest. Each one is already open and shows the
   pages and databases shared with you.
2. **Workspaces**: workspaces you are a member of. Click the arrow (or **+**) beside a workspace or page to
   see what is inside. If you are only a guest somewhere, it shows *None of your own — see Guest workspaces*.
   The **⟳ refresh button** on the **Guest workspaces** and **Workspaces** headings loads both workspace
   lists again (also **F5**), for example after someone shares a new page with you. To reload just one
   workspace, **right-click** it and choose **Refresh this workspace** (on a page: **Refresh sub-pages**).
3. **Double-click** a database (🗃) or a page (📄) to load its notes into the middle pane:
   - a **database** shows one card per item, with its date, status and description;
   - a **page** shows its sub-pages, or the page itself.

   **Cards** and **Table** (above the notes) switch between note cards and a table with every field.
   The **⟳ reload button** beside **Filters** loads the open page or database again from Notion (also
   **Ctrl+R**), to see notes others have just added or changed.
4. **Recent**: everything you open is listed here, grouped by workspace. Double-click to open it again.
   Right-click an item to **Pin to top**.

You can also paste a Notion link into the box at the top of the left panel and click **Load**.

**More room to read:** the **sidebar button** left of the page title (also **View → Show sidebar**,
**Ctrl+\**) hides the left panel and shows it again; the app remembers your choice. If you have
dragged the panes or window into a shape you don't like, **View → Reset layout** puts the sidebar, the
panes and the window back as they were on first start.

> When you close the app it clears the page or database on screen, so it starts on an empty page saying
> **Please select a feed to get started**. To carry on where you left off instead, tick
> **Reopen what I was viewing last time** in **Settings → General**.

## Step 4: Read your notes

- Each **card** (or table **row**) is one note. In the table, click a **column header** to sort by it;
  click again to reverse the order. The newest date comes first.
- **Click a card** to show the whole note in the right-hand pane.
- **Hover** over a row, or over a page in the left panel, to see a quick preview without clicking. Move the
  mouse into the preview to scroll it or click its links.
- **Double-click a row** in the table to open that note in Notion (**Open in Notion** does the same
  for the selected note).
- Text pasted into Notion as Markdown (such as `## Heading`, `- item` or `**bold**`), including in text
  fields like **Description**, is shown properly formatted.

### Copy, cut and paste

**Right-click** almost anything to copy it:

- **Text boxes** (the link box, filters, sign-in fields, Settings): **Cut**, **Copy**, **Paste**,
  **Delete** and **Select All**. Token fields allow **Paste** only, so a token can't be copied back out.
- **The preview, hover previews and this guide:** select text, then **Copy**, or **Select All**.
- **A row in the table:** **Copy title**, **Copy row** (pastes into Excel as separate cells),
  **Copy link**, **Open in Notion**, **Tick** or **Untick**, **Tick all shown**, and **Copy all shown
  rows**. **Ctrl+C** copies the selected row.
- **Pages and databases in the left panel:** **Copy title** and **Copy link**.

## Step 5: Write and edit notes

Where your access allows it, you can add notes and change them, including in guest workspaces where you
were given **Can edit** access.

![Editing a note](images/note_editor.png)

- The green **New note** button at the top of the sidebar (or **Ctrl+N**, or **File → New note**) opens an
  empty note in the right-hand pane.
  In a database it is added as a new item; in a page, as a sub-page.
- **Edit** (or **F2**, or double-click a card) opens the selected note for editing.
- Type the **title**, fill in the **Fields** (lists such as **Status** offer the database's own options;
  dates are written as YYYY-MM-DD), then write the note.
- The text is formatted as you type. Markdown you type is converted straight away:
  `# `, `## ` or `### ` for headings, `- ` for a bulleted list, `1. ` for a numbered list, `[] ` for a
  to-do, `> ` for a quote, `**bold**`, `*italic*`, `~~strikethrough~~` and `` `code` ``; type three
  backticks and Enter for a code block, or `---` and Enter for a divider.
- The **formatting bar** above the note and **right-click → Format / Insert** add headings, lists, to-dos, quotes, callouts,
  code blocks, tables, dividers, links and pictures. **Enter** on an empty list item ends the
  list; **Tab** and **Shift+Tab** indent and outdent list items (Tkinter version).
- **Pictures:** the picture button (or **Insert → Image from computer…**) adds a picture from your
  computer; **Image from a link…** adds one from the web. In the PyQt6 version you can also paste a
  picture (**Ctrl+V**, e.g. a screenshot) or drag picture files into the note. Pictures are uploaded to
  Notion when you press **Save to Notion**; pictures already in the note stay as they are.
- **Save to Notion** (**Ctrl+S**) saves the note; the list reloads with the note selected. **Cancel**
  (**Esc**) leaves without saving, and asks first if you changed something.

If **New note** and **Edit** are greyed out and the note says **🔒 Read only**, your access to that
page or database is **Can view** or **Can comment**: ask its owner for **Can edit** access. Saved copies
(offline) cannot be changed. A note whose page holds sub-pages, embedded databases or files can only have
its title and fields edited here, so nothing is lost; edit its page content in Notion.

### Manage notes: delete, duplicate, change several at once

In a database where you can edit, **right-click** a card or a table row, or use the **File** menu:

- **Duplicate note** opens a copy (its fields and page content, titled *… (copy)*) in the editor as a new
  note. Change what you like, then **Save to Notion**.
- **Set a field…** gives one field the same value on every **ticked** note (or the selected one), for
  example **Status → Done** for a whole release. Leave the value empty to clear the field.
- **Delete…** moves the ticked notes (or the selected one) to **Notion's Trash**, after asking. You can
  restore them from Trash in Notion.

**File → Manage notes…** (**Ctrl+Shift+M**) opens every note of the database in one list, with a search
box, sortable columns and tick boxes, and the same three actions. It follows the database as it reloads.
Managing notes works in databases (a page and its sub-pages are never deleted from here), and not with
saved copies offline.

## Step 6: Filter your notes

![Filters and the hover preview](images/filters.png)

- **Quick filter:** type in the box above the table, for example a version number, a name or a word.
  Every column is searched.
- **Filters:** click **Filters** and build conditions with **Where *field* *condition* *value***, for
  example:
  - *Date* **is on or after** `2026-09-01`
  - *Status* **is** `Done`
  - *Description* **contains** `login`
- Click **+ Add filter** for more conditions. A note must match all of them. **Clear all** removes them.
- The value lists offer the values that exist in the database. Dates are written as `YYYY-MM-DD`.
- Filters are remembered for each database.

## Step 7: Export to Markdown, HTML or Word

1. Optional: tick the notes you want. In the cards, click the **tick box** in a card's top-right corner
   (or select a card and press **Space**); in the table, use the box in the first column. **Tick shown**
   ticks every note currently shown and **Untick all** clears them; both work in either view.
2. Click **Export…** above the open note, or press **Ctrl+E**.
3. Choose:
   - **Format:** Markdown (`.md`), HTML (a stand-alone web page) or a **Word document** (`.docx`), with
     real headings, lists, tables and links. In Word, open **View → Navigation Pane** to jump between
     notes.
   - **Which notes:** the ticked ones, or all the ones shown, with your filters applied.
   - **Layout:** one document with a table of contents, or one file per note plus an index.
4. Click **Export…**, choose where to save, and the app offers to open the result.

![The export window](images/export.png)

## Step 8: Settings and themes

Open **File → Settings…** (or **Ctrl+,**, or **Settings** at the foot of the sidebar). Pick a section
on the left; press **Apply** or **OK** to use your changes, or **Restore defaults** to start over.

![Settings: Account](images/settings.png)

- **General:** whether to reopen what you were viewing last time (off by default: the app starts on an
  empty page), how many recent items to keep, and clear the recent list or saved filters.
- **Account:** who you are signed in as, **Sign in… / Switch account…**, **Sign out**; your **profile
  picture** in the sidebar (your Notion profile photo, a picture from this computer, or your initials);
  and login options:
  keep me signed in, sign in automatically, and which tab the sign-in window opens on.
- **Appearance:** **Theme**: click a picture of the app in System, Evernote style, Light, Dark, Sepia,
  Ocean, Blue, Purple or High contrast; text size,
  Markdown formatting and hover previews.
- **Export:** the defaults for the export window and your default export folder.
- **Change log:** turn change logs on or off and choose the folder they are saved in (Step 9).
- **Offline:** keep copies for reading without a connection, and delete them (Step 10).
- **Updates:** how often to check for a new version and what to do when there is one (see below).

Click **Apply** or **OK** to save. **Restore defaults** resets the form only.

## Step 9: See what changed (change logs)

The app keeps a log of what changed in your workspaces, including guest workspaces:

- **Refresh workspaces (F5)** checks every workspace in the background. For each one that changed, it
  writes a log listing the pages and databases that were added, renamed or removed, and the notes inside
  databases that were added, edited (with the old and new value of each field, in full) or removed.
- When a note's **page content** changes, the log shows its full text as it is now and as it was before,
  and lists the lines that were added and removed. A new note's page content is included in full too.
- **Loading or reloading a page or database (Ctrl+R)** does the same for that one page or database.
- Each change says **who made it** (the person who last edited it in Notion), and the summary lists how
  many changes each person made. Each log also says who checked: the account you are signed in with.
  When Notion keeps an editor's name private, the summary says how many changes it could not attribute.
  Notion does not say who removed something.
- The first time, the app records a starting point; after that, a log is written only when something
  changed.

![The change logs window](images/change_logs.png)

To read the logs, open **View → Change logs…** (or **Ctrl+L**, or **Change logs** at the foot of the sidebar).
Logs are listed newest first; pick a workspace at the top to see only its logs. **Open** opens a log in
your usual app for Markdown or text files, **Open folder** shows the folder, and **Delete** removes a log.

The logs are Markdown files whose names show the workspace and the time, for example
`Change log - Acme Corp (guest) - 2026-10-08 14-32-05.md`, or
`Change log - Acme Corp (guest) · Release Notes - 2026-10-08 14-35-10.md` for a single database.
They are saved in **Documents\Notion Notes Reader\Change logs** unless you choose another folder in
**Settings → Change log**, where you can also:

- turn logs off for workspace refreshes, or for page and database loads;
- compare only the list of pages and databases (quicker for large workspaces);
- turn off comparing each note's page content (the app downloads the page content of new and edited
  notes to compare it);
- tick **Write a log even when nothing changed** to have a record of every refresh.

## Step 10: Read your notes offline

Everything you open is also saved on this computer, in a small local database (SQLite). Without a
connection, the app uses those saved copies instead:

- If Notion cannot be reached when the app starts, it opens the copies saved for the account you last
  used. The bottom-right corner says **Offline: saved copies**.
- Pages and databases you opened before open as usual; their title says **(saved copy, date)**. You
  can browse, filter, preview and export them.
- A note's page content is there if you opened it while online. To save the content of every note in
  a page or database at once, open it and choose **File → Save for offline use** (**Ctrl+Shift+S**).
  To do this automatically, tick it in **Settings → Offline**.
- Press **Refresh workspaces (F5)** to reconnect. Change logs are only written while online.

**View → Offline library…** (**Ctrl+Shift+O**) lists what is saved, with how many notes have their page
content saved, and lets you open or delete a saved copy. **Settings → Offline** switches saving off or
deletes every saved copy. Saved copies are kept per account in the app data folder; anyone who can sign
in to this Windows account can read them, so delete them on a shared computer.

## Updates

When a new version of the app is out, a bar appears along the top of the window:
**What's new** shows its release notes, **Install** downloads and installs it, and **✕** hides the bar.
The app closes, updates itself and opens again; your settings, sign-in and saved notes are kept.
**Help → Check for updates…** checks straight away.

In **Settings → Updates** choose:

- **Check for updates:** every time the app starts, once a day (the default), once a week, or never
  (only when you choose **Help → Check for updates…**).
- **When there is one:** tell me and let me choose when to install (the default); download it, then
  ask me to install; or download it and install when I close the app.

In the update window, **Skip this version** stops the app telling you about that version (a newer one is
still offered); **Stop skipping** in **Settings → Updates** undoes it. New versions come from the app's
GitHub releases page; nothing about you or your Notion account is sent.

## Signing out and switching account

- **Sign out:** **File → Sign out**, or **Settings → Account → Sign out**. The saved
  sign-in is removed from this computer.
- **Switch account:** **Settings → Account → Switch account…**, then sign in with the other account.

## Troubleshooting

- **A workspace or page is missing.** Make sure you signed in with the Notion account that was given
  access, then click **Refresh workspaces**. You can also paste a link to the page or database into the
  box at the top of the left panel.
- **"Session expired" or "Sign in again".** Notion has ended your session. Sign in again (Step 2).
- **Google or Microsoft sign-in is blocked.** Use the email login code, or the session token (Option B).
- **Something went wrong.** The app shows a message and saves the details in an error log
  (`error.log`). **Settings → General → Open app data folder** opens the folder that contains it.
- **The app is slow to start the first time.** The single-file version unpacks itself on the first start;
  later starts are quicker.

## Keyboard shortcuts

| Keys | Action |
|------|--------|
| F1 | Open this guide |
| Ctrl+C / Ctrl+X / Ctrl+V | Copy / cut / paste (Ctrl+C on the table copies the selected row) |
| Ctrl+A | Select all text in a text box or the preview |
| Ctrl+E | Export |
| Ctrl+R | Reload the current page or database |
| Ctrl+N | New note |
| Ctrl+Shift+M | Manage notes (delete, duplicate, set a field) |
| F2 | Edit the selected note |
| Ctrl+S | Save the note (while editing) |
| Ctrl+B / Ctrl+I / Ctrl+K | Bold / italic / link (while editing) |
| Ctrl+1 / Ctrl+2 / Ctrl+3 / Ctrl+0 | Heading 1 / 2 / 3 / normal text (while editing) |
| Esc | Leave the editor |
| Ctrl+L | Change logs |
| Ctrl+Shift+S | Save the current page or database for offline use |
| Ctrl+Shift+O | Offline library |
| F5 | Refresh workspaces |
| Ctrl+\\ | Hide or show the sidebar |
| Ctrl+, | Settings |
| Ctrl+Q | Exit |
| Space | Tick or untick the selected card (both versions) or table row (Tkinter version) |
| Alt+F / Alt+V / Alt+H | Open the File, View or Help menu (Tkinter version) |
