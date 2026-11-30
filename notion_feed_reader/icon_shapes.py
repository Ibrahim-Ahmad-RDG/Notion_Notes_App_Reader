"""The app's line icons as SVG drawings (24 x 24, 2 px strokes, round caps), shared by both editions.

The PyQt6 edition renders them directly; the Tkinter edition uses masks made from them by
tools/make_tk_icons.py (Tk 8.6 cannot load SVG).
"""

ICONS = {
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "edit": '<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="m13.5 6.5 4 4"/>',
    "external": '<path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/>',
    "export": '<path d="M12 15V3M7 8l5-5 5 5M5 14v6h14v-6"/>',
    "offline": '<path d="M12 3v12M7 10l5 5 5-5M5 21h14"/>',
    "history": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "settings": '<path d="M4 6h9M17 6h3M4 12h3M11 12h9M4 18h11M19 18h1"/><circle cx="15" cy="6" r="2"/>'
                '<circle cx="9" cy="12" r="2"/><circle cx="17" cy="18" r="2"/>',
    "filter": '<path d="M4 6h16M7 12h10M10 18h4"/>',
    "cards": '<rect x="4" y="4" width="16" height="6" rx="1.5"/><rect x="4" y="14" width="16" height="6" rx="1.5"/>',
    "table": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 10h18M3 15h18M9 4v16"/>',
    "lock": '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
    "workspace": '<path d="M4 21V5a2 2 0 0 1 2-2h7a2 2 0 0 1 2 2v16M15 9h3a2 2 0 0 1 2 2v10M2.5 21h19'
                 'M8 7.5h3M8 11.5h3M8 15.5h3"/>',
    "teamspace": '<circle cx="9" cy="8" r="3.2"/><path d="M3 20a6 6 0 0 1 12 0M16 4.8a3.2 3.2 0 0 1 0 6.4'
                 'M17.5 14.2A6 6 0 0 1 21 20"/>',
    "folder": '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    "page": '<path d="M6 3h8.5L19 7.5V21H6z"/><path d="M14 3v5h5M9 13h6M9 17h6"/>',
    "database": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 10h18M9 10v10"/>',
    "pin": '<path d="M12 17v5M9 3h6l-1 7 4 3H6l4-3z"/>',
    "code": '<path d="m8 7-5 5 5 5M16 7l5 5-5 5"/>',
    "link": '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 '
            '5.7 5.7l1-1"/>',
    "bullet": '<path d="M9 6h11M9 12h11M9 18h11"/><circle cx="4.5" cy="6" r="1.2" fill="#000"/>'
              '<circle cx="4.5" cy="12" r="1.2" fill="#000"/><circle cx="4.5" cy="18" r="1.2" fill="#000"/>',
    "number": '<path d="M10 6h10M10 12h10M10 18h10M4 4.5 5.5 4v4.5M3.6 14.2c.4-.8 2.6-1.1 2.6.4 0 1.1-2.6 1.8-2.6 '
              '3.4h2.8"/>',
    "todo": '<rect x="3.5" y="3.5" width="17" height="17" rx="3"/><path d="m8 12 3 3 5-6"/>',
    "quote": '<path d="M5 5v14M10 8h10M10 12h10M10 16h6"/>',
    "callout": '<path d="M9 18h6M10 21.5h4M12 2.5a6.5 6.5 0 0 0-3.8 11.8V16h7.6v-1.7A6.5 6.5 0 0 0 12 2.5z"/>',
    "codeblock": '<rect x="3" y="3.5" width="18" height="17" rx="3"/><path d="m10 9-3 3 3 3M14 9l3 3-3 3"/>',
    "divider": '<path d="M3 12h18"/><path d="M8 6h8M8 18h8" opacity=".45"/>',
    "image": '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="1.6"/>'
             '<path d="m21 16-5-5-9 9"/>',
    "chevron": '<path d="m7 10 5 5 5-5"/>',
    "account": '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
    "appearance": '<circle cx="12" cy="12" r="9"/><path d="M12 3a9 9 0 0 0 0 18z" fill="#000"/>',
    "blank": '',
    "checkbox": '<rect x="3.5" y="3.5" width="17" height="17" rx="4"/>',
    "checkbox_fill": '<rect x="3.5" y="3.5" width="17" height="17" rx="4" fill="#000"/>',
    "tick": '<path d="m7.5 12.5 3 3 6-7"/>',
    "check": '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
    "copy": '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/>',
    "cut": '<circle cx="6" cy="18" r="3"/><circle cx="18" cy="18" r="3"/><path d="M8.2 15.8 19 4M15.8 15.8 5 4"/>',
    "paste": '<rect x="5" y="4" width="14" height="17" rx="2"/><path d="M9 4V3h6v1M9 9h6M9 13h6M9 17h3"/>',
    "trash": '<path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"/>',
    "refresh": '<path d="M20 11a8 8 0 1 0-2.3 5.7M20 4v7h-7"/>',
    "update": '<path d="M12 3v11M7.5 9.5 12 14l4.5-4.5M4 15v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3"/>',
    "sidebar": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16M5.5 8h1M5.5 11h1"/>',
    "layout": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M8 4v16M14 4v16"/>',
    "help": '<circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6v.6M12 17.5v.01"/>',
    "signout": '<path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3M10 17l5-5-5-5M15 12H4"/>',
    "signin": '<path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3M8 17l5-5-5-5M13 12H3"/>',
    "select": '<path d="M4 7V5a1 1 0 0 1 1-1h2M17 4h2a1 1 0 0 1 1 1v2M20 17v2a1 1 0 0 1-1 1h-2M7 20H5a1 1 0 0 1-1-1v-2"/>'
              '<path d="M9 9h6v6H9z"/>',
}


