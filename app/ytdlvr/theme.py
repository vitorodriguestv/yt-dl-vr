"""Dark theme for ttk, plus small reusable widgets."""
import sys
import tkinter as tk
from tkinter import font as tkfont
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

# Screen zoom (1.0 at 100 %, 1.5 at 150 % ...). Set by apply(); fonts scale by
# themselves, but every size given in pixels must go through px().
SCALE = 1.0
_IMAGES = []  # keep indicator images alive


def px(n):
    return int(round(n * SCALE))


def _blend(c1, c2, t):
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(int(round(x + (y - x) * t)) for x, y in zip(a, b))


def _draw(master, size, paint, gap=0):
    """Small anti-aliased image. paint(x, y) -> colour or None, x/y in 0..1.
    gap: empty (see-through) pixels on the right, as space before the text."""
    img = tk.PhotoImage(master=master, width=size + gap, height=size)
    ss = 4
    rows, clear = [], []
    for y in range(size):
        row = []
        for x in range(size + gap):
            if x >= size:
                row.append(BG)
                clear.append((x, y))
                continue
            hits = {}
            for sy in range(ss):
                for sx in range(ss):
                    c = paint((x + (sx + 0.5) / ss) / size, (y + (sy + 0.5) / ss) / size)
                    hits[c] = hits.get(c, 0) + 1
            # mix the colours that cover this pixel
            colour, total = None, 0
            for c, n in hits.items():
                if c is None:
                    continue
                colour = c if colour is None else _blend(colour, c, n / (total + n))
                total += n
            if colour is None:
                row.append(BG)
                clear.append((x, y))
            else:
                row.append(_blend(BG, colour, total / (ss * ss)))
        rows.append("{" + " ".join(row) + "}")
    img.put(" ".join(rows))
    for x, y in clear:
        try:
            img.transparency_set(x, y, True)
        except (tk.TclError, AttributeError):
            break
    _IMAGES.append(img)
    return img


def _box(fill, border, tick=None):
    def paint(x, y):
        r = 0.18  # corner radius
        cx = min(max(x, r), 1 - r)
        cy = min(max(y, r), 1 - r)
        d = ((x - cx) ** 2 + (y - cy) ** 2) ** 0.5
        if d > r:
            return None
        if tick:
            # tick mark: two thick line segments
            for (x1, y1, x2, y2) in ((0.24, 0.52, 0.42, 0.70), (0.42, 0.70, 0.77, 0.30)):
                vx, vy = x2 - x1, y2 - y1
                t = max(0, min(1, ((x - x1) * vx + (y - y1) * vy) / (vx * vx + vy * vy)))
                if ((x - x1 - t * vx) ** 2 + (y - y1 - t * vy) ** 2) ** 0.5 < 0.075:
                    return tick
        inner = d <= r - 0.09 and 0.09 <= x <= 0.91 and 0.09 <= y <= 0.91
        return fill if inner else border
    return paint


def _circle(fill, border, dot=None):
    def paint(x, y):
        d = ((x - 0.5) ** 2 + (y - 0.5) ** 2) ** 0.5
        if d > 0.5:
            return None
        if dot and d < 0.2:
            return dot
        return fill if d < 0.41 else border
    return paint


