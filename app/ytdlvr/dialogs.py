"""Dialogs and the check-list widget."""
import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from . import paths, theme

CHECK, UNCHECK = "☑", "☐"


class CheckList(ttk.Frame):
    """Treeview with a tick column. Click a row (or press Space) to tick/untick."""

    def __init__(self, parent, columns, headings, widths, height=12, on_change=None):
        super().__init__(parent)
        cols = ("chk",) + tuple(columns)
        self.frame, self.tree = theme.tree_with_scroll(self, cols, ("",) + tuple(headings),
                                                       (34,) + tuple(widths), height=height)
        self.tree.column("chk", anchor="center", stretch=False)
        self.frame.pack(fill="both", expand=True)
        self.checked = set()
        self.on_change = on_change
        self.tree.bind("<Button-1>", self._click)
        self.tree.bind("<space>", self._space)
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(4, 0))
        ttk.Button(bar, text="Select all", command=self.select_all).pack(side="left")
        ttk.Button(bar, text="Select none", command=self.select_none).pack(side="left", padx=4)
        ttk.Button(bar, text="Invert", command=self.invert).pack(side="left")
        ttk.Button(bar, text="Tick highlighted", command=self.tick_selected).pack(side="left", padx=4)
        self.count = ttk.Label(bar, style="Muted.TLabel")
        self.count.pack(side="right")

    def set_rows(self, rows, checked=True):
        """rows: list of (key, values tuple)."""
        self.tree.delete(*self.tree.get_children())
        self.checked = set()
        for i, (key, values) in enumerate(rows):
            self.tree.insert("", "end", iid=str(key), values=(CHECK if checked else UNCHECK,) + tuple(values),
                             tags=("odd",) if i % 2 else ())
            if checked:
                self.checked.add(str(key))
        self._changed()

    def _set(self, iid, on):
        if on:
            self.checked.add(iid)
        else:
            self.checked.discard(iid)
        self.tree.set(iid, "chk", CHECK if on else UNCHECK)

    def _click(self, e):
        if self.tree.identify_region(e.x, e.y) != "cell":
            return
        iid = self.tree.identify_row(e.y)
        if iid and (self.tree.identify_column(e.x) == "#1" or not (e.state & 0x0005)):
            self._set(iid, iid not in self.checked)
            self._changed()

    def _space(self, _e):
        for iid in self.tree.selection():
            self._set(iid, iid not in self.checked)
        self._changed()
        return "break"

    def tick_selected(self):
        for iid in self.tree.selection():
            self._set(iid, True)
        self._changed()

    def select_all(self):
        for iid in self.tree.get_children():
            self._set(iid, True)
        self._changed()

    def select_none(self):
        for iid in self.tree.get_children():
            self._set(iid, False)
        self._changed()

    def invert(self):
        for iid in self.tree.get_children():
            self._set(iid, iid not in self.checked)
        self._changed()

    def _changed(self):
        self.count.configure(text=f"{len(self.checked)} of {len(self.tree.get_children())} selected")
        if self.on_change:
            self.on_change()

    def checked_keys(self):
        return [iid for iid in self.tree.get_children() if iid in self.checked]


