"""The Settings window's sections, shared by both editions: name, a one-line description and an icon.

The names are also the keys used to open Settings on a section (e.g. "Account").
"""

PAGES = [
    ("General", "Start-up, the Recent list and saved data.", "settings"),
    ("Account", "Who is signed in, and how you sign in.", "account"),
    ("Appearance", "How the app looks. Changes show when you press Apply.", "appearance"),
    ("Export", "Defaults for the Export window.", "export"),
    ("Change log", "Record what changed in Notion between refreshes.", "history"),
    ("Offline", "Keep copies to read without a connection.", "offline"),
    ("Updates", "Get new versions of the app.", "update"),
]
