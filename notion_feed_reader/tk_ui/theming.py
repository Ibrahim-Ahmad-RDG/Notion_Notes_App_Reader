"""Apply themes to the Tkinter edition.

Every theme uses "clam", the ttk theme that honours custom colours, restyled
to match the PyQt6 edition: flat buttons, slim scroll bars without arrows,
segmented switches and a dark sidebar in the Evernote style. Labels use named styles
(Muted.TLabel, Link.TLabel, Error.TLabel) instead of fixed colours, so they
follow the theme too.
"""
from __future__ import annotations

import sys
import tkinter as tk
from tkinter import ttk

from notion_feed_reader import themes
from notion_feed_reader.themes import Theme

_current: Theme = themes.LIGHT


def current() -> Theme:
    return _current


def apply(root: tk.Misc, t: Theme) -> None:
    global _current
    _current = t
    style = ttk.Style(root)
    native = False  # "vista" ignores most colours, so every theme uses clam for one consistent look
    style.theme_use("clam")

    style.configure(".", background=t.window, foreground=t.text, fieldbackground=t.input,
                    bordercolor=t.border, lightcolor=t.button, darkcolor=t.button, troughcolor=t.window,
                    selectbackground=t.accent, selectforeground=t.accent_text, insertcolor=t.text,
                    arrowcolor=t.text, focuscolor=t.accent)
    style.map(".", foreground=[("disabled", t.muted)])
    style.configure("TFrame", background=t.window)
    style.configure("TLabel", background=t.window, foreground=t.text)
    style.configure("Muted.TLabel", foreground=t.muted)
    style.configure("Link.TLabel", foreground=t.link)
    banner = themes.mix(t.accent, t.window, 0.12)  # the "new version" bar
    style.configure("Banner.TFrame", background=banner)
    style.configure("Banner.TLabel", background=banner, foreground=t.text, font=(ui_family(), 10, "bold"))
    style.configure("Banner.TButton", background=banner, bordercolor=banner, lightcolor=banner, darkcolor=banner)
    style.map("Banner.TButton", background=[("pressed", t.border), ("active", themes.mix(t.accent, t.window, 0.22))])
    style.configure("Error.TLabel", foreground="#ff8a80" if t.dark else "#b00020")
    style.configure("TButton", background=t.button, foreground=t.text, bordercolor=t.border)
    style.map("TButton", background=[("disabled", t.window), ("pressed", t.border), ("active", t.alt_row)],
              foreground=[("disabled", t.muted)])
    style.configure("TMenubutton", background=t.button, foreground=t.text)
    style.map("TMenubutton", background=[("active", t.alt_row)])
    # Menu bar: flat buttons without the drop-down arrow, on the window colour.
    style.configure("Menubar.TFrame", background=t.window)
    style.layout("Menubar.TMenubutton", [("Menubutton.padding", {"sticky": "nswe", "children": [
        ("Menubutton.label", {"sticky": "nswe"})]})])
    style.configure("Menubar.TMenubutton", background=t.window, foreground=t.text, padding=(8, 3),
                    relief="flat", borderwidth=0)
    style.map("Menubar.TMenubutton", background=[("pressed", t.accent), ("active", t.alt_row)],
              foreground=[("pressed", t.accent_text), ("active", t.text)])
    themes.set_native_menus_dark(t.dark)  # drop-down menus are native Windows menus
    style.configure("TEntry", fieldbackground=t.input, foreground=t.text, insertcolor=t.text)
    style.configure("Hint.TEntry", fieldbackground=t.input, foreground=t.muted, insertcolor=t.text)
    style.configure("TCombobox", fieldbackground=t.input, foreground=t.text, background=t.button,
                    arrowcolor=t.text)
    style.map("TCombobox", fieldbackground=[("readonly", t.input)], foreground=[("readonly", t.text)],
              selectbackground=[("readonly", t.input)], selectforeground=[("readonly", t.text)])
    for name in ("TCheckbutton", "TRadiobutton"):
        style.configure(name, background=t.window, foreground=t.text, indicatorbackground=t.input,
                        indicatorforeground=t.text)
        style.map(name, background=[("active", t.window)], indicatorbackground=[("selected", t.input)])
    style.configure("Treeview", background=t.surface, fieldbackground=t.surface, foreground=t.text,
                    bordercolor=t.border)
    style.map("Treeview", background=[("selected", t.accent)], foreground=[("selected", t.accent_text)])
    style.configure("Treeview.Heading", background=t.button, foreground=t.text, bordercolor=t.border)
    style.map("Treeview.Heading", background=[("active", t.alt_row)])
    style.configure("TNotebook", background=t.window, bordercolor=t.border)
    style.configure("TNotebook.Tab", background=t.button, foreground=t.text, bordercolor=t.border)
    style.map("TNotebook.Tab", background=[("selected", t.surface)])
    style.configure("TLabelframe", background=t.window, bordercolor=t.border)
    style.configure("TLabelframe.Label", background=t.window, foreground=t.text)
    style.configure("TPanedwindow", background=t.window)
    style.configure("TSeparator", background=t.border)
    for name in ("TScrollbar", "Vertical.TScrollbar", "Horizontal.TScrollbar"):
        style.configure(name, background=t.button, troughcolor=t.window, bordercolor=t.border, arrowcolor=t.text)
    style.configure("Horizontal.TProgressbar", background=t.accent, troughcolor=t.window, bordercolor=t.border)
    _modern_styles(style, t, native)

    # Classic Tk widgets and combobox drop-down lists.
    root.configure(background=t.window)
    for pattern, value in (("*Toplevel.background", t.window),
                           ("*TCombobox*Listbox.background", t.input),
                           ("*TCombobox*Listbox.foreground", t.text),
                           ("*TCombobox*Listbox.selectBackground", t.accent),
                           ("*TCombobox*Listbox.selectForeground", t.accent_text)):
        root.option_add(pattern, value)
    _restyle_existing(root, t)
    title_bars(root, t)


