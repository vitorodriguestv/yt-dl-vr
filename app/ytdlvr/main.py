"""yt-dl-vr main window."""
import copy
import datetime as dt
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import tkinter as tk
import uuid
from tkinter import filedialog, messagebox, ttk

from . import APP_NAME, VERSION, dialogs, engine, paths, store, theme, updater

try:
    from tkinterdnd2 import DND_FILES, DND_TEXT, TkinterDnD
    BaseTk = TkinterDnD.Tk
    HAS_DND = True
except Exception:  # noqa: BLE001
    BaseTk = tk.Tk
    HAS_DND = False

QUALITY = [("Best available (up to 8K)", "best"), ("4320p (8K)", "4320"), ("2160p (4K)", "2160"),
           ("1440p (2K)", "1440"), ("1080p (Full HD)", "1080"), ("720p (HD)", "720"), ("480p", "480"),
           ("360p", "360"), ("Smallest file", "worst")]
CONTAINERS = [("MP4", "mp4"), ("MKV (best for 4K/8K)", "mkv"), ("WebM", "webm"), ("Keep original", "any")]
CODECS = [("Any", "any"), ("H.264 (most compatible)", "h264"), ("VP9", "vp9"), ("AV1", "av1")]
AUDIO_FORMATS = [("MP3", "mp3"), ("AAC", "aac"), ("M4A", "m4a"), ("Opus", "opus"), ("FLAC (lossless)", "flac"),
                 ("WAV", "wav"), ("Vorbis (OGG)", "vorbis"), ("Keep original", "best")]
AUDIO_QUALITY = [("Best (VBR 0)", "0"), ("High (VBR 2)", "2"), ("Medium (VBR 5)", "5"), ("320 kbps", "320K"),
                 ("256 kbps", "256K"), ("192 kbps", "192K"), ("128 kbps", "128K")]
GROUP = [("Auto: when extra files are saved", "auto"), ("Always", "always"), ("Never", "never")]
MODES = [("Video", "video"), ("Audio only", "audio"), ("Metadata only (no video)", "metadata"),
         ("Thumbnails only", "thumbs")]
BROWSERS = ["none", "firefox", "chrome", "edge", "brave", "opera", "vivaldi", "chromium"]
TEMPLATE_VARS = [("Title", "%(title)s"), ("Video ID", "%(id)s"), ("Upload date (YYYYMMDD)", "%(upload_date)s"),
                 ("Upload date (YYYY-MM-DD)", "%(upload_date>%Y-%m-%d)s"), ("Channel", "%(channel)s"),
                 ("Uploader", "%(uploader)s"), ("Playlist", "%(playlist)s"),
                 ("Playlist index", "%(playlist_index)03d"), ("Resolution", "%(resolution)s"),
                 ("Extension (keep at end)", "%(ext)s")]
SAMPLE = {"title": "My Video", "id": "dQw4w9WgXcQ", "upload_date": "20261202", "channel": "Some Channel",
          "uploader": "Some Channel", "playlist": "My Playlist", "playlist_title": "My Playlist",
          "playlist_index": 1, "resolution": "1920x1080", "ext": "mp4"}


class Choice:
    """Readonly combobox that shows labels but stores values in a StringVar."""

    def __init__(self, parent, var, pairs, width=30):
        self.var = var
        self.pairs = pairs
        self.to_val = {lab: val for lab, val in pairs}
        self.to_lab = {val: lab for lab, val in pairs}
        self.shown = tk.StringVar(value=self.to_lab.get(var.get(), pairs[0][0]))
        self.box = ttk.Combobox(parent, textvariable=self.shown, values=[p[0] for p in pairs],
                                state="readonly", width=width)
        self.box.bind("<<ComboboxSelected>>", lambda e: var.set(self.to_val[self.shown.get()]))
        var.trace_add("write", lambda *a: self.shown.set(self.to_lab.get(var.get(), self.shown.get())))

    def grid(self, **kw):
        self.box.grid(**kw)
        return self


def open_path(path, select=False):
    if not path:
        return
    try:
        if paths.IS_WIN:
            if select and os.path.exists(path):
                subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
            else:
                os.startfile(path)  # type: ignore[attr-defined]
        else:
            subprocess.Popen(["xdg-open", path if not select else os.path.dirname(path)])
    except Exception as e:  # noqa: BLE001
        messagebox.showerror(APP_NAME, f"Could not open:\n{path}\n\n{e}")


