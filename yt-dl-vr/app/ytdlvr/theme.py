"""Dark theme for ttk, plus small reusable widgets."""
import sys
import tkinter as tk
from tkinter import ttk

BG = "#1b1c1f"
PANEL = "#24262b"
FIELD = "#2d3036"
BORDER = "#3a3d44"
FG = "#e8e9ec"
MUTED = "#9aa0aa"
ACCENT = "#7c5cf0"
ACCENT_HI = "#9b82ff"
SELECT = "#3d4a63"
OK = "#46a758"
WARN = "#f5a524"
FONT = ("Segoe UI", 10) if sys.platform == "win32" else ("DejaVu Sans", 10)
MONO = ("Consolas", 9) if sys.platform == "win32" else ("DejaVu Sans Mono", 9)


def apply(root):
    style = ttk.Style(root)
    style.theme_use("clam")
    root.configure(bg=BG)
    root.option_add("*Font", FONT)
    root.option_add("*TCombobox*Listbox.background", FIELD)
    root.option_add("*TCombobox*Listbox.foreground", FG)
    root.option_add("*TCombobox*Listbox.selectBackground", SELECT)
    root.option_add("*TCombobox*Listbox.selectForeground", FG)
    root.option_add("*Menu.background", PANEL)
    root.option_add("*Menu.foreground", FG)
    root.option_add("*Menu.activeBackground", SELECT)
    root.option_add("*Menu.activeForeground", FG)

    style.configure(".", background=BG, foreground=FG, fieldbackground=FIELD, bordercolor=BORDER,
                    lightcolor=PANEL, darkcolor=PANEL, troughcolor=PANEL, focuscolor=ACCENT,
                    selectbackground=SELECT, selectforeground=FG, insertcolor=FG, font=FONT)
    style.configure("TFrame", background=BG)
    style.configure("Panel.TFrame", background=PANEL)
    style.configure("TLabel", background=BG, foreground=FG)
    style.configure("Muted.TLabel", foreground=MUTED)
    style.configure("Panel.TLabel", background=PANEL)
    style.configure("Title.TLabel", font=(FONT[0], 13, "bold"))
    style.configure("Status.TLabel", background=PANEL, foreground=MUTED, padding=(8, 4))
    style.configure("TLabelframe", background=BG, bordercolor=BORDER, relief="solid")
    style.configure("TLabelframe.Label", background=BG, foreground=ACCENT_HI, font=(FONT[0], 10, "bold"))

    style.configure("TButton", background=FIELD, foreground=FG, bordercolor=BORDER, padding=(10, 4),
                    focusthickness=0)
    style.map("TButton", background=[("disabled", PANEL), ("pressed", SELECT), ("active", "#383c44")],
              foreground=[("disabled", MUTED)])
    style.configure("Accent.TButton", background=ACCENT, foreground="white", bordercolor=ACCENT)
    style.map("Accent.TButton", background=[("disabled", PANEL), ("pressed", "#5f43d1"), ("active", ACCENT_HI)])

    for w in ("TCheckbutton", "TRadiobutton"):
        style.configure(w, background=BG, foreground=FG, indicatorbackground=FIELD,
                        indicatorforeground=FG, indicatorcolor=FIELD, upperbordercolor=BORDER,
                        lowerbordercolor=BORDER)
        style.map(w, background=[("active", BG)], indicatorcolor=[("selected", ACCENT), ("pressed", SELECT)],
                  foreground=[("disabled", MUTED)])

    style.configure("TEntry", fieldbackground=FIELD, foreground=FG, bordercolor=BORDER, insertcolor=FG,
                    padding=4)
    style.map("TEntry", fieldbackground=[("disabled", PANEL)], bordercolor=[("focus", ACCENT)])
    style.configure("TCombobox", fieldbackground=FIELD, background=FIELD, foreground=FG, arrowcolor=FG,
                    bordercolor=BORDER, padding=3)
    style.map("TCombobox", fieldbackground=[("readonly", FIELD), ("disabled", PANEL)],
              foreground=[("disabled", MUTED)], selectbackground=[("readonly", FIELD)],
              selectforeground=[("readonly", FG)], bordercolor=[("focus", ACCENT)])
    style.configure("TSpinbox", fieldbackground=FIELD, background=FIELD, foreground=FG, arrowcolor=FG,
                    bordercolor=BORDER, padding=3)

    style.configure("TNotebook", background=BG, bordercolor=BORDER, tabmargins=(4, 4, 4, 0))
    style.configure("TNotebook.Tab", background=PANEL, foreground=MUTED, padding=(14, 6), bordercolor=BORDER)
    style.map("TNotebook.Tab", background=[("selected", BG)], foreground=[("selected", FG)],
              expand=[("selected", (1, 1, 1, 0))])

    style.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=FG, bordercolor=BORDER,
                    rowheight=24)
    style.map("Treeview", background=[("selected", SELECT)], foreground=[("selected", FG)])
    style.configure("Treeview.Heading", background=FIELD, foreground=FG, bordercolor=BORDER, relief="flat")
    style.map("Treeview.Heading", background=[("active", "#383c44")])

    for sb in ("TScrollbar", "Vertical.TScrollbar", "Horizontal.TScrollbar"):
        style.configure(sb, background=FIELD, troughcolor=PANEL, bordercolor=PANEL, lightcolor=FIELD,
                        darkcolor=FIELD, arrowcolor=MUTED, gripcount=0, arrowsize=12)
        style.map(sb, background=[("active", "#454a53"), ("pressed", SELECT)],
                  lightcolor=[("active", "#454a53")], darkcolor=[("active", "#454a53")])
    style.configure("Horizontal.TProgressbar", background=ACCENT, troughcolor=PANEL, bordercolor=BORDER,
                    lightcolor=ACCENT, darkcolor=ACCENT)
    style.configure("TSeparator", background=BORDER)
    return style