def ui_family() -> str:
    """Windows 11's Segoe UI Variable where installed, else the default UI font."""
    from tkinter import font as tkfont
    try:
        families = set(tkfont.families())
    except tk.TclError:
        return "Segoe UI"
    for name in ("Segoe UI Variable Text", "Segoe UI"):
        if name in families:
            return name
    return tkfont.nametofont("TkDefaultFont").actual()["family"]


def _modern_styles(style: ttk.Style, t: Theme, native: bool) -> None:
    """The sidebar, the note pane and the button looks (flat, roomy; accent buttons for main actions)."""
    family = ui_family()
    from tkinter import font as tkfont
    for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont"):
        try:
            tkfont.nametofont(name).configure(family=family, size=10)
        except tk.TclError:
            pass
    side, side_in = t.side_bg, t.side_input
    flat = {} if native else {"lightcolor": t.button, "darkcolor": t.button}
    style.configure("TButton", padding=(10, 4), bordercolor=t.strong_border, **flat)
    style.map("TButton", background=[("disabled", t.window), ("pressed", t.accent_tint), ("active", t.hover)],
              foreground=[("disabled", t.muted)])
    style.configure("Treeview", rowheight=24)
    style.configure("Treeview.Heading", font=(family, 9, "bold"), foreground=t.muted, relief="flat", padding=(6, 4))
    for name, pad, size in (("Accent.TButton", (14, 5), 10), ("NewNote.TButton", (14, 8), 11)):
        style.configure(name, background=t.accent, foreground=t.accent_text, bordercolor=t.accent,
                        lightcolor=t.accent, darkcolor=t.accent, font=(family, size, "bold"), padding=pad,
                        focuscolor=t.accent_text)
        style.map(name, background=[("disabled", t.side_input if name.startswith("New") else t.alt_row),
                                    ("pressed", t.accent_hover), ("active", t.accent_hover)],
                  foreground=[("disabled", t.side_muted if name.startswith("New") else t.muted),
                              ("active", t.accent_text)],
                  bordercolor=[("disabled", t.side_input if name.startswith("New") else t.border)],
                  lightcolor=[("disabled", t.side_input if name.startswith("New") else t.alt_row)],
                  darkcolor=[("disabled", t.side_input if name.startswith("New") else t.alt_row)])
    style.configure("Sidebar.TFrame", background=side)
    style.configure("Sidebar.TLabel", background=side, foreground=t.side_text)
    style.configure("SidebarName.TLabel", background=side, foreground=t.side_text, font=(family, 10, "bold"))
    style.configure("SidebarMuted.TLabel", background=side, foreground=t.side_muted, font=(family, 9))
    style.configure("SidebarSection.TLabel", background=side, foreground=t.side_muted, font=(family, 8, "bold"))
    style.configure("Sidebar.Treeview", background=side, fieldbackground=side, foreground=t.side_text,
                    bordercolor=side, lightcolor=side, darkcolor=side, borderwidth=0, rowheight=26)
    style.map("Sidebar.Treeview", background=[("selected", t.side_active)], foreground=[("selected", t.side_text)])
    thumb = themes.mix(t.side_text, side, 0.25)
    style.configure("Sidebar.Vertical.TScrollbar", background=thumb, troughcolor=side, bordercolor=side,
                    arrowcolor=t.side_muted, lightcolor=thumb, darkcolor=thumb, gripcount=0)
    style.map("Sidebar.Vertical.TScrollbar", background=[("active", t.side_muted)])
    style.configure("Sidebar.TButton", background=side_in, foreground=t.side_text, bordercolor=side_in,
                    lightcolor=side_in, darkcolor=side_in, padding=(8, 3))
    style.map("Sidebar.TButton", background=[("active", t.side_active), ("pressed", t.side_active)],
              foreground=[("active", t.side_text)])
    style.configure("Nav.TButton", background=side, foreground=t.side_text, bordercolor=side, lightcolor=side,
                    darkcolor=side, anchor="w", padding=(10, 5), relief="flat", focuscolor=side)
    style.map("Nav.TButton", background=[("active", side_in), ("pressed", t.side_active)],
              foreground=[("active", t.side_text)], bordercolor=[("active", side_in)])
    style.configure("SidebarIcon.TButton", background=side, bordercolor=side, lightcolor=side, darkcolor=side,
                    padding=(3, 2), relief="flat", focuscolor=side, width=-2)
    style.map("SidebarIcon.TButton", background=[("active", side_in), ("pressed", t.side_active)],
              bordercolor=[("active", side_in)], lightcolor=[("active", side_in)], darkcolor=[("active", side_in)])
    for name, fg in (("Sidebar.TEntry", t.side_text), ("SidebarHint.TEntry", t.side_muted)):
        style.configure(name, fieldbackground=side_in, foreground=fg, insertcolor=t.side_text,
                        bordercolor=side_in, lightcolor=side_in, darkcolor=side_in, padding=(6, 4))
        style.map(name, bordercolor=[("focus", t.accent)])
    style.configure("TEntry", padding=(6, 4))
    style.configure("Hint.TEntry", padding=(6, 4))
    style.configure("Sidebar.TPanedwindow", background=side)
    style.configure("Sash", sashthickness=6, gripcount=0, background=t.border, lightcolor=t.border,
                    darkcolor=t.border, bordercolor=t.border)
    style.configure("Surface.TFrame", background=t.surface)
    style.configure("Surface.TLabel", background=t.surface, foreground=t.muted)
    style.configure("Bar.TFrame", background=t.surface)
    style.configure("Title.TLabel", font=(family, 15, "bold"))
    style.configure("Footer.TFrame", background=t.window)
    style.configure("Footer.TLabel", background=t.window, foreground=t.muted)
    style.configure("SurfaceText.TLabel", background=t.surface, foreground=t.text)
    style.configure("Surface.TCheckbutton", background=t.surface, foreground=t.text)
    style.map("Surface.TCheckbutton", background=[("active", t.surface)])
    style.configure("Surface.TSeparator", background=t.border)

    # Slim scroll bars without arrow buttons; the trough takes the colour of what they scroll.
    for orient, sticky in (("Vertical", "ns"), ("Horizontal", "ew")):
        style.layout(f"{orient}.TScrollbar", [(f"{orient}.Scrollbar.trough", {"sticky": sticky, "children": [
            (f"{orient}.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})]})])
        for prefix, trough in (("", t.surface), ("Pane.", t.list_bg)):
            style.configure(f"{prefix}{orient}.TScrollbar", background=t.strong_border, troughcolor=trough,
                            bordercolor=trough, lightcolor=t.strong_border, darkcolor=t.strong_border,
                            arrowsize=9, gripcount=0, relief="flat")
            style.map(f"{prefix}{orient}.TScrollbar", background=[("active", t.muted), ("pressed", t.muted)],
                      lightcolor=[("active", t.muted)], darkcolor=[("active", t.muted)])
    style.configure("Sidebar.Vertical.TScrollbar", arrowsize=9)

    # Text boxes and drop-downs: a soft outline that turns accent-coloured with the focus.
    for name in ("TEntry", "Hint.TEntry", "TCombobox", "TSpinbox"):
        style.configure(name, bordercolor=t.strong_border, lightcolor=t.input, darkcolor=t.input)
        style.map(name, bordercolor=[("focus", t.accent)], lightcolor=[("focus", t.accent_tint)])
    style.configure("TCombobox", arrowsize=12, padding=(6, 3))
    style.configure("Title.TEntry", fieldbackground=t.surface, foreground=t.text, bordercolor=t.surface,
                    lightcolor=t.surface, darkcolor=t.surface, insertcolor=t.text, padding=(0, 2))
    style.map("Title.TEntry", bordercolor=[("focus", t.surface)], lightcolor=[("focus", t.surface)])

    # Tool buttons (formatting bar, Filters, Fields) and the Cards / Table switch.
    for name, bg in (("Toolbutton", t.window), ("Surface.Toolbutton", t.surface)):
        style.configure(name, background=bg, foreground=t.text, bordercolor=bg, lightcolor=bg, darkcolor=bg,
                        padding=(5, 4), relief="flat", focuscolor=bg, width=-2)
        style.map(name, background=[("disabled", bg), ("selected", t.accent_tint), ("pressed", t.accent_tint),
                                    ("active", t.hover)],
                  bordercolor=[("selected", t.accent_tint), ("active", t.hover)],
                  lightcolor=[("selected", t.accent_tint), ("active", t.hover)],
                  darkcolor=[("selected", t.accent_tint), ("active", t.hover)],
                  foreground=[("disabled", t.muted)])
    seg = t.hover
    style.configure("Segment.TFrame", background=seg)
    style.configure("Segment.Toolbutton", background=seg, foreground=t.muted, bordercolor=seg, lightcolor=seg,
                    darkcolor=seg, padding=(12, 3), relief="flat", focuscolor=seg)
    style.map("Segment.Toolbutton", background=[("selected", t.surface), ("active", t.surface)],
              foreground=[("selected", t.text), ("active", t.text)],
              bordercolor=[("selected", t.border)], lightcolor=[("selected", t.surface)],
              darkcolor=[("selected", t.surface)])

    # Settings and other dialogs: flat tabs with the selected one on the page colour.
    style.configure("TNotebook", background=t.window, bordercolor=t.border, lightcolor=t.surface,
                    darkcolor=t.surface, tabmargins=(0, 4, 0, 0))
    style.configure("TNotebook.Tab", background=t.window, foreground=t.muted, bordercolor=t.border,
                    lightcolor=t.window, darkcolor=t.window, padding=(12, 5))
    style.map("TNotebook.Tab", background=[("selected", t.surface), ("active", t.hover)],
              foreground=[("selected", t.text), ("active", t.text)],
              lightcolor=[("selected", t.surface)], expand=[("selected", (0, 0, 0, 0))])
    style.configure("TLabelframe", bordercolor=t.border, lightcolor=t.window, darkcolor=t.window)
    style.configure("TLabelframe.Label", foreground=t.muted, font=(family, 9, "bold"))
    style.configure("TCheckbutton", indicatorbackground=t.input, indicatorforeground=t.accent,
                    indicatormargin=(0, 0, 6, 0))
    style.configure("TRadiobutton", indicatorbackground=t.input, indicatorforeground=t.accent,
                    indicatormargin=(0, 0, 6, 0))
    # Green ticks, like the PyQt6 edition.
    style.map("TCheckbutton", indicatorbackground=[("disabled", t.alt_row), ("selected", t.accent)],
              indicatorforeground=[("disabled", t.muted), ("selected", t.accent_text)])

    # Settings: section list, pages without tabs, cards, a link-style button.
    style.configure("SettingsSide.TFrame", background=t.window)
    style.configure("SettingsHeading.TLabel", background=t.window, foreground=t.text, font=(family, 14, "bold"))
    style.configure("SettingsNav.Toolbutton", background=t.window, foreground=t.muted, bordercolor=t.window,
                    lightcolor=t.window, darkcolor=t.window, anchor="w", padding=(10, 7), relief="flat",
                    focuscolor=t.window, width=18)
    style.map("SettingsNav.Toolbutton", background=[("selected", t.surface), ("active", t.hover)],
              foreground=[("selected", t.text), ("active", t.text)],
              bordercolor=[("selected", t.border), ("active", t.hover)],
              lightcolor=[("selected", t.surface), ("active", t.hover)],
              darkcolor=[("selected", t.surface), ("active", t.hover)])
    style.configure("Pages.TNotebook", background=t.surface, bordercolor=t.surface, lightcolor=t.surface,
                    darkcolor=t.surface, borderwidth=0, tabmargins=0, padding=0)
    style.layout("Pages.TNotebook.Tab", [])  # no tab strip: the section list picks the page
    style.configure("SettingsTitle.TLabel", background=t.surface, foreground=t.text, font=(family, 15, "bold"))
    style.configure("Card.TLabelframe", background=t.surface, bordercolor=t.border, lightcolor=t.surface,
                    darkcolor=t.surface, relief="solid", borderwidth=1)
    style.configure("Card.TLabelframe.Label", background=t.surface, foreground=t.muted,
                    font=(family, 9, "bold"))
    style.configure("Link.TButton", background=t.window, foreground=t.link, bordercolor=t.window,
                    lightcolor=t.window, darkcolor=t.window, relief="flat", padding=(2, 4), focuscolor=t.window)
    style.map("Link.TButton", background=[("active", t.window), ("pressed", t.window)],
              foreground=[("active", t.accent_hover)], bordercolor=[("active", t.window)],
              lightcolor=[("active", t.window)], darkcolor=[("active", t.window)])


_icons = None  # the app's Icons, for menu icons (set by the app)


def set_icons(icons) -> None:
    global _icons
    _icons = icons


def style_menu(menu: tk.Menu, t: Theme | None = None) -> tk.Menu:
    """Theme colours and line icons for a Tk menu (Tk draws popup menus itself on Windows, so they follow).
    Sub-menus are styled too. Returns the menu, so ``style_menu(menu).tk_popup(...)`` works."""
    from notion_feed_reader import icon_shapes
    t = t or _current
    try:
        menu.configure(background=t.surface, foreground=t.text, activebackground=t.accent_tint,
                       activeforeground=t.text, disabledforeground=t.muted, selectcolor=t.accent,
                       relief="flat", borderwidth=1, activeborderwidth=0, font=(ui_family(), 10))
        last = menu.index("end")
    except tk.TclError:
        return menu
    for i in range(0 if last is None else last + 1):
        kind = menu.type(i)
        if kind == "cascade":
            style_menu(menu.nametowidget(menu.entrycget(i, "menu")), t)
        if kind not in ("command", "cascade") or _icons is None:
            continue
        name = icon_shapes.menu_icon(menu.entrycget(i, "label"))
        if name:
            menu.entryconfigure(i, image=_icons.image(name, t.muted), compound="left")
        elif kind == "command":
            menu.entryconfigure(i, image=_icons.image("blank", t.muted), compound="left")  # keep labels aligned
    return menu


def autohide(sb: ttk.Scrollbar):
    """A yscrollcommand that shows the (vertical) scroll bar only while there is something to scroll."""
    def set_(first, last) -> None:
        if float(first) <= 0.0 and float(last) >= 1.0:
            sb.pack_forget()
        elif not sb.winfo_ismapped():
            sb.pack(side="right", fill="y")
        sb.set(first, last)
    return set_


def _restyle_existing(widget: tk.Misc, t: Theme) -> None:
    """Colour classic widgets that already exist (option_add only affects new ones)."""
    for child in widget.winfo_children():
        if isinstance(child, tk.Toplevel):
            child.configure(background=t.window)
        if isinstance(child, ttk.Combobox):
            try:
                popdown = child.tk.call("ttk::combobox::PopdownWindow", child)
                child.tk.call(f"{popdown}.f.l", "configure", "-background", t.input, "-foreground", t.text,
                              "-selectbackground", t.accent, "-selectforeground", t.accent_text)
            except tk.TclError:
                pass
        _restyle_existing(child, t)


def title_bars(root: tk.Misc, t: Theme) -> None:
    """Title bar in the theme's colours for the main window and every dialog."""
    for window in [root] + [w for w in _all_toplevels(root)]:
        set_title_bar(window, t)


def set_title_bar(window: tk.Misc, t: Theme | None = None) -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes
        hwnd = ctypes.windll.user32.GetParent(window.winfo_id())
        themes.style_title_bar(hwnd, t or _current)
    except (tk.TclError, Exception):
        pass


def _all_toplevels(widget: tk.Misc):
    for child in widget.winfo_children():
        if isinstance(child, tk.Toplevel):
            yield child
        yield from _all_toplevels(child)