class App(BaseTk):
    def __init__(self):
        super().__init__()
        paths.ensure_dirs()
        self.settings = store.load_settings()
        self.presets = store.load_presets()
        self.items = store.load_json(paths.QUEUE_FILE, [])
        self.history = store.load_json(paths.HISTORY_FILE, [])
        self._repair_history()
        self.watched = store.load_json(paths.WATCHED_FILE, [])
        self.events = queue.Queue()
        self.calls = queue.Queue()
        self.jobs = {}
        self.stop_intent = {}
        self.running = False
        self.tools_ready = False
        self.finished_this_run = 0
        self.analysis = None
        self.log_buffer = []
        self.progress_dlg = None
        self._save_after = None
        self._last_clip = None

        theme.apply(self)
        self.title(f"{APP_NAME}  {VERSION}")
        geo = self.settings.get("geometry") or "1100x760"
        if geo == "1100x760":  # default size: grow with the screen zoom
            sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
            geo = f"{min(theme.px(1100), int(sw * 0.92))}x{min(theme.px(760), int(sh * 0.88))}"
        self.geometry(geo)
        self.minsize(min(theme.px(900), int(self.winfo_screenwidth() * 0.8)),
                     min(theme.px(620), int(self.winfo_screenheight() * 0.8)))
        self._set_icon()
        self.protocol("WM_DELETE_WINDOW", self.on_close)

        self.ov = {}
        for k, v in store.DEFAULT_OPTIONS.items():
            self.ov[k] = tk.BooleanVar(value=v) if isinstance(v, bool) else tk.StringVar(value=str(v))
        self.set_options(self.settings["options"])

        self._build()
        self.after(100, self._poll)
        self.after(1200, self._clip_tick)
        self.after(200, self._startup)
        self.after(50, lambda: theme.dark_titlebar(self))

    # ================================================================ basics
    def _set_icon(self):
        try:
            if paths.IS_WIN and os.path.isfile(paths.resource("icon.ico")):
                self.iconbitmap(default=paths.resource("icon.ico"))
            png = paths.resource("icon.png")
            if os.path.isfile(png):
                self._icon_img = tk.PhotoImage(file=png)
                self.iconphoto(True, self._icon_img)
        except Exception:  # noqa: BLE001
            pass

    def call_soon(self, fn, *args):
        self.calls.put((fn, args))

    def status(self, text):
        self.status_lbl.configure(text=text)

    def get_options(self):
        return {k: (v.get() if isinstance(v, tk.BooleanVar) else v.get()) for k, v in self.ov.items()}

    def set_options(self, opts):
        for k, v in opts.items():
            if k in self.ov:
                self.ov[k].set(v)

    def save_soon(self):
        if self._save_after:
            self.after_cancel(self._save_after)
        self._save_after = self.after(600, self.save_all)

    def save_all(self):
        self._save_after = None
        self.settings["options"] = self.get_options()
        try:
            self.settings["geometry"] = self.geometry()
        except tk.TclError:
            pass
        store.save_json(paths.SETTINGS_FILE, self.settings)
        store.save_json(paths.QUEUE_FILE, [self._persist(i) for i in self.items])
        store.save_json(paths.HISTORY_FILE, self.history[-2000:])
        store.save_json(paths.WATCHED_FILE, self.watched)

    @staticmethod
    def _persist(item):
        d = {k: v for k, v in item.items() if k != "log"}
        if d.get("status") in ("downloading", "starting"):
            d["status"] = "queued"
        return d

    # ================================================================ layout
    def _build(self):
        header = ttk.Frame(self, padding=(12, 10, 12, 0))
        header.pack(fill="x")
        ttk.Label(header, text="yt-dl-vr", style="Title.TLabel").pack(side="left")
        ttk.Label(header, text="  video & audio downloader  ·  powered by yt-dlp",
                  style="Muted.TLabel").pack(side="left")

        bar = ttk.Frame(self, style="Panel.TFrame")
        bar.pack(fill="x", side="bottom")
        self.status_lbl = ttk.Label(bar, text="Starting…", style="Status.TLabel")
        self.status_lbl.pack(side="left")
        self.queue_lbl = ttk.Label(bar, text="", style="Status.TLabel")
        self.queue_lbl.pack(side="right")

        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=8, pady=8)
        self.tab_dl = ttk.Frame(self.nb, padding=10)
        self.tab_opt = ttk.Frame(self.nb)
        self.tab_q = ttk.Frame(self.nb, padding=10)
        self.tab_w = ttk.Frame(self.nb, padding=10)
        self.tab_h = ttk.Frame(self.nb, padding=10)
        self.tab_log = ttk.Frame(self.nb, padding=10)
        self.tab_set = ttk.Frame(self.nb)
        for tab, name in ((self.tab_dl, "Download"), (self.tab_opt, "Options"), (self.tab_q, "Queue"),
                          (self.tab_w, "Watched"), (self.tab_h, "History"), (self.tab_log, "Log"),
                          (self.tab_set, "Settings")):
            self.nb.add(tab, text=name)
        self._build_download()
        self._build_options()
        self._build_queue()
        self._build_watched()
        self._build_history()
        self._build_log()
        self._build_settings()


    # ---------------------------------------------------------------- download tab
    def _build_download(self):
        t = self.tab_dl
        t.columnconfigure(0, weight=1)
        t.rowconfigure(3, weight=1)

        top = ttk.Frame(t)
        top.grid(row=0, column=0, sticky="ew")
        top.columnconfigure(0, weight=1)
        hint = "Links, one per line (video, playlist, channel or any page with a video player)"
        if HAS_DND:
            hint += " · drag & drop links or a .txt file here"
        ttk.Label(top, text=hint, style="Muted.TLabel").grid(row=0, column=0, sticky="w")
        self.url_text = theme.text_widget(top, height=4, wrap="none", font=theme.MONO)
        self.url_text.grid(row=1, column=0, sticky="ew", pady=(2, 0))
        side = ttk.Frame(top)
        side.grid(row=1, column=1, sticky="n", padx=(8, 0))
        ttk.Button(side, text="Paste", command=self.paste_urls).pack(fill="x")
        ttk.Button(side, text="Import .txt…", command=self.import_txt).pack(fill="x", pady=3)
        ttk.Button(side, text="Clear", command=lambda: self.url_text.delete("1.0", "end")).pack(fill="x")
        if HAS_DND:
            try:
                self.url_text.drop_target_register(DND_FILES, DND_TEXT)
                self.url_text.dnd_bind("<<Drop>>", self._on_drop)
            except Exception:  # noqa: BLE001
                pass

        act = ttk.Frame(t)
        act.grid(row=1, column=0, sticky="ew", pady=8)
        ttk.Label(act, text="Preset").pack(side="left")
        self.preset_var = tk.StringVar(value=self.settings.get("preset") or "")
        self.preset_box = ttk.Combobox(act, textvariable=self.preset_var, state="readonly", width=28,
                                       values=store.preset_names(self.presets))
        self.preset_box.pack(side="left", padx=6)
        self.preset_box.bind("<<ComboboxSelected>>", lambda e: self.apply_preset(self.preset_var.get()))
        ttk.Button(act, text="Analyze link", style="Accent.TButton", command=self.analyze_first).pack(side="left", padx=(12, 4))
        ttk.Button(act, text="Add to queue", command=lambda: self.add_from_box(False)).pack(side="left", padx=4)
        ttk.Button(act, text="Add & start", style="Accent.TButton", command=lambda: self.add_from_box(True)).pack(side="left", padx=4)
        self.clip_var = tk.BooleanVar(value=self.settings.get("clipboard_watch", False))
        ttk.Checkbutton(act, text="Watch clipboard", variable=self.clip_var,
                        command=self._clip_toggled).pack(side="right")

        info = ttk.Frame(t)
        info.grid(row=2, column=0, sticky="ew")
        self.info_lbl = ttk.Label(info, text="Tip: press “Analyze link” to see all formats or pick videos "
                                  "from a playlist. “Add to queue” skips this and uses your options.",
                                  style="Muted.TLabel", wraplength=theme.px(1000))
        self.info_lbl.pack(anchor="w")
        self.fmt_lbl = ttk.Label(info, text="", foreground=theme.WARN)
        self.fmt_lbl.pack(anchor="w")

        self.area = ttk.Frame(t)
        self.area.grid(row=3, column=0, sticky="nsew", pady=(6, 0))
        self.area.columnconfigure(0, weight=1)
        self.area.rowconfigure(0, weight=1)

        # format picker
        self.fmt_frame = ttk.Frame(self.area)
        cols = ("ext", "res", "fps", "vcodec", "acodec", "size", "tbr", "kind", "note")
        heads = ("Ext", "Resolution", "FPS", "Video codec", "Audio codec", "Size", "Bitrate", "Type", "Note")
        widths = (55, 110, 45, 90, 90, 90, 70, 90, 200)
        f, self.fmt_tree = theme.tree_with_scroll(self.fmt_frame, cols, heads, widths, height=12)
        f.pack(fill="both", expand=True)
        self.fmt_tree.bind("<Double-1>", lambda e: self.use_selected_format())
        fb = ttk.Frame(self.fmt_frame)
        fb.pack(fill="x", pady=(6, 0))
        ttk.Button(fb, text="Use selected format(s)", command=self.use_selected_format).pack(side="left")
        ttk.Button(fb, text="Auto (use Options quality)", command=self.clear_format).pack(side="left", padx=6)
        ttk.Label(fb, text="Tip: pick one video + one audio row (Ctrl+click). A video-only row gets the best audio added.",
                  style="Muted.TLabel").pack(side="left", padx=8)

        # playlist picker
        self.pl_frame = ttk.Frame(self.area)
        self.pl_list = dialogs.CheckList(self.pl_frame, ("n", "title", "dur", "up"),
                                         ("#", "Title", "Length", "Uploader"), (50, 520, 80, 200), height=12)
        self.pl_list.pack(fill="both", expand=True)
        pb = ttk.Frame(self.pl_frame)
        pb.pack(fill="x", pady=(6, 0))
        self.split_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(pb, text="One queue item per video (lets you pause/retry each one)",
                        variable=self.split_var).pack(side="left")

        self.empty_lbl = ttk.Label(self.area, text="Nothing analyzed yet.", style="Muted.TLabel")
        self.empty_lbl.grid(row=0, column=0)

    def _show_area(self, which):
        for w in (self.fmt_frame, self.pl_frame, self.empty_lbl):
            w.grid_forget()
        {"fmt": self.fmt_frame, "pl": self.pl_frame}.get(which, self.empty_lbl).grid(row=0, column=0, sticky="nsew")

    # ---------------------------------------------------------------- options tab
    def _build_options(self):
        sf = theme.ScrollFrame(self.tab_opt)
        sf.pack(fill="both", expand=True)
        root = sf.inner
        root.columnconfigure(0, weight=1)
        root.columnconfigure(1, weight=1)
        pad = {"padx": 8, "pady": 3}

        def group(title, r, c, span=1):
            g = ttk.LabelFrame(root, text=title, padding=10)
            g.grid(row=r, column=c, columnspan=span, sticky="nsew", padx=10, pady=8)
            g.columnconfigure(1, weight=1)
            return g

        g = group("Preset", 0, 0, 2)
        self.preset_var2 = self.preset_var
        ttk.Combobox(g, textvariable=self.preset_var, state="readonly", width=30,
                     values=store.preset_names(self.presets), postcommand=self._refresh_preset_lists
                     ).grid(row=0, column=0, **pad)
        self.preset_box2 = g.grid_slaves(row=0, column=0)[0]
        self.preset_box2.bind("<<ComboboxSelected>>", lambda e: self.apply_preset(self.preset_var.get()))
        bf = ttk.Frame(g)
        bf.grid(row=0, column=1, sticky="w")
        ttk.Button(bf, text="Save as new…", command=self.preset_save_as).pack(side="left", padx=3)
        ttk.Button(bf, text="Update preset", command=self.preset_update).pack(side="left", padx=3)
        ttk.Button(bf, text="Delete", command=self.preset_delete).pack(side="left", padx=3)
        ttk.Button(bf, text="Reset to defaults", command=lambda: self.set_options(store.DEFAULT_OPTIONS)).pack(side="left", padx=3)

        g = group("What to download", 1, 0)
        for i, (lab, val) in enumerate(MODES):
            ttk.Radiobutton(g, text=lab, value=val, variable=self.ov["mode"]).grid(row=i, column=0, sticky="w", **pad)

        g = group("Video", 1, 1)
        ttk.Label(g, text="Quality").grid(row=0, column=0, sticky="w", **pad)
        Choice(g, self.ov["quality"], QUALITY).grid(row=0, column=1, sticky="w", **pad)
        ttk.Label(g, text="Container").grid(row=1, column=0, sticky="w", **pad)
        Choice(g, self.ov["container"], CONTAINERS).grid(row=1, column=1, sticky="w", **pad)
        ttk.Label(g, text="Prefer codec").grid(row=2, column=0, sticky="w", **pad)
        Choice(g, self.ov["vcodec"], CODECS).grid(row=2, column=1, sticky="w", **pad)
        ttk.Checkbutton(g, text="Also keep the separate video and audio files",
                        variable=self.ov["keep_av"]).grid(row=3, column=0, columnspan=2, sticky="w", **pad)

        g = group("Audio (for “Audio only”)", 2, 0)
        ttk.Label(g, text="Format").grid(row=0, column=0, sticky="w", **pad)
        Choice(g, self.ov["audio_format"], AUDIO_FORMATS, width=22).grid(row=0, column=1, sticky="w", **pad)
        ttk.Label(g, text="Quality").grid(row=1, column=0, sticky="w", **pad)
        Choice(g, self.ov["audio_quality"], AUDIO_QUALITY, width=22).grid(row=1, column=1, sticky="w", **pad)

        g = group("Subtitles", 2, 1)
        ttk.Checkbutton(g, text="Download subtitles", variable=self.ov["subs"]).grid(row=0, column=0, columnspan=2, sticky="w", **pad)
        ttk.Checkbutton(g, text="Download auto-generated subtitles", variable=self.ov["auto_subs"]).grid(row=1, column=0, columnspan=2, sticky="w", **pad)
        ttk.Label(g, text="Languages").grid(row=2, column=0, sticky="w", **pad)
        ttk.Entry(g, textvariable=self.ov["sub_langs"], width=20).grid(row=2, column=1, sticky="w", **pad)
        ttk.Label(g, text="e.g. en,pt  ·  en.*  ·  all", style="Muted.TLabel").grid(row=3, column=1, sticky="w", padx=8)
        ttk.Checkbutton(g, text="Embed subtitles in the video (MP4/MKV/WebM)", variable=self.ov["embed_subs"]).grid(row=4, column=0, columnspan=2, sticky="w", **pad)

        g = group("Thumbnail & metadata", 3, 0)
        for i, (k, lab) in enumerate((("embed_thumb", "Embed thumbnail (cover art)"),
                                      ("write_thumb", "Save thumbnail as a file"),
                                      ("thumb_jpg", "Convert thumbnails to JPG"),
                                      ("embed_meta", "Embed metadata (title, date, channel…)"),
                                      ("write_desc", "Save description (.description)"),
                                      ("write_info", "Save all info (.info.json)"))):
            ttk.Checkbutton(g, text=lab, variable=self.ov[k]).grid(row=i, column=0, sticky="w", **pad)

        g = group("SponsorBlock (YouTube)", 3, 1)
        for i, (lab, val) in enumerate((("Off", "off"), ("Remove segments", "remove"),
                                        ("Mark segments as chapters", "mark"))):
            ttk.Radiobutton(g, text=lab, value=val, variable=self.ov["sponsorblock"]).grid(row=i, column=0, columnspan=2, sticky="w", **pad)
        ttk.Label(g, text="Categories").grid(row=3, column=0, sticky="w", **pad)
        ttk.Entry(g, textvariable=self.ov["sb_cats"], width=34).grid(row=3, column=1, sticky="w", **pad)
        ttk.Label(g, text="sponsor, intro, outro, selfpromo, preview, filler, interaction, music_offtopic, all",
                  style="Muted.TLabel", wraplength=theme.px(320)).grid(row=4, column=0, columnspan=2, sticky="w", padx=8)

        g = group("Files & folders", 4, 0, 2)
        ttk.Label(g, text="Save to").grid(row=0, column=0, sticky="w", **pad)
        self.dl_dir_var = tk.StringVar(value=self.settings["download_dir"])
        ttk.Entry(g, textvariable=self.dl_dir_var).grid(row=0, column=1, sticky="ew", **pad)
        ttk.Button(g, text="Browse…", command=self.pick_download_dir).grid(row=0, column=2, **pad)
        ttk.Button(g, text="Open", command=lambda: open_path(self.settings["download_dir"])).grid(row=0, column=3, **pad)
        ttk.Label(g, text="File name").grid(row=1, column=0, sticky="w", **pad)
        self.tmpl_entry = ttk.Entry(g, textvariable=self.ov["template"])
        self.tmpl_entry.grid(row=1, column=1, sticky="ew", **pad)
        mb = ttk.Menubutton(g, text="Insert ▾")
        menu = tk.Menu(mb, tearoff=False)
        for lab, val in TEMPLATE_VARS:
            menu.add_command(label=f"{lab}   {val}", command=lambda v=val: self.tmpl_entry.insert("insert", v))
        mb["menu"] = menu
        mb.grid(row=1, column=2, **pad)
        ttk.Button(g, text="Preview", command=self.preview_name).grid(row=1, column=3, **pad)
        self.preview_lbl = ttk.Label(g, text="", style="Muted.TLabel")
        self.preview_lbl.grid(row=2, column=1, columnspan=3, sticky="w", padx=8)
        ttk.Label(g, text="Own folder per video").grid(row=3, column=0, sticky="w", **pad)
        Choice(g, self.ov["group_folder"], GROUP, width=34).grid(row=3, column=1, sticky="w", **pad)
        ttk.Checkbutton(g, text="Put playlists and channels in a folder named after them",
                        variable=self.ov["playlist_folder"]).grid(row=4, column=1, sticky="w", **pad)

        g = group("Advanced", 5, 0, 2)
        ttk.Label(g, text="Extra yt-dlp arguments").grid(row=0, column=0, sticky="w", **pad)
        ttk.Entry(g, textvariable=self.ov["extra_args"]).grid(row=0, column=1, sticky="ew", **pad)
        ttk.Label(g, text="Optional, e.g.  --playlist-reverse   or   --match-filter \"duration>60\"",
                  style="Muted.TLabel").grid(row=1, column=1, sticky="w", padx=8)

        for v in self.ov.values():
            v.trace_add("write", lambda *a: self.save_soon())
        self.dl_dir_var.trace_add("write", self._dl_dir_changed)

    def _dl_dir_changed(self, *_):
        self.settings["download_dir"] = self.dl_dir_var.get().strip()
        if hasattr(self, "set_dl_var") and self.set_dl_var.get() != self.dl_dir_var.get():
            self.set_dl_var.set(self.dl_dir_var.get())
        self.save_soon()

    def pick_download_dir(self):
        d = filedialog.askdirectory(initialdir=self.settings["download_dir"] if os.path.isdir(self.settings["download_dir"]) else None)
        if d:
            self.dl_dir_var.set(os.path.normpath(d))

    # ---------------------------------------------------------------- queue tab
    def _build_queue(self):
        t = self.tab_q
        bar = ttk.Frame(t)
        bar.pack(fill="x", pady=(0, 6))
        ttk.Button(bar, text="▶ Start queue", style="Accent.TButton", command=self.start_queue).pack(side="left")
        ttk.Button(bar, text="■ Stop all", command=self.stop_all).pack(side="left", padx=4)
        ttk.Separator(bar, orient="vertical").pack(side="left", fill="y", padx=8)
        for text, fn in (("Pause", self.q_pause), ("Resume", self.q_resume), ("Retry", self.q_retry),
                         ("Download again", self.q_again),
                         ("Remove", self.q_remove), ("▲", self.q_up), ("▼", self.q_down)):
            ttk.Button(bar, text=text, command=fn, width=len(text) + 3 if len(text) > 1 else 3).pack(side="left", padx=2)
        bar2 = ttk.Frame(t)
        bar2.pack(fill="x", pady=(0, 6))
        for text, fn in (("Open folder", self.q_open_folder), ("Open file", self.q_open_file),
                         ("Copy link", self.q_copy), ("Show log", self.q_log)):
            ttk.Button(bar2, text=text, command=fn).pack(side="left", padx=2)
        ttk.Button(bar2, text="Clear finished", command=self.q_clear_done).pack(side="right")
        ttk.Label(bar2, text="Right-click an item for more.", style="Muted.TLabel").pack(side="left", padx=10)

        cols = ("title", "status", "progress", "speed", "eta", "size", "type")
        heads = ("Title", "Status", "Progress", "Speed", "ETA", "Size", "Type")
        f, self.q_tree = theme.tree_with_scroll(t, cols, heads, (380, 130, 170, 100, 70, 100, 120), height=18)
        # room for the longest values these columns show
        theme.fit_columns(self.q_tree, [("", "Downloading 10/10", self._bar(100), "999.99MiB/s", "00:00:00",
                                         "9999.99MiB", "Video 1080p · custom")])
        f.pack(fill="both", expand=True)
        self.q_tree.bind("<Double-1>", lambda e: self.q_open_file())
        self.q_tree.bind("<Button-3>", self._q_menu)
        self.q_tree.bind("<Delete>", lambda e: self.q_remove())
        self.q_menu = tk.Menu(self, tearoff=False)
        for text, fn in (("Pause", self.q_pause), ("Resume", self.q_resume), ("Retry", self.q_retry),
                         ("Download again", self.q_again),
                         ("Move up", self.q_up), ("Move down", self.q_down), (None, None),
                         ("Open folder", self.q_open_folder), ("Open file", self.q_open_file),
                         ("Copy link", self.q_copy), ("Show log", self.q_log), (None, None),
                         ("Remove", self.q_remove)):
            if text:
                self.q_menu.add_command(label=text, command=fn)
            else:
                self.q_menu.add_separator()
        self.refresh_queue()

    def _q_menu(self, e):
        iid = self.q_tree.identify_row(e.y)
        if iid:
            if iid not in self.q_tree.selection():
                self.q_tree.selection_set(iid)
            self.q_menu.tk_popup(e.x_root, e.y_root)

    # ---------------------------------------------------------------- watched tab
    def _build_watched(self):
        t = self.tab_w
        ttk.Label(t, text="Saved channels and playlists. yt-dl-vr checks them for new videos "
                  "(at startup if enabled in Settings) and offers the new ones.",
                  style="Muted.TLabel").pack(anchor="w", pady=(0, 6))
        bar = ttk.Frame(t)
        bar.pack(fill="x", pady=(0, 6))
        ttk.Button(bar, text="Add…", style="Accent.TButton", command=self.w_add).pack(side="left")
        for text, fn in (("Check selected", lambda: self.w_check(selected=True)),
                         ("Check all", lambda: self.w_check(selected=False)),
                         ("Auto-download on/off", self.w_toggle_auto),
                         ("Use current options", self.w_set_options),
                         ("Open link", self.w_open), ("Remove", self.w_remove)):
            ttk.Button(bar, text=text, command=fn).pack(side="left", padx=3)
        cols = ("name", "url", "checked", "new", "auto")
        f, self.w_tree = theme.tree_with_scroll(t, cols, ("Name", "Link", "Last checked", "New last time", "Auto-download"),
                                                (240, 380, 140, 110, 110), height=16)
        f.pack(fill="both", expand=True)
        self.refresh_watched()

    # ---------------------------------------------------------------- history tab
    def _build_history(self):
        t = self.tab_h
        bar = ttk.Frame(t)
        bar.pack(fill="x", pady=(0, 6))
        for text, fn in (("Download again", self.h_retry), ("Retry all failed", self.h_retry_failed),
                         ("Open folder", self.h_open_folder), ("Open file", self.h_open_file),
                         ("Copy link", self.h_copy), ("Remove", self.h_remove)):
            ttk.Button(bar, text=text, command=fn).pack(side="left", padx=3)
        ttk.Button(bar, text="Clear history", command=self.h_clear).pack(side="right")
        cols = ("date", "title", "status", "file", "url")
        f, self.h_tree = theme.tree_with_scroll(t, cols, ("Date", "Title", "Result", "File / folder", "Link"),
                                                (130, 330, 160, 300, 240), height=18)
        f.pack(fill="both", expand=True)
        self.h_tree.bind("<Double-1>", lambda e: self.h_open_file())
        self.refresh_history()

    # ---------------------------------------------------------------- log tab
    def _build_log(self):
        t = self.tab_log
        bar = ttk.Frame(t)
        bar.pack(fill="x", pady=(0, 6))
        ttk.Button(bar, text="Export log…", style="Accent.TButton", command=self.export_log).pack(side="left")
        ttk.Button(bar, text="Clear", command=lambda: self._log_clear()).pack(side="left", padx=4)
        ttk.Button(bar, text="Open logs folder", command=lambda: open_path(paths.LOGS)).pack(side="left")
        ttk.Label(bar, text="Every day's full log is also saved in data\\logs.", style="Muted.TLabel").pack(side="left", padx=10)
        f = ttk.Frame(t)
        f.pack(fill="both", expand=True)
        self.log_text = theme.text_widget(f, wrap="none", font=theme.MONO, state="disabled")
        vs = theme.AutoScrollbar(f, orient="vertical", command=self.log_text.yview)
        hs = theme.AutoScrollbar(f, orient="horizontal", command=self.log_text.xview)
        self.log_text.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        self.log_text.grid(row=0, column=0, sticky="nsew")
        vs.grid(row=0, column=1, sticky="ns")
        hs.grid(row=1, column=0, sticky="ew")
        f.rowconfigure(0, weight=1)
        f.columnconfigure(0, weight=1)
        self.log_text.tag_configure("err", foreground="#ff8a8d")
        self.log_text.tag_configure("app", foreground="#8ab4ff")
        self.log_text.tag_configure("cmd", foreground=theme.MUTED)

    def _log_clear(self):
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")

    def log(self, text, tag=None):
        stamp = dt.datetime.now().strftime("%H:%M:%S")
        line = f"{stamp}  {text}"
        if tag is None:
            tag = "err" if ("ERROR" in text or "❌" in text) else ("cmd" if text.startswith("> ") else None)
        self.log_text.configure(state="normal")
        self.log_text.insert("end", line + "\n", tag or ())
        if int(self.log_text.index("end-1c").split(".")[0]) > 6000:
            self.log_text.delete("1.0", "1000.0")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")
        self.log_buffer.append(line)

    def app_log(self, text):
        self.log("[yt-dl-vr] " + text, "app")
        self.status(text)

    def _flush_log_file(self):
        if not self.log_buffer:
            return
        name = os.path.join(paths.LOGS, dt.date.today().strftime("%Y-%m-%d") + ".log")
        try:
            with open(name, "a", encoding="utf-8") as f:
                f.write("\n".join(self.log_buffer) + "\n")
        except OSError:
            pass
        self.log_buffer = []

    def export_log(self, text=None, default_name=None):
        name = default_name or f"yt-dl-vr-log-{dt.datetime.now():%Y-%m-%d_%H%M}.txt"
        path = filedialog.asksaveasfilename(defaultextension=".txt", initialfile=name,
                                            filetypes=[("Text", "*.txt")])
        if not path:
            return
        content = text if text is not None else self.log_text.get("1.0", "end-1c")
        header = (f"yt-dl-vr {VERSION} | engine {self.settings['engine']} {getattr(self, '_tool_ver', '')} | "
                  f"{sys.platform} | exported {dt.datetime.now():%d/%m/%Y %H:%M}\n\n")
        with open(path, "w", encoding="utf-8") as f:
            f.write(header + content)
        self.status(f"✔️ Log saved: {path}")

    # ---------------------------------------------------------------- settings tab
    def _build_settings(self):
        sf = theme.ScrollFrame(self.tab_set)
        sf.pack(fill="both", expand=True)
        root = sf.inner
        root.columnconfigure(0, weight=1)
        root.columnconfigure(1, weight=1)
        pad = {"padx": 8, "pady": 3}
        s = self.settings
        self.svars = {}

        def var(key, kind="str"):
            v = {"bool": tk.BooleanVar, "int": tk.IntVar}.get(kind, tk.StringVar)(value=s.get(key))
            self.svars[key] = v

            def changed(*_):
                try:
                    s[key] = v.get()
                except (tk.TclError, ValueError):
                    return
                self.save_soon()
            v.trace_add("write", changed)
            return v

        def group(title, r, c, span=1):
            g = ttk.LabelFrame(root, text=title, padding=10)
            g.grid(row=r, column=c, columnspan=span, sticky="nsew", padx=10, pady=8)
            g.columnconfigure(1, weight=1)
            return g

        g = group("Folders", 0, 0, 2)
        ttk.Label(g, text="Downloads").grid(row=0, column=0, sticky="w", **pad)
        self.set_dl_var = tk.StringVar(value=s["download_dir"])
        ttk.Entry(g, textvariable=self.set_dl_var).grid(row=0, column=1, sticky="ew", **pad)
        self.set_dl_var.trace_add("write", lambda *a: self.dl_dir_var.set(self.set_dl_var.get())
                                  if self.dl_dir_var.get() != self.set_dl_var.get() else None)
        ttk.Button(g, text="Browse…", command=self.pick_download_dir).grid(row=0, column=2, **pad)
        ttk.Label(g, text="App folder").grid(row=1, column=0, sticky="w", **pad)
        ttk.Label(g, text=paths.APP, style="Muted.TLabel").grid(row=1, column=1, sticky="w", **pad)
        ttk.Button(g, text="Open", command=lambda: open_path(paths.APP)).grid(row=1, column=2, **pad)
        if paths.IS_WIN and paths.FROZEN:
            ttk.Button(g, text="Create Desktop and Start menu shortcuts", command=self.make_shortcuts
                       ).grid(row=2, column=1, sticky="w", **pad)

        g = group("Engine & tools", 1, 0)
        ttk.Label(g, text="Engine").grid(row=0, column=0, sticky="w", **pad)
        ttk.Combobox(g, textvariable=var("engine"), values=["yt-dlp", "youtube-dl"], state="readonly",
                     width=14).grid(row=0, column=1, sticky="w", **pad)
        ttk.Label(g, text="yt-dlp channel").grid(row=1, column=0, sticky="w", **pad)
        ttk.Combobox(g, textvariable=var("channel"), values=["stable", "nightly"], state="readonly",
                     width=14).grid(row=1, column=1, sticky="w", **pad)
        self.ver_lbl = ttk.Label(g, text="Versions: checking…", style="Muted.TLabel", wraplength=theme.px(420))
        self.ver_lbl.grid(row=2, column=0, columnspan=2, sticky="w", **pad)
        bf = ttk.Frame(g)
        bf.grid(row=3, column=0, columnspan=2, sticky="w", pady=4)
        ttk.Button(bf, text="Check for updates now", command=lambda: self.run_updates(force=False)).pack(side="left", padx=3)
        ttk.Button(bf, text="Reinstall tools", command=lambda: self.run_updates(force=True)).pack(side="left", padx=3)
        ttk.Label(g, text="youtube-dl is the original project; yt-dlp supports more sites and all options here.",
                  style="Muted.TLabel", wraplength=theme.px(420)).grid(row=4, column=0, columnspan=2, sticky="w", **pad)
        self.svars["engine"].trace_add("write", lambda *a: self._engine_changed())

        g = group("At startup", 1, 1)
        for i, (k, lab) in enumerate((("update_app", "Update yt-dl-vr itself"),
                                      ("update_tools", "Update yt-dlp, ffmpeg and youtube-dl"),
                                      ("auto_resume", "Resume unfinished downloads"),
                                      ("check_watched", "Check watched channels for new videos"))):
            ttk.Checkbutton(g, text=lab, variable=var(k, "bool")).grid(row=i, column=0, columnspan=2, sticky="w", **pad)
        ttk.Label(g, text="Check ffmpeg every (days)").grid(row=4, column=0, sticky="w", **pad)
        ttk.Spinbox(g, from_=1, to=365, textvariable=var("ffmpeg_days", "int"), width=6).grid(row=4, column=1, sticky="w", **pad)
        ttk.Label(g, text="App updates from GitHub repo").grid(row=5, column=0, sticky="w", **pad)
        ttk.Entry(g, textvariable=var("update_repo"), width=28).grid(row=5, column=1, sticky="w", **pad)

        g = group("Downloads", 2, 0)
        ttk.Label(g, text="Downloads at the same time").grid(row=0, column=0, sticky="w", **pad)
        ttk.Spinbox(g, from_=1, to=3, textvariable=var("parallel", "int"), width=6).grid(row=0, column=1, sticky="w", **pad)
        ttk.Label(g, text="Fragments at once (speed)").grid(row=1, column=0, sticky="w", **pad)
        ttk.Spinbox(g, from_=1, to=16, textvariable=var("fragments", "int"), width=6).grid(row=1, column=1, sticky="w", **pad)
        ttk.Label(g, text="Retries").grid(row=2, column=0, sticky="w", **pad)
        ttk.Spinbox(g, from_=0, to=50, textvariable=var("retries", "int"), width=6).grid(row=2, column=1, sticky="w", **pad)
        ttk.Label(g, text="Speed limit").grid(row=3, column=0, sticky="w", **pad)
        ttk.Entry(g, textvariable=var("rate_limit"), width=12).grid(row=3, column=1, sticky="w", **pad)
        ttk.Label(g, text="empty = no limit · e.g. 2M or 500K", style="Muted.TLabel").grid(row=4, column=1, sticky="w", padx=8)
        ttk.Checkbutton(g, text="Skip videos already downloaded (archive)", variable=var("use_archive", "bool")
                        ).grid(row=5, column=0, columnspan=2, sticky="w", **pad)
        ttk.Button(g, text="Clear archive", command=self.clear_archive).grid(row=6, column=0, sticky="w", **pad)

        g = group("Access", 2, 1)
        ttk.Label(g, text="Use cookies from browser").grid(row=0, column=0, sticky="w", **pad)
        ttk.Combobox(g, textvariable=var("cookies_browser"), values=BROWSERS, state="readonly", width=14
                     ).grid(row=0, column=1, sticky="w", **pad)
        ttk.Label(g, text="For age-restricted or members-only videos. Firefox works best; "
                  "close Chrome/Edge first if they fail.", style="Muted.TLabel", wraplength=theme.px(380)
                  ).grid(row=1, column=0, columnspan=2, sticky="w", padx=8)
        ttk.Label(g, text="Proxy").grid(row=2, column=0, sticky="w", **pad)
        ttk.Entry(g, textvariable=var("proxy"), width=30).grid(row=2, column=1, sticky="w", **pad)
        ttk.Label(g, text="e.g. http://host:port or socks5://host:port", style="Muted.TLabel"
                  ).grid(row=3, column=1, sticky="w", padx=8)

        g = group("Other", 3, 0, 2)
        ttk.Checkbutton(g, text="Windows notification when the queue finishes", variable=var("notify", "bool")
                        ).grid(row=0, column=0, sticky="w", **pad)
        ttk.Label(g, text=f"yt-dl-vr {VERSION}  ·  settings file: {paths.SETTINGS_FILE}",
                  style="Muted.TLabel").grid(row=1, column=0, sticky="w", **pad)

    def make_shortcuts(self):
        ok = create_shortcuts(sys.executable, True, True)
        if ok:
            self.status("✔️ Shortcuts created on the Desktop and in the Start menu.")
        else:
            messagebox.showwarning(APP_NAME, "Could not create the shortcuts. See the Log tab.")
            self.app_log("❌ Shortcut creation failed.")

    def _engine_changed(self):
        if self.settings.get("engine") == "youtube-dl" and not engine.tool_path("youtube-dl"):
            self.run_updates(force=False)
        self.refresh_versions()

    def clear_archive(self):
        if messagebox.askyesno(APP_NAME, "Forget which videos were already downloaded?\n"
                               "They can then be downloaded again."):
            for m in ("video", "audio"):
                try:
                    os.remove(paths.archive_file(m))
                except OSError:
                    pass
            self.status("✔️ Archive cleared.")

    # ================================================================ presets
    def _refresh_preset_lists(self):
        names = store.preset_names(self.presets)
        self.preset_box.configure(values=names)
        self.preset_box2.configure(values=names)

    def apply_preset(self, name):
        if name in self.presets:
            self.set_options(self.presets[name])
            self.settings["preset"] = name
            self.save_soon()
            self.status(f"Preset “{name}” applied.")

    def preset_save_as(self):
        r = dialogs.AskDialog(self, "Save preset", [("name", "Preset name", "")], ok_text="Save").show()
        if not r or not r["name"]:
            return
        name = r["name"]
        if name.startswith("_"):
            name = name.lstrip("_")
        self.presets[name] = self.get_options()
        store.save_json(paths.PRESETS_FILE, self.presets)
        self._refresh_preset_lists()
        self.preset_var.set(name)
        self.settings["preset"] = name
        self.status(f"✔️ Preset “{name}” saved.")

    def preset_update(self):
        name = self.preset_var.get()
        if name not in self.presets:
            return self.preset_save_as()
        self.presets[name] = self.get_options()
        store.save_json(paths.PRESETS_FILE, self.presets)
        self.status(f"✔️ Preset “{name}” updated.")

    def preset_delete(self):
        name = self.preset_var.get()
        if name in self.presets and messagebox.askyesno(APP_NAME, f"Delete preset “{name}”?"):
            del self.presets[name]
            store.save_json(paths.PRESETS_FILE, self.presets)
            self.preset_var.set("")
            self._refresh_preset_lists()

    # ================================================================ links
    def get_urls(self):
        text = self.url_text.get("1.0", "end")
        urls = []
        for line in text.splitlines():
            for part in line.split():
                if re.match(r"https?://", part, re.I) and part not in urls:
                    urls.append(part)
        return urls

    def add_urls_to_box(self, urls):
        current = self.get_urls()
        new = [u for u in urls if u not in current]
        if not new:
            return 0
        existing = self.url_text.get("1.0", "end-1c").rstrip()
        self.url_text.delete("1.0", "end")
        self.url_text.insert("1.0", (existing + "\n" if existing else "") + "\n".join(new))
        return len(new)

    def paste_urls(self):
        try:
            text = self.clipboard_get()
        except tk.TclError:
            return
        urls = re.findall(r"https?://\S+", text)
        if urls:
            self.add_urls_to_box(urls)
        else:
            self.status("Clipboard has no link.")

    def import_txt(self, path=None):
        path = path or filedialog.askopenfilename(filetypes=[("Text files", "*.txt"), ("All files", "*.*")])
        if not path:
            return
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            urls = re.findall(r"https?://\S+", f.read())
        n = self.add_urls_to_box(urls)
        self.status(f"✔️ {n} link(s) imported.")

    def _on_drop(self, e):
        for part in self.tk.splitlist(e.data):
            if os.path.isfile(part) and part.lower().endswith(".txt"):
                self.import_txt(part)
            else:
                urls = re.findall(r"https?://\S+", part)
                self.add_urls_to_box(urls)
        return e.action

    def _clip_toggled(self):
        self.settings["clipboard_watch"] = self.clip_var.get()
        try:
            self._last_clip = self.clipboard_get()
        except tk.TclError:
            self._last_clip = ""
        self.save_soon()

    def _clip_tick(self):
        if self.clip_var.get():
            try:
                text = self.clipboard_get()
            except tk.TclError:
                text = ""
            if text and text != self._last_clip:
                self._last_clip = text
                urls = re.findall(r"https?://\S+", text)
                if urls and self.add_urls_to_box(urls):
                    self.status(f"Link added from clipboard: {urls[0][:80]}")
        self.after(1000, self._clip_tick)

    # ================================================================ analyze
    def analyze_first(self):
        urls = self.get_urls()
        if not urls:
            messagebox.showinfo(APP_NAME, "Paste a link first.")
            return
        if not self.tools_ready:
            self.status("Please wait: tools are still being prepared.")
            return
        url = urls[0]
        self.info_lbl.configure(text=f"Reading {url} …")
        self.fmt_lbl.configure(text="")
        self.status("Analyzing link…")
        settings = dict(self.settings)

        def work():
            try:
                info = engine.analyze(url, settings)
                self.call_soon(self._show_analysis, url, info)
            except Exception as e:  # noqa: BLE001
                self.call_soon(self._analysis_failed, url, str(e))
        threading.Thread(target=work, daemon=True).start()

    def _analysis_failed(self, url, err):
        self.info_lbl.configure(text=f"❌ Could not read the link: {err[:400]}")
        self.log(f"Analyze failed for {url}: {err}", "err")
        self.status("❌ Analyze failed (see Log).")
        self._show_area(None)

    def _show_analysis(self, url, info):
        self.analysis = {"url": url, "info": info, "format": "", "format_label": ""}
        if engine.is_playlist_info(info):
            entries = [e for e in (info.get("entries") or []) if e]
            self.analysis["entries"] = entries
            rows = []
            for i, e in enumerate(entries, start=1):
                rows.append((i, (i, e.get("title") or engine.entry_url(e, info), engine.human_duration(e.get("duration")),
                                 e.get("uploader") or e.get("channel") or "")))
            self.pl_list.set_rows(rows, checked=True)
            self.split_var.set(len(entries) <= 50)
            kind = "Page with videos" if info.get("extractor_key") == "Generic" else "Playlist"
            self.info_lbl.configure(text=f"{kind}: {info.get('title') or url}  ·  {len(entries)} videos  "
                                    f"·  tick the ones you want, then “Add to queue”.")
            self._show_area("pl")
        else:
            rows = engine.format_rows(info)
            self.fmt_tree.delete(*self.fmt_tree.get_children())
            for i, r in enumerate(rows):
                self.fmt_tree.insert("", "end", iid=r["id"], tags=("odd",) if i % 2 else (),
                                     values=(r["ext"], r["res"], r["fps"], r["vcodec"], r["acodec"],
                                             r["size"], r["tbr"], r["kind"], r["note"]))
            self._fmt_rows = {r["id"]: r for r in rows}
            theme.fit_columns(self.fmt_tree, grow_only=False)
            best_h = max([r["height"] for r in rows] or [0])
            parts = [info.get("title", ""), info.get("uploader") or info.get("channel") or "",
                     engine.human_duration(info.get("duration")), f"{len(rows)} formats",
                     f"best: {best_h}p" if best_h else ""]
            self.info_lbl.configure(text="  ·  ".join(p for p in parts if p))
            self._show_area("fmt")
            self.clear_format()
        self.status("✔️ Link analyzed.")

    def use_selected_format(self):
        if not self.analysis or not getattr(self, "_fmt_rows", None):
            return
        sel = [self._fmt_rows[i] for i in self.fmt_tree.selection() if i in self._fmt_rows]
        if not sel:
            return
        vids = [r for r in sel if r["kind"] == "video"]
        auds = [r for r in sel if r["kind"] == "audio"]
        both = [r for r in sel if r["kind"] == "video+audio"]
        if vids and auds:
            spec = f"{vids[0]['id']}+{auds[0]['id']}"
            label = f"{vids[0]['res']} {vids[0]['vcodec']} + {auds[0]['acodec']} audio"
        elif vids:
            spec = f"{vids[0]['id']}+ba/{vids[0]['id']}"
            label = f"{vids[0]['res']} {vids[0]['vcodec']} + best audio"
        elif both:
            spec, label = both[0]["id"], f"{both[0]['res']} {both[0]['ext']} (video+audio)"
        elif auds:
            spec, label = auds[0]["id"], f"audio {auds[0]['acodec']} {auds[0]['tbr']}"
            if self.ov["mode"].get() == "video":
                self.ov["mode"].set("audio")
        else:
            return
        self.analysis["format"] = spec
        self.analysis["format_label"] = label
        self.fmt_lbl.configure(text=f"Format: {spec}  ({label})")

    def clear_format(self):
        """Back to Auto, and show in the list which rows Auto will download."""
        if self.analysis:
            self.analysis["format"] = ""
        self.fmt_lbl.configure(text="Format: Auto (from Options)")
        a = self.analysis
        if not a or engine.is_playlist_info(a["info"]) or not getattr(self, "_fmt_rows", None):
            return
        info, opts, settings = a["info"], self.get_options(), dict(self.settings)

        def work():
            ids = engine.auto_format_ids(info, opts, settings)
            self.call_soon(self._show_auto_format, a, ids)
        threading.Thread(target=work, daemon=True).start()

    def _show_auto_format(self, a, ids):
        if a is not self.analysis or a.get("format"):
            return  # another link, or the user already picked a format
        ids = [i for i in ids if i in self._fmt_rows]
        if not ids:
            return
        self.fmt_tree.selection_set(ids)
        self.fmt_tree.see(ids[0])
        parts = []
        for i in ids:
            r = self._fmt_rows[i]
            parts.append(f"{r['res']} {r['vcodec']}".strip() if r["kind"] != "audio" else f"{r['acodec']} audio")
        self.fmt_lbl.configure(text=f"Format: Auto (from Options)  →  {' + '.join(parts)}  (highlighted below)")

    def preview_name(self):
        opts = self.get_options()
        item = {"options": opts, "is_playlist": False}
        info = (self.analysis or {}).get("info")
        if info and not engine.is_playlist_info(info) and self.settings.get("engine") == "yt-dlp":
            self.preview_lbl.configure(text="Working…")
            settings = dict(self.settings)

            def work():
                name = engine.preview_filename(info, item, settings)
                self.call_soon(lambda: self.preview_lbl.configure(text=name or "Could not build the preview."))
            threading.Thread(target=work, daemon=True).start()
            return
        tmpl = engine.output_template(item, opts)

        def sub(m):
            key = m.group(1).split(">")[0].split("|")[0].split(".")[0].split(",")[0]
            val = SAMPLE.get(key, key)
            spec = m.group(2)
            try:
                return ("%" + spec) % val if spec[-1] in "dfs" else str(val)
            except (TypeError, ValueError):
                return str(val)
        name = re.sub(r"%\(([^)]+)\)([-0-9.#]*[a-zA-Z])", sub, tmpl)
        if opts["mode"] == "audio" and opts["audio_format"] != "best":
            name = os.path.splitext(name)[0] + "." + opts["audio_format"]
        self.preview_lbl.configure(text=os.path.join(self.settings["download_dir"], name) + "   (sample values)")

    # ================================================================ queue items
    def new_item(self, url, title, opts, is_playlist=False, playlist_items="", fmt="", count=0):
        return {"id": uuid.uuid4().hex[:10], "url": url, "title": title or url, "options": copy.deepcopy(opts),
                "is_playlist": is_playlist, "playlist_items": playlist_items, "format": fmt, "count": count,
                "status": "queued", "pct": 0.0, "speed": "", "eta": "", "size": "", "file": "", "files": [],
                "error": "", "note": "", "added": time.time(), "out_dir": self.settings["download_dir"], "log": []}

    def add_from_box(self, start):
        urls = self.get_urls()
        if not urls:
            messagebox.showinfo(APP_NAME, "Paste a link first.")
            return
        opts = self.get_options()
        added = 0
        for url in urls:
            a = self.analysis if self.analysis and self.analysis["url"] == url else None
            if a and engine.is_playlist_info(a["info"]):
                info = a["info"]
                purl = info.get("webpage_url") or engine.normalize_url(url)
                keys = self.pl_list.checked_keys()
                if not keys:
                    messagebox.showinfo(APP_NAME, "No videos ticked in the list.")
                    return
                idx = [int(k) for k in keys]
                entries = a["entries"]
                if self.split_var.get():
                    for i in idx:
                        e = entries[i - 1]
                        self.items.append(self.new_item(purl, e.get("title") or engine.entry_url(e, info), opts,
                                                        True, str(i)))
                        added += 1
                else:
                    items = "" if len(idx) == len(entries) else engine.compress_indexes(idx)
                    self.items.append(self.new_item(purl, f"{info.get('title') or url} ({len(idx)} videos)",
                                                     opts, True, items, count=len(idx)))
                    added += 1
            elif a:
                info = a["info"]
                self.items.append(self.new_item(info.get("webpage_url") or url, info.get("title"), opts,
                                                False, "", a.get("format", "")))
                added += 1
            else:
                nu = engine.normalize_url(url)
                self.items.append(self.new_item(nu, url, opts, engine.looks_like_playlist(nu)))
                added += 1
        self.url_text.delete("1.0", "end")
        self.analysis = None
        self._show_area(None)
        self.info_lbl.configure(text=f"✔️ {added} item(s) added to the queue.")
        self.fmt_lbl.configure(text="")
        self.refresh_queue()
        self.save_soon()
        if start:
            self.start_queue()
            self.nb.select(self.tab_q)

    def add_items(self, items, start=True):
        self.items.extend(items)
        self.refresh_queue()
        self.save_soon()
        if start and items:
            self.start_queue()

    # ---------------------------------------------------------------- queue view
    @staticmethod
    def _bar(pct):
        pct = max(0.0, min(100.0, pct or 0.0))
        n = int(round(pct / 10))
        return "█" * n + "░" * (10 - n) + f" {pct:5.1f}%"

    def _type_text(self, it):
        o = it["options"]
        base = {"video": "Video", "audio": "Audio " + o.get("audio_format", ""), "metadata": "Metadata",
                "thumbs": "Thumbnails"}.get(o["mode"], o["mode"])
        if o["mode"] == "video":
            base += " " + ("best" if o["quality"] == "best" else o["quality"] + "p")
        if it.get("format"):
            base += " · custom"
        return base

    def _status_text(self, it):
        s = it["status"]
        text = {"queued": "Waiting", "downloading": "Downloading", "starting": "Starting", "paused": "Paused",
                "done": "✔️ Done", "failed": "❌ Failed", "pausing": "Pausing…", "stopped": "Stopped"}.get(s, s)
        if s == "downloading" and it.get("index") and it.get("count_now"):
            text += f" {it['index']}/{it['count_now']}"
        if s == "done" and it.get("note"):
            text = "✔️ " + it["note"]
        return text

    def _q_values(self, it):
        return (it.get("title", ""), self._status_text(it), self._bar(it.get("pct", 0)),
                it.get("speed", ""), it.get("eta", ""), it.get("size", ""), self._type_text(it))

    def _q_tag(self, it, i):
        tags = ["odd"] if i % 2 else []
        tags.append({"done": "done", "failed": "failed", "downloading": "active"}.get(it["status"], ""))
        return tuple(t for t in tags if t)

    def refresh_queue(self):
        sel = self.q_tree.selection()
        self.q_tree.delete(*self.q_tree.get_children())
        for i, it in enumerate(self.items):
            self.q_tree.insert("", "end", iid=it["id"], values=self._q_values(it), tags=self._q_tag(it, i))
        theme.fit_columns(self.q_tree)
        keep = [s for s in sel if self.q_tree.exists(s)]
        if keep:
            self.q_tree.selection_set(keep)
        self._update_counts()

    def _update_row(self, it):
        if self.q_tree.exists(it["id"]):
            i = self.items.index(it) if it in self.items else 0
            values = self._q_values(it)
            self.q_tree.item(it["id"], values=values, tags=self._q_tag(it, i))
            theme.fit_columns(self.q_tree, [values])
        self._update_counts()

    def _update_counts(self):
        c = {}
        for it in self.items:
            c[it["status"]] = c.get(it["status"], 0) + 1
        self.queue_lbl.configure(text=f"Queue: {c.get('downloading', 0)} active · {c.get('queued', 0)} waiting · "
                                 f"{c.get('done', 0)} done · {c.get('failed', 0)} failed")

    def _selected(self):
        ids = set(self.q_tree.selection())
        return [it for it in self.items if it["id"] in ids]

    def _find(self, iid):
        return next((it for it in self.items if it["id"] == iid), None)

    # ---------------------------------------------------------------- queue engine
    def start_queue(self):
        if not any(it["status"] in ("queued",) for it in self.items):
            for it in self.items:
                if it["status"] in ("paused", "stopped"):
                    it["status"] = "queued"
        self.running = True
        self.finished_this_run = 0
        self.refresh_queue()
        self.schedule()

    def stop_all(self):
        self.running = False
        for iid, job in list(self.jobs.items()):
            self.stop_intent[iid] = "paused"
            job.stop()
        self.status("Stopping downloads… (they can be resumed later)")

    def schedule(self):
        if not self.running or not self.tools_ready:
            return
        try:
            limit = max(1, min(3, int(self.settings.get("parallel", 1))))
        except (TypeError, ValueError):
            limit = 1
        active = len(self.jobs)
        for it in self.items:
            if active >= limit:
                break
            if it["status"] == "queued":
                self._start_item(it)
                active += 1
        if not self.jobs and not any(it["status"] == "queued" for it in self.items):
            self.running = False
            if self.finished_this_run:
                failed = sum(1 for it in self.items if it["status"] == "failed")
                msg = f"{self.finished_this_run} finished" + (f", {failed} failed" if failed else "")
                self.status(f"Queue finished: {msg}.")
                if self.settings.get("notify", True):
                    updater.notify("yt-dl-vr: queue finished", msg)
                self.bell()
                self.finished_this_run = 0

    def _start_item(self, it):
        it.update(status="downloading", pct=0.0, speed="", eta="", error="", note="", already=False)
        it["log"] = []
        settings = dict(self.settings)
        job = engine.Job(it, settings, self.events)
        self.jobs[it["id"]] = job
        job.start()
        self._update_row(it)

    def _on_event(self, iid, kind, data):
        it = self._find(iid)
        if it is None:
            return
        if kind == "line":
            text = data["text"]
            it.setdefault("log", []).append(text)
            if len(it["log"]) > 800:
                it["log"] = it["log"][-600:]
            if "has already been recorded in the archive" in text or "has already been downloaded" in text:
                it["note"] = "Already downloaded"
                it["already"] = True
            self.log(f"[{it['title'][:40]}] {text}")
        elif kind == "progress":
            if data.get("pct") is not None:
                it["pct"] = data["pct"]
            it["speed"] = data.get("speed", "").strip() if data.get("speed", "").strip() not in ("NA", "N/A", "Unknown B/s") else ""
            it["eta"] = data.get("eta", "").strip() if data.get("eta", "").strip() not in ("NA", "N/A", "Unknown") else ""
            if data.get("size"):
                it["size"] = data["size"].strip()
            if data.get("index") and it.get("is_playlist") and not it.get("playlist_items", "").isdigit():
                seen = it.setdefault("seen_idx", [])
                if data["index"] not in seen:
                    seen.append(data["index"])
                total = it.get("count") or data.get("count")
                if total:
                    it["index"] = str(len(seen))
                    it["count_now"] = total
            self._update_row(it)
        elif kind == "title":
            if not it.get("is_playlist") or it.get("playlist_items", "").isdigit():
                it["title"] = data["title"]
                self._update_row(it)
        elif kind == "file":
            it["file"] = data["path"]
            if data["path"] not in it["files"]:
                it["files"].append(data["path"])
        elif kind == "end":
            self.jobs.pop(iid, None)
            intent = self.stop_intent.pop(iid, None)
            if intent == "removed":
                pass
            elif intent == "paused" or data.get("stopped"):
                it["status"] = "paused"
            elif data.get("code") == 0:
                it.update(status="done", pct=100.0, speed="", eta="")
                self.finished_this_run += 1
                self._to_history(it)
            else:
                it.update(status="failed", speed="", eta="",
                          error=(data.get("error") or f"exit code {data.get('code')}")[:500])
                self.finished_this_run += 1
                self._to_history(it)
                self.log(f"❌ Failed: {it['title']} — {it['error']}", "err")
            self._update_row(it)
            self.save_soon()
            self.schedule()

    def _to_history(self, it):
        h = {k: v for k, v in it.items() if k != "log"}
        h["finished"] = time.time()
        h["hid"] = uuid.uuid4().hex[:10]
        self.history.append(h)
        self.refresh_history()

    # ---------------------------------------------------------------- queue actions
    def q_pause(self):
        for it in self._selected():
            if it["id"] in self.jobs:
                self.stop_intent[it["id"]] = "paused"
                it["status"] = "pausing"
                self.jobs[it["id"]].stop()
            elif it["status"] == "queued":
                it["status"] = "paused"
            self._update_row(it)
        self.save_soon()

    def q_resume(self):
        for it in self._selected():
            if it["status"] in ("paused", "stopped"):
                it["status"] = "queued"
                self._update_row(it)
        self.running = True
        self.schedule()

    def q_retry(self):
        """Try again a download that failed or was stopped."""
        for it in self._selected():
            if it["status"] in ("failed", "paused", "stopped"):
                it.update(status="queued", pct=0.0, error="", note="")
                self._update_row(it)
        self.running = True
        self.schedule()

    def q_again(self):
        """Download again, even if it was downloaded before (also overwrites the file)."""
        n = 0
        for it in self._selected():
            if it["id"] in self.jobs:
                continue
            it["ignore_archive"] = True
            it["force"] = True
            it.update(status="queued", pct=0.0, error="", note="", already=False)
            self._update_row(it)
            n += 1
        if n:
            self.running = True
            self.schedule()
        else:
            self.status("Select a finished, failed or stopped item first.")

    def q_remove(self):
        sel = self._selected()
        if not sel:
            return
        if any(it["id"] in self.jobs for it in sel) and not messagebox.askyesno(
                APP_NAME, "Some selected items are downloading. Stop and remove them?"):
            return
        for it in sel:
            if it["id"] in self.jobs:
                self.stop_intent[it["id"]] = "removed"
                self.jobs[it["id"]].stop()
            self.items.remove(it)
        self.refresh_queue()
        self.save_soon()

    def _move(self, delta):
        sel = self._selected()
        if not sel:
            return
        order = sel if delta < 0 else list(reversed(sel))
        for it in order:
            i = self.items.index(it)
            j = i + delta
            if 0 <= j < len(self.items) and self.items[j] not in sel:
                self.items[i], self.items[j] = self.items[j], self.items[i]
        self.refresh_queue()
        self.q_tree.selection_set([it["id"] for it in sel])
        self.save_soon()

    def q_up(self):
        self._move(-1)

    def q_down(self):
        self._move(1)

    @staticmethod
    def _folder_of(it):
        if it.get("file"):
            return os.path.dirname(it["file"])
        return it.get("out_dir") or ""

    def q_open_folder(self):
        for it in self._selected()[:3]:
            if it.get("file") and os.path.exists(it["file"]):
                open_path(it["file"], select=True)
            else:
                open_path(self._folder_of(it))

    def q_open_file(self):
        for it in self._selected()[:1]:
            if it.get("file") and os.path.exists(it["file"]):
                open_path(it["file"])
            else:
                self.status("No file yet for this item.")

    def q_copy(self):
        sel = self._selected()
        if sel:
            self.clipboard_clear()
            self.clipboard_append("\n".join(it["url"] for it in sel))
            self.status(f"✔️ {len(sel)} link(s) copied.")

    def q_log(self):
        sel = self._selected()
        if not sel:
            return
        it = sel[0]
        d = dialogs.Dialog(self, f"Log: {it['title'][:60]}", width=900, height=520)
        tx = theme.text_widget(d.body, wrap="none", font=theme.MONO)
        content = "\n".join(it.get("log") or []) or (f"No log in this session. Last error: {it.get('error') or 'none'}")
        tx.insert("1.0", content)
        tx.pack(fill="both", expand=True)
        bar = ttk.Frame(d.body)
        bar.pack(fill="x", pady=(8, 0))
        ttk.Button(bar, text="Close", command=d.destroy).pack(side="right")
        ttk.Button(bar, text="Export…", style="Accent.TButton",
                   command=lambda: self.export_log(content, f"yt-dl-vr-item-{it['id']}.txt")).pack(side="right", padx=6)
        d.show()

    def q_clear_done(self):
        self.items = [it for it in self.items if it["status"] != "done"]
        self.refresh_queue()
        self.save_soon()

    # ================================================================ history
    def _repair_history(self):
        """Older versions read accented names wrongly ("Associa��o").
        Find the real file on disk and fix the entry."""
        import glob
        changed = False
        for h in self.history:
            f = h.get("file") or ""
            if "\ufffd" not in f:
                continue
            pattern = glob.escape(f).replace("\ufffd", "?")
            # one wrong byte per accented letter, but the real letter may be 1 char: try both
            hits = glob.glob(pattern) or glob.glob(re.sub(r"\?+", "?", pattern))
            if len(hits) == 1:
                h["file"] = hits[0]
                h["files"] = [hits[0]]
                if "\ufffd" in (h.get("title") or ""):
                    h["title"] = os.path.splitext(os.path.basename(hits[0]))[0]
                changed = True
        if changed:
            store.save_json(paths.HISTORY_FILE, self.history[-2000:])

    def refresh_history(self):
        self.h_tree.delete(*self.h_tree.get_children())
        for i, h in enumerate(reversed(self.history[-2000:])):
            when = dt.datetime.fromtimestamp(h.get("finished", 0)).strftime("%d/%m/%Y %H:%M")
            res = ("✔️ " + (h.get("note") or "Done")) if h["status"] == "done" else "❌ " + (h.get("error") or "Failed")[:120]
            tags = ["odd"] if i % 2 else []
            tags.append("done" if h["status"] == "done" else "failed")
            self.h_tree.insert("", "end", iid=h["hid"], tags=tuple(tags),
                               values=(when, h.get("title", ""), res, h.get("file") or self._folder_of(h), h.get("url", "")))

    def _h_selected(self):
        ids = set(self.h_tree.selection())
        return [h for h in self.history if h.get("hid") in ids]

    def _requeue(self, hs):
        items = []
        for h in hs:
            it = self.new_item(h["url"], h.get("title"), h.get("options") or self.get_options(), h.get("is_playlist", False),
                               h.get("playlist_items", ""), h.get("format", ""), h.get("count", 0))
            if h["status"] == "done":
                it["ignore_archive"] = True
                it["force"] = True
            items.append(it)
        self.add_items(items)
        if items:
            self.nb.select(self.tab_q)

    def h_retry(self):
        self._requeue(self._h_selected())

    def h_retry_failed(self):
        latest = {}
        for h in self.history:
            latest[(h["url"], h.get("playlist_items", ""))] = h
        failed = [h for h in latest.values() if h["status"] == "failed"]
        if not failed:
            self.status("No failed downloads.")
            return
        self._requeue(failed)

    def h_open_folder(self):
        for h in self._h_selected()[:3]:
            if h.get("file") and os.path.exists(h["file"]):
                open_path(h["file"], select=True)
            else:
                open_path(self._folder_of(h))

    def h_open_file(self):
        for h in self._h_selected()[:1]:
            if h.get("file") and os.path.exists(h["file"]):
                open_path(h["file"])

    def h_copy(self):
        hs = self._h_selected()
        if hs:
            self.clipboard_clear()
            self.clipboard_append("\n".join(h["url"] for h in hs))
            self.status(f"✔️ {len(hs)} link(s) copied.")

    def h_remove(self):
        ids = set(self.h_tree.selection())
        self.history = [h for h in self.history if h.get("hid") not in ids]
        self.refresh_history()
        self.save_soon()

    def h_clear(self):
        if messagebox.askyesno(APP_NAME, "Clear the whole history? (Files are not deleted.)"):
            self.history = []
            self.refresh_history()
            self.save_soon()

    # ================================================================ watched
    def refresh_watched(self):
        self.w_tree.delete(*self.w_tree.get_children())
        for i, w in enumerate(self.watched):
            when = dt.datetime.fromtimestamp(w["checked"]).strftime("%d/%m/%Y %H:%M") if w.get("checked") else "never"
            self.w_tree.insert("", "end", iid=w["id"], tags=("odd",) if i % 2 else (),
                               values=(w["name"], w["url"], when, w.get("last_new", ""), "Yes" if w.get("auto") else "No"))

    def _w_selected(self):
        ids = set(self.w_tree.selection())
        return [w for w in self.watched if w["id"] in ids]

    @staticmethod
    def _entry_key(e):
        return f"{(e.get('ie_key') or '').lower()} {e.get('id')}"

    @staticmethod
    def _archive_keys():
        keys = set()
        for m in ("video", "audio"):
            try:
                with open(paths.archive_file(m), "r", encoding="utf-8") as f:
                    keys.update(line.strip().lower() for line in f if line.strip())
            except OSError:
                pass
        return keys

    def w_add(self):
        urls = self.get_urls()
        r = dialogs.AskDialog(self, "Watch a channel or playlist",
                              [("url", "Channel or playlist link", urls[0] if urls else ""),
                               ("name", "Name (optional)", "")], ok_text="Add").show()
        if not r or not r["url"]:
            return
        url = engine.normalize_url(r["url"])
        self.status("Reading channel…")
        settings = dict(self.settings)

        def work():
            try:
                info = engine.analyze(url, settings, playlist_end=200)
                self.call_soon(self._w_added, url, r["name"], info)
            except Exception as e:  # noqa: BLE001
                self.call_soon(self._analysis_failed, url, str(e))
        threading.Thread(target=work, daemon=True).start()

    def _w_added(self, url, name, info):
        entries = [e for e in (info.get("entries") or []) if e]
        name = name or info.get("channel") or info.get("uploader") or info.get("title") or url
        mark = messagebox.askyesno(
            APP_NAME, f"“{name}” has {len(entries)} recent videos.\n\n"
            "Yes = treat these as already seen (only future uploads will be offered).\n"
            "No = offer them all at the next check.")
        w = {"id": uuid.uuid4().hex[:10], "name": name, "url": url, "auto": False,
             "options": self.get_options(), "seen": [self._entry_key(e) for e in entries] if mark else [],
             "checked": time.time() if mark else 0, "last_new": ""}
        self.watched.append(w)
        self.refresh_watched()
        self.save_soon()
        self.status(f"✔️ Watching “{name}”.")

    def w_remove(self):
        sel = self._w_selected()
        if sel and messagebox.askyesno(APP_NAME, f"Stop watching {len(sel)} item(s)?"):
            ids = {w["id"] for w in sel}
            self.watched = [w for w in self.watched if w["id"] not in ids]
            self.refresh_watched()
            self.save_soon()

    def w_toggle_auto(self):
        for w in self._w_selected():
            w["auto"] = not w.get("auto")
        self.refresh_watched()
        self.save_soon()

    def w_set_options(self):
        sel = self._w_selected()
        for w in sel:
            w["options"] = self.get_options()
        if sel:
            self.status(f"✔️ Current options saved for {len(sel)} watched item(s).")
            self.save_soon()

    def w_open(self):
        for w in self._w_selected()[:1]:
            import webbrowser
            webbrowser.open(w["url"])

    def w_check(self, selected=False, silent=False):
        targets = self._w_selected() if selected else list(self.watched)
        if not targets:
            if not silent:
                self.status("Nothing to check.")
            return
        if not self.tools_ready:
            self.status("Please wait: tools are still being prepared.")
            return
        settings = dict(self.settings)
        archive = self._archive_keys()
        self.status(f"Checking {len(targets)} watched item(s)…")

        def work():
            found = []
            for w in targets:
                try:
                    info = engine.analyze(w["url"], settings, playlist_end=30)
                except Exception as e:  # noqa: BLE001
                    self.call_soon(self.log, f"❌ Watched check failed for {w['name']}: {e}", "err")
                    continue
                seen = set(w.get("seen", []))
                new = [e for e in (info.get("entries") or []) if e and self._entry_key(e) not in seen
                       and self._entry_key(e).lower() not in archive]
                found.append((w, info, new))
            self.call_soon(self._w_results, found, silent)
        threading.Thread(target=work, daemon=True).start()

    def _w_results(self, found, silent):
        pick_rows, pick_map, auto_items = [], {}, []
        for w, info, new in found:
            w["checked"] = time.time()
            w["last_new"] = str(len(new))
            for e in new:
                w.setdefault("seen", []).append(self._entry_key(e))
            w["seen"] = w["seen"][-5000:]
            for e in new:
                url = engine.entry_url(e, info)
                if w.get("auto"):
                    auto_items.append(self.new_item(url, e.get("title") or url, w.get("options") or self.get_options()))
                else:
                    k = uuid.uuid4().hex[:8]
                    pick_map[k] = (w, e, url)
                    pick_rows.append((k, (w["name"], e.get("title") or url, engine.human_duration(e.get("duration")))))
        self.refresh_watched()
        self.save_soon()
        if auto_items:
            self.add_items(auto_items)
            self.log(f"[yt-dl-vr] {len(auto_items)} new video(s) from watched channels added to the queue.", "app")
        if pick_rows:
            keys = dialogs.PickDialog(self, "New videos", f"{len(pick_rows)} new video(s) found. "
                                      "Tick the ones to download.", pick_rows,
                                      ("Channel / playlist", "Title", "Length"), (200, 520, 80)).show()
            if keys:
                items = []
                for k in keys:
                    w, e, url = pick_map[k]
                    items.append(self.new_item(url, e.get("title") or url, w.get("options") or self.get_options()))
                self.add_items(items)
                self.nb.select(self.tab_q)
        elif not auto_items and not silent:
            messagebox.showinfo(APP_NAME, "No new videos.")
        self.status(f"Watched check done: {len(pick_rows) + len(auto_items)} new.")

    # ================================================================ updates
    def _startup(self):
        threading.Thread(target=updater.cleanup_after_update,
                         args=(lambda t: self.call_soon(self.app_log, t),), daemon=True).start()
        for it in self.items:
            if it["status"] in ("downloading", "starting", "pausing"):
                it["status"] = "queued"
            it.setdefault("log", [])
        self.refresh_queue()
        self.run_updates(force=False, startup=True)

    def run_updates(self, force=False, startup=False):
        if self.jobs and not startup:
            messagebox.showinfo(APP_NAME, "Wait until downloads finish (or stop them) before updating.")
            return
        self.tools_ready = False
        settings = self.settings

        def log(text):
            self.call_soon(self.app_log, text)

        def progress(label, done, total):
            self.call_soon(self._show_progress, label, done, total)

        def work():
            try:
                if startup or not force:
                    upd = updater.check_app_update(settings, log)
                    if upd:
                        version, url = upd
                        log(f"Updating yt-dl-vr to {version}…")
                        try:
                            restart = updater.apply_app_update(url, progress, log)
                            self.call_soon(self._quit_for_update, restart)
                            return
                        except Exception as e:  # noqa: BLE001
                            log(f"❌ App update failed ({e}).")
                try:
                    if force and paths.IS_WIN:
                        try:
                            os.remove(os.path.join(paths.BIN, "yt-dlp.exe"))
                        except OSError:
                            pass
                    updater.ensure_ytdlp(settings, log, progress)
                except Exception as e:  # noqa: BLE001
                    log(f"❌ yt-dlp update failed ({e}).")
                try:
                    updater.ensure_ffmpeg(settings, log, progress, force=force)
                except Exception as e:  # noqa: BLE001
                    log(f"❌ ffmpeg update failed ({e}).")
                if settings.get("engine") == "youtube-dl" or force:
                    try:
                        updater.ensure_youtube_dl(settings, log, progress, force=force)
                    except Exception as e:  # noqa: BLE001
                        log(f"❌ youtube-dl download failed ({e}).")
            finally:
                self.call_soon(self._tools_done, startup)
        threading.Thread(target=work, daemon=True).start()

    def _show_progress(self, label, done, total):
        if self.progress_dlg is None or not self.progress_dlg.winfo_exists():
            self.progress_dlg = dialogs.ProgressDialog(self)
        self.progress_dlg.set(label, done, total)

    def _tools_done(self, startup):
        if self.progress_dlg is not None and self.progress_dlg.winfo_exists():
            self.progress_dlg.destroy()
        self.progress_dlg = None
        self.tools_ready = True
        self.save_soon()
        self.refresh_versions()
        if not engine.tool_path(self.settings.get("engine", "yt-dlp")):
            self.app_log("❌ The download tool is missing. Check your internet, then Settings > Reinstall tools.")
            return
        self.app_log("Ready.")
        if startup:
            if self.settings.get("auto_resume", True) and any(it["status"] == "queued" for it in self.items):
                self.app_log("Resuming unfinished downloads…")
                self.running = True
                self.schedule()
            if self.settings.get("check_watched", True) and self.watched:
                self.w_check(selected=False, silent=True)

    def refresh_versions(self):
        def work():
            v1 = engine.tool_version("yt-dlp")
            v2 = engine.tool_version("youtube-dl") if engine.tool_path("youtube-dl") else "not installed"
            ff = "installed" if engine.ffmpeg_path() else "missing"
            self._tool_ver = v1
            self.call_soon(lambda: self.ver_lbl.configure(
                text=f"yt-dl-vr {VERSION}  ·  yt-dlp {v1}  ·  youtube-dl {v2}  ·  ffmpeg {ff}"))
        threading.Thread(target=work, daemon=True).start()

    def _quit_for_update(self, restart=None):
        self.save_all()
        self._flush_log_file()
        if restart:
            try:
                updater.start_detached(restart)
            except OSError as e:
                self.app_log(f"❌ Could not restart ({e}). Please open yt-dl-vr again.")
        self.destroy()
        os._exit(0)

    # ================================================================ loop & close
    def _poll(self):
        try:
            for _ in range(500):
                fn, args = self.calls.get_nowait()
                try:
                    fn(*args)
                except Exception as e:  # noqa: BLE001
                    self.log(f"❌ Internal error: {e}", "err")
        except queue.Empty:
            pass
        try:
            for _ in range(2000):
                iid, kind, data = self.events.get_nowait()
                self._on_event(iid, kind, data)
        except queue.Empty:
            pass
        self._flush_log_file()
        self.after(150, self._poll)

    def on_close(self):
        if self.jobs:
            if not messagebox.askyesno(APP_NAME, "Downloads are running. Stop them and quit?\n"
                                       "They will resume next time you open yt-dl-vr."):
                return
            for iid, job in list(self.jobs.items()):
                self.stop_intent[iid] = "paused"
                job.stop()
            for it in self.items:
                if it["status"] in ("downloading", "pausing"):
                    it["status"] = "queued"
        self.save_all()
        self._flush_log_file()
        self.destroy()