def text_widget(parent, **kw):
    t = tk.Text(parent, bg=PANEL, fg=FG, insertbackground=FG, selectbackground=SELECT, relief="flat",
                highlightthickness=1, highlightbackground=BORDER, highlightcolor=ACCENT, padx=6, pady=4, **kw)
    return t


def dark_titlebar(window):
    """Dark Windows title bar (Windows 10 20H1+ / 11)."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        window.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(window.winfo_id())
        val = ctypes.c_int(1)
        for attr in (20, 19):
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(val), ctypes.sizeof(val)) == 0:
                break
    except Exception:  # noqa: BLE001
        pass


class ScrollFrame(ttk.Frame):
    """A vertically scrollable frame; put widgets in .inner."""

    def __init__(self, parent, **kw):
        super().__init__(parent, **kw)
        self.canvas = tk.Canvas(self, bg=BG, highlightthickness=0, bd=0)
        self.vsb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas)
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win, width=e.width))
        self.canvas.configure(yscrollcommand=self.vsb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.vsb.pack(side="right", fill="y")
        self.bind_all("<MouseWheel>", self._wheel, add="+")
        self.bind_all("<Button-4>", lambda e: self._scroll(-1), add="+")
        self.bind_all("<Button-5>", lambda e: self._scroll(1), add="+")

    def _inside(self):
        w = self.winfo_containing(*self.winfo_pointerxy())
        while w is not None:
            if w is self:
                return True
            w = w.master
        return False

    def _wheel(self, e):
        if self._inside():
            self.canvas.yview_scroll(int(-e.delta / 120) or (-1 if e.delta > 0 else 1), "units")

    def _scroll(self, n):
        if self._inside():
            self.canvas.yview_scroll(n, "units")


def tree_with_scroll(parent, columns, headings, widths, height=10, selectmode="extended"):
    frame = ttk.Frame(parent)
    tree = ttk.Treeview(frame, columns=columns, show="headings", height=height, selectmode=selectmode)
    for c, h, w in zip(columns, headings, widths):
        tree.heading(c, text=h, anchor="w")
        tree.column(c, width=w, minwidth=30, stretch=(w >= 200), anchor="w")
    vsb = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=vsb.set)
    tree.grid(row=0, column=0, sticky="nsew")
    vsb.grid(row=0, column=1, sticky="ns")
    frame.rowconfigure(0, weight=1)
    frame.columnconfigure(0, weight=1)
    tree.tag_configure("odd", background="#272a30")
    tree.tag_configure("done", foreground="#7fd88f")
    tree.tag_configure("failed", foreground="#ff8a8d")
    tree.tag_configure("active", foreground="#ffd27a")
    tree.tag_configure("muted", foreground=MUTED)
    return frame, tree