class Dialog(tk.Toplevel):
    def __init__(self, parent, title, width=560, height=None):
        super().__init__(parent)
        self.withdraw()
        self.title(title)
        self.configure(bg=theme.BG)
        # On Windows a transient window of a hidden parent stays hidden too.
        if parent.winfo_viewable():
            self.transient(parent)
        self.result = None
        self.body = ttk.Frame(self, padding=14)
        self.body.pack(fill="both", expand=True)
        self.protocol("WM_DELETE_WINDOW", self.cancel)
        self.bind("<Escape>", lambda e: self.cancel())
        self._size = (width, height)

    def show(self):
        self.update_idletasks()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        w = min(max(theme.px(self._size[0]), self.winfo_reqwidth()), int(sw * 0.92))
        h = min(theme.px(self._size[1]) if self._size[1] else self.winfo_reqheight(), int(sh * 0.88))
        px, py = self.master.winfo_rootx(), self.master.winfo_rooty()
        pw, ph = self.master.winfo_width(), self.master.winfo_height()
        if pw > 1 and self.master.winfo_viewable():
            x = px + max(0, (pw - w) // 2)
            y = py + max(0, (ph - h) // 3)
        else:  # no visible parent (first run): centre on the screen
            x, y = max(0, (sw - w) // 2), max(0, (sh - h) // 3)
        self.geometry(f"{w}x{h}+{x}+{y}")
        self.deiconify()
        self.lift()
        self.attributes("-topmost", True)
        self.after(400, lambda: self.attributes("-topmost", False))
        self.focus_force()
        theme.dark_titlebar(self)
        self.grab_set()
        self.wait_window()
        return self.result

    def cancel(self):
        self.result = None
        self.destroy()


class AskDialog(Dialog):
    """Ask for one or more text fields."""

    def __init__(self, parent, title, fields, ok_text="OK"):
        super().__init__(parent, title, width=520)
        self.vars = {}
        for i, (key, label, default) in enumerate(fields):
            ttk.Label(self.body, text=label).grid(row=i, column=0, sticky="w", pady=4, padx=(0, 8))
            v = tk.StringVar(value=default)
            e = ttk.Entry(self.body, textvariable=v)
            e.grid(row=i, column=1, sticky="ew", pady=4)
            if i == 0:
                e.focus_set()
            self.vars[key] = v
        self.body.columnconfigure(1, weight=1)
        bar = ttk.Frame(self.body)
        bar.grid(row=len(fields), column=0, columnspan=2, sticky="e", pady=(10, 0))
        ttk.Button(bar, text="Cancel", command=self.cancel).pack(side="right")
        ttk.Button(bar, text=ok_text, style="Accent.TButton", command=self.ok).pack(side="right", padx=6)
        self.bind("<Return>", lambda e: self.ok())

    def ok(self):
        self.result = {k: v.get().strip() for k, v in self.vars.items()}
        self.destroy()


class PickDialog(Dialog):
    """Pick items from a list with select all / none."""

    def __init__(self, parent, title, intro, rows, headings, widths, ok_text="Add to queue", checked=True):
        super().__init__(parent, title, width=900, height=560)
        ttk.Label(self.body, text=intro, wraplength=theme.px(850)).pack(anchor="w", pady=(0, 8))
        self.list = CheckList(self.body, [f"c{i}" for i in range(len(headings))], headings, widths, height=14)
        self.list.pack(fill="both", expand=True)
        self.list.set_rows(rows, checked=checked)
        bar = ttk.Frame(self.body)
        bar.pack(fill="x", pady=(10, 0))
        ttk.Button(bar, text="Cancel", command=self.cancel).pack(side="right")
        ttk.Button(bar, text=ok_text, style="Accent.TButton", command=self.ok).pack(side="right", padx=6)

    def ok(self):
        self.result = self.list.checked_keys()
        self.destroy()


class ProgressDialog(tk.Toplevel):
    """Non-blocking window that shows tool downloads."""

    def __init__(self, parent, title="Getting yt-dl-vr ready"):
        super().__init__(parent)
        self.title(title)
        self.configure(bg=theme.BG)
        self.transient(parent)
        self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", lambda: None)
        f = ttk.Frame(self, padding=16)
        f.pack(fill="both", expand=True)
        self.label = ttk.Label(f, text="Starting…", width=60)
        self.label.pack(anchor="w")
        self.bar = ttk.Progressbar(f, length=theme.px(440), maximum=100)
        self.bar.pack(fill="x", pady=10)
        self.detail = ttk.Label(f, text="", style="Muted.TLabel")
        self.detail.pack(anchor="w")
        self.update_idletasks()
        x = parent.winfo_rootx() + theme.px(120)
        y = parent.winfo_rooty() + theme.px(120)
        self.geometry(f"+{x}+{y}")
        theme.dark_titlebar(self)

    def set(self, label, done, total):
        self.label.configure(text=f"Downloading {label}…")
        if total:
            self.bar.configure(mode="determinate")
            self.bar["value"] = done * 100 / total
            self.detail.configure(text=f"{done / 1048576:.1f} of {total / 1048576:.1f} MB")
        else:
            self.detail.configure(text=f"{done / 1048576:.1f} MB")

    def message(self, text):
        self.label.configure(text=text)


class SetupDialog(Dialog):
    """First-run setup: where to keep the app and where to save downloads."""

    FOLDER = "yt-dl-vr"

    def __init__(self, parent, app_folder, download_dir, is_win):
        super().__init__(parent, "Welcome to yt-dl-vr", width=860)
        if paths.FROZEN and paths.IS_WIN:
            # Per-user programs folder: never needs administrator rights.
            base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
            app_folder = os.path.join(base, "Programs", self.FOLDER)
        ttk.Label(self.body, text="Welcome to yt-dl-vr", style="Title.TLabel").grid(row=0, column=0, columnspan=3, sticky="w")
        intro = ttk.Label(self.body, style="Muted.TLabel", wraplength=theme.px(820), text=(
            "Choose a folder for the app. yt-dl-vr copies itself there and keeps all its files "
            "inside it: yt-dlp, ffmpeg, settings, queue and history. Nothing is installed elsewhere. "
            "The tools are downloaded on first start (about 170 MB)."))
        intro.grid(row=1, column=0, columnspan=3, sticky="w", pady=(4, 12))
        # Wrap the text at the window's width, whatever it is.
        self.body.bind("<Configure>", lambda e: intro.configure(wraplength=max(200, e.width - theme.px(30))))
        self.app_var = tk.StringVar(value=app_folder)
        self.dl_var = tk.StringVar(value=download_dir)
        self.desk_var = tk.BooleanVar(value=True)
        self.start_var = tk.BooleanVar(value=True)
        for r, (label, var, sub) in enumerate((("App folder", self.app_var, True),
                                               ("Save downloads to", self.dl_var, False)), start=2):
            ttk.Label(self.body, text=label).grid(row=r, column=0, sticky="w", pady=4)
            ttk.Entry(self.body, textvariable=var, width=70).grid(row=r, column=1, sticky="ew", padx=6)
            ttk.Button(self.body, text="Browse…", command=lambda v=var, s=sub: self._browse(v, s)).grid(row=r, column=2)
        ttk.Label(self.body, style="Muted.TLabel",
                  text=f"A “{self.FOLDER}” folder is added to the folder you pick. You can change the name here."
                  ).grid(row=4, column=1, sticky="w", padx=6)
        if is_win:
            ttk.Checkbutton(self.body, text="Desktop shortcut", variable=self.desk_var).grid(row=5, column=1, sticky="w", pady=(8, 0))
            ttk.Checkbutton(self.body, text="Start menu shortcut", variable=self.start_var).grid(row=6, column=1, sticky="w")
        self.body.columnconfigure(1, weight=1)
        bar = ttk.Frame(self.body)
        bar.grid(row=7, column=0, columnspan=3, sticky="e", pady=(14, 0))
        ttk.Button(bar, text="Cancel", command=self.cancel).pack(side="right")
        ttk.Button(bar, text="Install here", style="Accent.TButton", command=self.ok).pack(side="right", padx=6)

    def _browse(self, var, add_folder=False):
        d = filedialog.askdirectory(parent=self, initialdir=var.get() if os.path.isdir(var.get()) else None)
        if d:
            d = os.path.normpath(d)
            if add_folder and os.path.basename(d).lower() != self.FOLDER:
                d = os.path.join(d, self.FOLDER)  # the app gets its own folder by default
            var.set(d)

    @staticmethod
    def _writable(folder):
        try:
            os.makedirs(folder, exist_ok=True)
            test = os.path.join(folder, ".yt-dl-vr-write-test")
            with open(test, "w") as f:
                f.write("ok")
            os.remove(test)
            return True
        except OSError:
            return False

    def ok(self):
        app = os.path.normpath(self.app_var.get().strip())
        dl = os.path.normpath(self.dl_var.get().strip())
        if not app or app == ".":
            return
        # The user may rename the folder; only warn when it already holds other things.
        try:
            other = [n for n in os.listdir(app) if n.lower() not in (
                "bin", "data", paths.EXE_NAME.lower(), "yt-dl-vr.new.exe", "yt-dl-vr.old.exe", "desktop.ini")]
        except OSError:
            other = []
        if other and not messagebox.askyesno(
                "yt-dl-vr", f"This folder already has other files in it:\n{app}\n\n"
                "yt-dl-vr will add its own files (bin, data, yt-dl-vr.exe) there.\n"
                f"Install here anyway? Choose No to go back and add \\{self.FOLDER} to the path.", parent=self):
            return
        for label, folder in (("app folder", app), ("downloads folder", dl)):
            if not self._writable(folder):
                messagebox.showwarning(
                    "yt-dl-vr", f"Can't save files in the {label}:\n{folder}\n\n"
                    "Windows protects this place (for example Program Files).\n"
                    "Please choose another folder, such as one inside your user folder.", parent=self)
                return
        self.result = {"app": app, "download": dl,
                       "desktop": self.desk_var.get(), "startmenu": self.start_var.get()}
        self.destroy()