# Menu commands -> icon, matched on the start of the command's name (case, "&" and "…" ignored).
MENU_ICONS = [
    ("open in notion", "external"), ("copy link", "link"), ("copy", "copy"), ("cut", "cut"), ("paste", "paste"),
    ("select all", "select"), ("edit note", "edit"), ("new note", "plus"), ("load into", "database"),
    ("open", "page"), ("pin to top", "pin"), ("unpin", "pin"), ("remove", "trash"), ("clear", "trash"),
    ("delete", "trash"), ("export", "export"), ("save for offline", "offline"), ("offline library", "offline"),
    ("change logs", "history"), ("settings", "settings"), ("account", "account"), ("sign in", "signin"),
    ("sign out", "signout"), ("exit", "signout"), ("refresh", "refresh"), ("reload", "refresh"),
    ("check for updates", "update"), ("install", "update"), ("show sidebar", "sidebar"), ("reset layout", "layout"),
    ("getting started", "help"), ("about", "help"), ("tick", "todo"), ("untick", "todo"), ("theme", "appearance"),
    ("inline code", "code"), ("link", "link"), ("bulleted list", "bullet"), ("numbered list", "number"),
    ("to-do", "todo"), ("quote", "quote"), ("callout", "callout"), ("code block", "codeblock"),
    ("table", "table"), ("divider", "divider"), ("image", "image"),
]


def menu_icon(label: str) -> str:
    """The icon for a menu command, or "" (headings like Bold or H1 have none)."""
    text = label.replace("&", "").replace("…", "").strip().lower()
    return next((icon for start, icon in MENU_ICONS if text.startswith(start)), "")


def svg(name: str, colour: str = "#000", stroke: float = 2.0, shift: float = 0.0) -> str:
    """A complete SVG document for icon ``name`` in ``colour`` (``shift`` moves it, in view-box units)."""
    body = ICONS[name].replace('fill="#000"', f'fill="{colour}"')
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
            f'stroke="{colour}" stroke-width="{stroke:g}" stroke-linecap="round" stroke-linejoin="round">'
            f'<g transform="translate({shift:g} {shift:g})">{body}</g></svg>')
