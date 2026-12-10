"""Shared terminal-inspired palette for the desktop panel."""
from tkinter import font, ttk

BG = "#0c1720"
SURFACE = "#142637"
HAIRLINE = "#2e4658"
TEXT = "#e5eff5"
MUTED = "#acbfcc"
GREEN = "#75efb7"
AMBER = "#ffc47c"
RED = "#ff9d9b"
SELECT = "#26555a"


def apply(root):
    root.configure(background=BG)
    root.option_add("*TCombobox*Listbox.background", SURFACE)
    root.option_add("*TCombobox*Listbox.foreground", TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", SELECT)
    fixed = font.nametofont("TkFixedFont", root)
    title = (fixed.actual("family"), 21, "bold")
    code = (fixed.actual("family"), 10)
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", background=BG, foreground=TEXT, bordercolor=HAIRLINE,
                    lightcolor=BG, darkcolor=BG, focuscolor=GREEN)
    style.configure("Heading.TLabel", foreground=GREEN, font=title)
    style.configure("Meta.TLabel", foreground=MUTED, font=code)
    style.configure("LabTitle.TLabel", foreground=GREEN, font=(code[0], 14, "bold"))
    style.configure("TNotebook", background=BG, bordercolor=HAIRLINE)
    style.configure("TNotebook.Tab", padding=(13, 7), background=SURFACE)
    style.map("TNotebook.Tab", background=[("selected", SELECT)], foreground=[("selected", GREEN)])
    style.configure("Treeview", background=SURFACE, fieldbackground=SURFACE, foreground=TEXT, rowheight=24)
    style.configure("Treeview.Heading", background=BG, foreground=GREEN)
    style.map("Treeview", background=[("selected", SELECT)], foreground=[("selected", TEXT)])
    style.configure("TButton", background=SURFACE, padding=(8, 5))
    style.map("TButton", background=[("active", SELECT)], foreground=[("disabled", MUTED)])
    style.configure("TEntry", fieldbackground=SURFACE, foreground=TEXT, insertcolor=GREEN)
    style.configure("TCombobox", fieldbackground=SURFACE, foreground=TEXT, arrowcolor=GREEN)
    style.map("TCombobox", fieldbackground=[("readonly", SURFACE)], foreground=[("readonly", TEXT)],
              selectbackground=[("readonly", SELECT)], selectforeground=[("readonly", TEXT)])
    style.configure("TLabelframe.Label", foreground=GREEN)