# ==================================================================== first run
def first_run():
    """Returns True to continue starting, False to exit (cancelled or relaunched elsewhere)."""
    root = BaseTk()
    theme.apply(root)
    root.withdraw()
    exe_dir = paths.APP
    suggest = exe_dir if os.path.basename(exe_dir).lower() == "yt-dl-vr" else os.path.join(exe_dir, "yt-dl-vr")
    if not paths.FROZEN:
        suggest = exe_dir
    r = dialogs.SetupDialog(root, suggest, store.DEFAULT_SETTINGS["download_dir"], paths.IS_WIN).show()
    if not r:
        root.destroy()
        return False
    target = r["app"]
    settings = store.load_settings()
    settings["download_dir"] = r["download"]
    try:
        os.makedirs(target, exist_ok=True)
        os.makedirs(r["download"], exist_ok=True)
    except OSError as e:
        messagebox.showerror(APP_NAME, f"Could not create the folder:\n{e}", parent=root)
        root.destroy()
        return False
    same = os.path.normcase(os.path.abspath(target)) == os.path.normcase(os.path.abspath(paths.APP))
    if paths.FROZEN and not same:
        dest_exe = os.path.join(target, paths.EXE_NAME)
        shutil.copy2(sys.executable, dest_exe)
        store.save_json(os.path.join(target, "data", "settings.json"), settings)
    else:
        dest_exe = sys.executable if paths.FROZEN else ""
        paths.ensure_dirs()
        store.save_json(paths.SETTINGS_FILE, settings)
    if paths.IS_WIN and paths.FROZEN and (r["desktop"] or r["startmenu"]):
        if not create_shortcuts(dest_exe, r["desktop"], r["startmenu"]):
            messagebox.showwarning(APP_NAME, "yt-dl-vr is installed, but the shortcut could not be created.\n"
                                   "Open the app from its folder, then Settings > Create shortcuts:\n"
                                   f"{dest_exe}", parent=root)
    root.destroy()
    if paths.FROZEN and not same:
        updater.start_detached(dest_exe)
        return False
    return True


def create_shortcuts(exe, desktop=True, startmenu=True):
    """Desktop / Start menu shortcuts to exe. True if all asked for exist."""
    ok = True
    if desktop:
        ok &= updater.make_shortcut(os.path.join(updater.special_folder("Desktop"), "yt-dl-vr.lnk"), exe)
    if startmenu:
        ok &= updater.make_shortcut(os.path.join(updater.special_folder("Programs"), "yt-dl-vr.lnk"), exe)
    return bool(ok)


def run():
    if paths.IS_WIN:
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("vr.ytdlvr")
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(1)
            except Exception:  # noqa: BLE001
                ctypes.windll.user32.SetProcessDPIAware()
        except Exception:  # noqa: BLE001
            pass
    if updater.promote_new_exe():
        return  # an unfinished update: the real yt-dl-vr.exe was started instead
    if not os.path.isfile(paths.SETTINGS_FILE) or "--setup" in sys.argv:
        if not first_run():
            return
    app = App()
    app.mainloop()