def apply(root):
    global SCALE
    try:
        SCALE = max(1.0, root.winfo_fpixels("1i") / 96.0)
    except tk.TclError:
        SCALE = 1.0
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

    style.configure("TButton", background=FIELD, foreground=FG, bordercolor=BORDER, padding=(px(10), px(4)),
                    focusthickness=0)
    style.map("TButton", background=[("disabled", PANEL), ("pressed", SELECT), ("active", "#383c44")],
              foreground=[("disabled", MUTED)])
    style.configure("Accent.TButton", background=ACCENT, foreground="white", bordercolor=ACCENT)
    style.map("Accent.TButton", background=[("disabled", PANEL), ("pressed", "#5f43d1"), ("active", ACCENT_HI)])

    # Tick boxes and round buttons drawn at the screen's zoom (clam's are tiny).
    size = px(16)
    gap = px(7)
    box = _draw(root, size, gap=gap, paint=_box(FIELD, "#5a5f69"))
    box_on = _draw(root, size, gap=gap, paint=_box(ACCENT, ACCENT, tick="#ffffff"))
    box_off = _draw(root, size, gap=gap, paint=_box(PANEL, BORDER))
    try:
        style.element_create("Vr.Check.indicator", "image", box, ("disabled", box_off),
                             ("selected", box_on), sticky="")
    except tk.TclError:  # already made for this window
        pass
    rad = _draw(root, size, gap=gap, paint=_circle(FIELD, "#5a5f69"))
    rad_on = _draw(root, size, gap=gap, paint=_circle(ACCENT, ACCENT, dot="#ffffff"))
    rad_off = _draw(root, size, gap=gap, paint=_circle(PANEL, BORDER))
    try:
        style.element_create("Vr.Radio.indicator", "image", rad, ("disabled", rad_off),
                             ("selected", rad_on), sticky="")
    except tk.TclError:
        pass
    for w, el in (("TCheckbutton", "Vr.Check.indicator"), ("TRadiobutton", "Vr.Radio.indicator")):
        base = w[1:]
        style.layout(w, [(base + ".padding", {"sticky": "nswe", "children": [
            (el, {"side": "left", "sticky": ""}),
            (base + ".focus", {"side": "left", "sticky": "w", "children": [
                (base + ".label", {"sticky": "nswe"})]})]})])
        style.configure(w, background=BG, foreground=FG, padding=px(2), focusthickness=0)
        style.map(w, background=[("active", BG)], foreground=[("disabled", MUTED)])

    style.configure("TEntry", fieldbackground=FIELD, foreground=FG, bordercolor=BORDER, insertcolor=FG,
                    padding=px(4))
    style.map("TEntry", fieldbackground=[("disabled", PANEL)], bordercolor=[("focus", ACCENT)])
    style.configure("TCombobox", fieldbackground=FIELD, background=FIELD, foreground=FG, arrowcolor=FG,
                    bordercolor=BORDER, padding=px(3), arrowsize=px(15))
    style.map("TCombobox", fieldbackground=[("readonly", FIELD), ("disabled", PANEL)],
              foreground=[("disabled", MUTED)], selectbackground=[("readonly", FIELD)],
              selectforeground=[("readonly", FG)], bordercolor=[("focus", ACCENT)])
    style.configure("TSpinbox", fieldbackground=FIELD, background=FIELD, foreground=FG, arrowcolor=FG,
                    bordercolor=BORDER, padding=px(3), arrowsize=px(13))
    style.map("TSpinbox", fieldbackground=[("disabled", PANEL)], bordercolor=[("focus", ACCENT)])

    style.configure("TNotebook", background=BG, bordercolor=BORDER, tabmargins=(4, 4, 4, 0))
    style.configure("TNotebook.Tab", background=PANEL, foreground=MUTED, padding=(px(14), px(6)), bordercolor=BORDER)
    style.map("TNotebook.Tab", background=[("selected", BG)], foreground=[("selected", FG)],
              expand=[("selected", (1, 1, 1, 0))])

    line = tkfont.Font(root=root, font=FONT).metrics("linespace")
    style.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=FG, bordercolor=BORDER,
                    rowheight=line + px(8))
    style.map("Treeview", background=[("selected", SELECT)], foreground=[("selected", FG)])
    style.configure("Treeview.Heading", background=FIELD, foreground=FG, bordercolor=BORDER, relief="flat")
    style.map("Treeview.Heading", background=[("active", "#383c44")])

    for sb in ("TScrollbar", "Vertical.TScrollbar", "Horizontal.TScrollbar"):
        style.configure(sb, background=FIELD, troughcolor=PANEL, bordercolor=PANEL, lightcolor=FIELD,
                        darkcolor=FIELD, arrowcolor=MUTED, gripcount=0, arrowsize=px(14))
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


class AutoScrollbar(ttk.Scrollbar):
    """Scrollbar that hides itself when everything already fits. Use with grid."""

    needed = True

    def set(self, lo, hi):
        self.needed = not (float(lo) <= 0.0 and float(hi) >= 1.0)
        if self.needed:
            self.grid()
        else:
            self.grid_remove()
        super().set(lo, hi)


class ScrollFrame(ttk.Frame):
    """A vertically scrollable frame; put widgets in .inner."""

    def __init__(self, parent, **kw):
        super().__init__(parent, **kw)
        self.canvas = tk.Canvas(self, bg=BG, highlightthickness=0, bd=0)
        self.vsb = AutoScrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas)
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win, width=e.width))
        self.canvas.configure(yscrollcommand=self.vsb.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.vsb.grid(row=0, column=1, sticky="ns")
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)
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
        if self._inside() and self.vsb.needed:
            self.canvas.yview_scroll(int(-e.delta / 120) or (-1 if e.delta > 0 else 1), "units")

    def _scroll(self, n):
        if self._inside() and self.vsb.needed:
            self.canvas.yview_scroll(n, "units")


def tree_with_scroll(parent, columns, headings, widths, height=10, selectmode="extended"):
    frame = ttk.Frame(parent)
    tree = ttk.Treeview(frame, columns=columns, show="headings", height=height, selectmode=selectmode)
    for c, h, w in zip(columns, headings, widths):
        tree.heading(c, text=h, anchor="w")
        tree.column(c, width=px(w), minwidth=px(30), stretch=(w >= 200), anchor="w")
    vsb = AutoScrollbar(frame, orient="vertical", command=tree.yview)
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


def fit_columns(tree, rows=None, only=None, grow_only=True):
    """Widen columns so headings and cell text are not cut.

    rows: iterable of value tuples to measure (default: all rows in the tree).
    Columns that stretch (the wide ones) are left alone.
    """
    f = tkfont.Font(font=FONT)
    cols = list(tree["columns"])
    if rows is None:
        rows = [tree.item(i, "values") for i in tree.get_children()]
    need = {}
    for i, c in enumerate(cols):
        if only and c not in only:
            continue
        if tree.column(c, "stretch"):
            continue
        need[c] = f.measure(tree.heading(c, "text"))
    for vals in rows:
        for i, c in enumerate(cols):
            if c in need and i < len(vals):
                need[c] = max(need[c], f.measure(str(vals[i])))
    grown = 0
    for c, w in need.items():
        w += px(18)
        cur = int(tree.column(c, "width"))
        if not grow_only or w > cur:
            tree.column(c, width=w)
            grown += w - cur
    # Give the room back from the wide (stretching) columns, so nothing is pushed off the right edge.
    if grown > 0:
        for c in cols:
            if tree.column(c, "stretch"):
                cur = int(tree.column(c, "width"))
                take = min(grown, max(0, cur - px(220)))
                tree.column(c, width=cur - take)
                grown -= take
