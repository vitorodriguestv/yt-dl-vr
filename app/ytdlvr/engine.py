"""Builds yt-dlp / youtube-dl commands, runs them and reads their output."""
import json
import locale
import os
import re
import shlex
import shutil
import subprocess
import threading

from . import paths

NO_WINDOW = subprocess.CREATE_NO_WINDOW if paths.IS_WIN else 0

ENGINES = {"yt-dlp": "yt-dlp", "youtube-dl": "youtube-dl"}

PROGRESS_TEMPLATE = ("download:[vrp]%(progress._percent_str)s|%(progress._speed_str)s|"
                     "%(progress._eta_str)s|%(progress._total_bytes_str)s|"
                     "%(progress._total_bytes_estimate_str)s|%(info.playlist_index)s|%(info.n_entries)s")
YTDL_PROGRESS_RE = re.compile(r"\[download\]\s+([\d.]+)%\s+of\s+~?\s*(\S+)(?:\s+at\s+(\S+))?(?:\s+ETA\s+(\S+))?")
YTDL_DEST_RE = re.compile(r'(?:\[download\] Destination: |\[ffmpeg\] Destination: |Merging formats into ")(.+?)"?$')
YTDL_ITEM_RE = re.compile(r"\[download\] Downloading (?:video|item) (\d+) of (\d+)")

YT_CHANNEL_RE = re.compile(r"^(https?://(?:www\.|m\.)?youtube\.com/(?:@[^/?#]+|channel/[^/?#]+|c/[^/?#]+|user/[^/?#]+))/?$", re.I)


def tool_path(engine="yt-dlp"):
    name = ENGINES.get(engine, "yt-dlp")
    local = os.path.join(paths.BIN, paths.exe(name))
    if os.path.isfile(local):
        return local
    return shutil.which(name)


def ffmpeg_path():
    local = os.path.join(paths.BIN, paths.exe("ffmpeg"))
    if os.path.isfile(local):
        return local
    return shutil.which("ffmpeg")


def normalize_url(url):
    """A bare YouTube channel link lists its tabs; point it at the Videos tab."""
    url = url.strip()
    m = YT_CHANNEL_RE.match(url)
    return m.group(1) + "/videos" if m else url


def looks_like_playlist(url):
    u = url.lower()
    if "watch?v=" in u or "youtu.be/" in u:
        return False
    return ("list=" in u or "/playlist" in u or "/@" in u or "/channel/" in u
            or "/c/" in u or "/user/" in u)


def decode(raw):
    """Text from a tool. UTF-8 first; if that fails, the Windows code page
    (so "ç" and "ã" never turn into "�")."""
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        for enc in (locale.getpreferredencoding(False), "cp1252"):
            try:
                return raw.decode(enc or "cp1252")
            except (UnicodeDecodeError, LookupError):
                pass
        return raw.decode("utf-8", "replace")


def child_env():
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    return env


def _common(settings, engine):
    args = ["--encoding", "utf-8"]  # file names and titles with accents
    if engine == "yt-dlp":
        args.append("--ignore-config")
        b = settings.get("cookies_browser", "none")
        if b and b != "none":
            args += ["--cookies-from-browser", b]
    if settings.get("proxy"):
        args += ["--proxy", settings["proxy"]]
    return args


def split_extra(text):
    try:
        parts = shlex.split(text, posix=False)
    except ValueError:
        parts = text.split()
    return [p[1:-1] if len(p) > 1 and p[0] == p[-1] and p[0] in "\"'" else p for p in parts]


def has_extras(o):
    return bool(o["subs"] or o["auto_subs"] or o["write_thumb"] or o["write_desc"]
                or o["write_info"] or o["keep_av"])


def output_template(item, o):
    t = (o.get("template") or "%(title)s.%(ext)s").strip()
    group = o.get("group_folder", "auto")
    if group == "always" or (group == "auto" and has_extras(o) and o["mode"] in ("video", "audio")):
        t = "%(title).120B [%(id)s]/" + t
    if item.get("is_playlist") and o.get("playlist_folder", True):
        t = "%(playlist_title|playlist)s/" + t
    return t


def format_spec(item, o, engine):
    if item.get("format"):
        return item["format"]
    q = o.get("quality", "best")
    if engine == "yt-dlp":
        if q == "best":
            return "bv*+ba/b"
        if q == "worst":
            return "wv*+wa/w"
        return f"bv*[height<={q}]+ba/b[height<={q}]"
    if q == "best":
        return "bestvideo+bestaudio/best"
    if q == "worst":
        return "worstvideo+worstaudio/worst"
    return f"bestvideo[height<={q}]+bestaudio/best[height<={q}]"


def format_args(item, o, engine, notes=None):
    """The -f / -S part of the command (what quality and codec gets picked)."""
    ytdlp = engine == "yt-dlp"
    if o["mode"] == "audio":
        return ["-f", item.get("format") or ("ba/b" if ytdlp else "bestaudio/best")]
    if o["mode"] != "video":
        return []
    args = ["-f", format_spec(item, o, engine)]
    sort = []
    if o.get("vcodec", "any") != "any":
        sort.append({"h264": "vcodec:h264", "vp9": "vcodec:vp9", "av1": "vcodec:av01"}[o["vcodec"]])
    if o.get("container") == "mp4":
        sort.append("ext:mp4:m4a")
    if sort:
        if ytdlp:
            args += ["-S", ",".join(["res"] + sort)]
        elif notes is not None:
            notes.append("codec preference")
    return args


def build_command(item, settings):
    """Return (cmd list, list of notes about ignored options)."""
    engine = settings.get("engine", "yt-dlp")
    tool = tool_path(engine)
    if not tool:
        raise RuntimeError(f"{engine} not found. Use Settings > Reinstall tools.")
    o = item["options"]
    mode = o["mode"]
    notes = []
    out_dir = item.get("out_dir") or settings["download_dir"]
    template = output_template(item, o)
    cmd = [tool, "--newline"]
    cmd += _common(settings, engine)
    ff = ffmpeg_path()
    if ff:
        cmd += ["--ffmpeg-location", os.path.dirname(ff)]

    ytdlp = engine == "yt-dlp"
    if ytdlp:
        cmd += ["--no-colors", "--progress", "--progress-template", PROGRESS_TEMPLATE,
                "--print", "before_dl:[vrt]%(title)s",
                "--print", "after_move:[vrf]%(filepath)s",
                "--no-simulate", "--no-quiet",
                "-P", out_dir, "-o", template,
                "-N", str(settings.get("fragments", 4))]
    else:
        cmd += ["-o", os.path.join(out_dir, template.replace("%(playlist_title|playlist)s", "%(playlist)s"))]
    cmd += ["--retries", str(settings.get("retries", 10)), "--continue"]
    if item.get("force") and ytdlp:
        cmd.append("--force-overwrites")  # "Download again": replace the file that is already there
    if settings.get("rate_limit"):
        cmd += ["-r", settings["rate_limit"]]

    # playlist handling
    if item.get("is_playlist"):
        cmd.append("--yes-playlist")
        if item.get("playlist_items"):
            cmd += ["-I" if ytdlp else "--playlist-items", item["playlist_items"]]
    else:
        cmd.append("--no-playlist")

    if mode == "video":
        cmd += format_args(item, o, engine, notes)
        if o.get("container", "any") != "any":
            cmd += ["--merge-output-format", o["container"]]
            if ytdlp and o["container"] in ("mp4", "mkv"):
                cmd += ["--remux-video", o["container"]]
        if o.get("keep_av"):
            cmd.append("-k")
    elif mode == "audio":
        cmd += format_args(item, o, engine, notes) + ["-x"]
        if o.get("audio_format", "best") != "best":
            cmd += ["--audio-format", o["audio_format"]]
        cmd += ["--audio-quality", str(o.get("audio_quality", "0"))]
    elif mode == "metadata":
        cmd += ["--skip-download", "--write-info-json"]
    elif mode == "thumbs":
        cmd += ["--skip-download", "--write-thumbnail"]

    if o.get("subs") or o.get("auto_subs") or (o.get("embed_subs") and mode == "video"):
        if o.get("subs"):
            cmd.append("--write-subs" if ytdlp else "--write-sub")
        if o.get("auto_subs"):
            cmd.append("--write-auto-subs" if ytdlp else "--write-auto-sub")
        cmd += ["--sub-langs" if ytdlp else "--sub-lang", o.get("sub_langs") or "en"]
        if o.get("embed_subs") and mode == "video":
            cmd.append("--embed-subs")

    if o.get("write_thumb") and mode != "thumbs":
        cmd.append("--write-thumbnail")
    if o.get("thumb_jpg") and (o.get("write_thumb") or o.get("embed_thumb") or mode == "thumbs"):
        if ytdlp:
            cmd += ["--convert-thumbnails", "jpg"]
        else:
            notes.append("convert thumbnails")
    if o.get("embed_thumb") and mode in ("video", "audio"):
        cmd.append("--embed-thumbnail")
    if o.get("embed_meta") and mode in ("video", "audio"):
        cmd.append("--embed-metadata" if ytdlp else "--add-metadata")
    if o.get("write_desc"):
        cmd.append("--write-description")
    if o.get("write_info") and mode != "metadata":
        cmd.append("--write-info-json")

    sb = o.get("sponsorblock", "off")
    if sb != "off" and mode in ("video", "audio"):
        if ytdlp:
            cmd += ["--sponsorblock-remove" if sb == "remove" else "--sponsorblock-mark",
                    o.get("sb_cats") or "sponsor"]
        else:
            notes.append("SponsorBlock")

    if settings.get("use_archive") and mode in ("video", "audio") and not item.get("ignore_archive"):
        cmd += ["--download-archive", paths.archive_file(mode)]

    if not ytdlp and settings.get("cookies_browser", "none") != "none":
        notes.append("browser cookies")
    if o.get("extra_args"):
        cmd += split_extra(o["extra_args"])
    cmd += ["--", item["url"]]
    return cmd, notes


# ---------------------------------------------------------------- analyze
def analyze(url, settings, playlist_end=None, timeout=180):
    """Return the -J info dict (flat for playlists). Raises RuntimeError on failure."""
    engine = settings.get("engine", "yt-dlp")
    tool = tool_path(engine)
    if not tool:
        raise RuntimeError(f"{engine} not found. Use Settings > Reinstall tools.")
    cmd = [tool, "-J", "--flat-playlist", "--no-warnings"] + _common(settings, engine)
    if playlist_end:
        cmd += ["--playlist-end", str(playlist_end)]
    cmd += ["--", normalize_url(url)]
    try:
        p = subprocess.run(cmd, capture_output=True, timeout=timeout, env=child_env(),
                           creationflags=NO_WINDOW)
    except subprocess.TimeoutExpired:
        raise RuntimeError("Timed out while reading the link.")
    out = decode(p.stdout)
    err = decode(p.stderr)
    if p.returncode != 0 or not out.strip():
        msg = "\n".join(l for l in err.splitlines() if "ERROR" in l) or err.strip() or "Unknown error"
        raise RuntimeError(msg)
    return json.loads(out)


def is_playlist_info(info):
    return info.get("_type") in ("playlist", "multi_video") or ("entries" in info and not info.get("formats"))


def entry_url(entry, parent=None):
    u = entry.get("url") or entry.get("webpage_url") or ""
    if u.startswith("http"):
        return u
    if entry.get("ie_key", "").lower().startswith("youtube") and entry.get("id"):
        return "https://www.youtube.com/watch?v=" + entry["id"]
    return entry.get("webpage_url") or u or (parent or {}).get("webpage_url", "")


def human_size(n):
    if not n:
        return ""
    n = float(n)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if n < 1024:
            return f"{n:.1f} {unit}" if unit != "B" else f"{int(n)} B"
        n /= 1024
    return f"{n:.1f} PiB"


def human_duration(s):
    if not s:
        return ""
    s = int(s)
    h, r = divmod(s, 3600)
    m, s = divmod(r, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def format_rows(info):
    """Rows for the format picker, best first."""
    rows = []
    for f in info.get("formats") or []:
        if f.get("ext") == "mhtml" or (f.get("format_note") or "").startswith("storyboard"):
            continue
        v = f.get("vcodec")  # None = unknown, "none" = not present
        a = f.get("acodec")
        has_v, has_a = v != "none", a != "none"
        if f.get("video_ext") == "none" or f.get("resolution") == "audio only":
            has_v = False
        kind = "video+audio" if has_v and has_a else ("video" if has_v else ("audio" if has_a else "video+audio"))
        v, a = v or "", a or ""
        res = f.get("resolution") or (f"{f.get('width')}x{f.get('height')}" if f.get("height") else "")
        if kind == "audio":
            res = "audio only"
        size = f.get("filesize") or f.get("filesize_approx")
        rows.append({
            "id": f.get("format_id", ""), "ext": f.get("ext", ""), "res": res,
            "height": f.get("height") or 0, "fps": f.get("fps") or "",
            "vcodec": "" if v == "none" else v.split(".")[0], "acodec": "" if a == "none" else a.split(".")[0],
            "size": human_size(size), "tbr": f"{int(f['tbr'])}k" if f.get("tbr") else "",
            "note": f.get("format_note") or "", "kind": kind,
        })
    rows.reverse()
    return rows


def compress_indexes(nums):
    nums = sorted(set(nums))
    out, start, prev = [], None, None
    for n in nums:
        if start is None:
            start = prev = n
        elif n == prev + 1:
            prev = n
        else:
            out.append(f"{start}-{prev}" if prev != start else str(start))
            start = prev = n
    if start is not None:
        out.append(f"{start}-{prev}" if prev != start else str(start))
    return ",".join(out)


# ---------------------------------------------------------------- running
class Job:
    """Runs one queue item in a thread; pushes events into a queue.Queue."""

    def __init__(self, item, settings, events):
        self.item = item
        self.settings = settings
        self.events = events
        self.proc = None
        self.stopped = False
        self.thread = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self.thread.start()

    def stop(self):
        self.stopped = True
        p = self.proc
        if p and p.poll() is None:
            if paths.IS_WIN:
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)],
                               capture_output=True, creationflags=NO_WINDOW)
            else:
                p.terminate()

    def _emit(self, kind, **data):
        self.events.put((self.item["id"], kind, data))

    def _run(self):
        try:
            cmd, notes = build_command(self.item, self.settings)
        except Exception as e:  # noqa: BLE001
            self._emit("end", code=-1, error=str(e))
            return
        if notes:
            self._emit("line", text=f"[yt-dl-vr] Not supported by this engine, ignored: {', '.join(notes)}")
        os.makedirs(self.item.get("out_dir") or self.settings["download_dir"], exist_ok=True)
        self._emit("line", text="> " + subprocess.list2cmdline(cmd))
        last_error = ""
        try:
            self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                         env=child_env(), creationflags=NO_WINDOW)
            for raw in self.proc.stdout:
                line = decode(raw).rstrip("\r\n")
                if not line:
                    continue
                if line.startswith("ERROR"):
                    last_error = line
                self._parse(line)
            code = self.proc.wait()
        except Exception as e:  # noqa: BLE001
            self._emit("end", code=-1, error=str(e))
            return
        self._emit("end", code=code, error=last_error, stopped=self.stopped)

    def _parse(self, line):
        if line.startswith("[vrp]"):
            parts = (line[5:].split("|") + [""] * 7)[:7]
            pct, speed, eta, total, est, idx, n = (p.strip() for p in parts)
            try:
                pctv = float(pct.rstrip("%"))
            except ValueError:
                pctv = None
            self._emit("progress", pct=pctv, speed=speed, eta=eta,
                       size=total if total not in ("NA", "N/A", "") else est,
                       index=idx if idx not in ("NA", "None") else "", count=n if n not in ("NA", "None") else "")
            return
        if line.startswith("[vrt]"):
            self._emit("title", title=line[5:])
        elif line.startswith("[vrf]"):
            self._emit("file", path=line[5:])
        else:
            m = YTDL_PROGRESS_RE.search(line)
            if m and self.settings.get("engine") == "youtube-dl":
                self._emit("progress", pct=float(m.group(1)), speed=m.group(3) or "", eta=m.group(4) or "",
                           size=m.group(2), index="", count="")
                return
            m = YTDL_DEST_RE.search(line)
            if m:
                self._emit("file", path=m.group(1).strip('"'))
            m = YTDL_ITEM_RE.search(line)
            if m:
                self._emit("progress", pct=None, speed="", eta="", size="", index=m.group(1), count=m.group(2))
        self._emit("line", text=line)


def tool_version(engine="yt-dlp"):
    t = tool_path(engine)
    if not t:
        return "not installed"
    try:
        p = subprocess.run([t, "--version"], capture_output=True, timeout=30, creationflags=NO_WINDOW)
        return decode(p.stdout).strip() or "unknown"
    except Exception:  # noqa: BLE001
        return "unknown"


def preview_filename(info, item, settings):
    """Real file name for the analyzed video, using the current template."""
    tool = tool_path("yt-dlp")
    if not tool or not info or is_playlist_info(info):
        return None
    import tempfile
    o = item["options"]
    fd, tmp = tempfile.mkstemp(suffix=".info.json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(info, f)
        cmd = [tool, "--ignore-config", "--encoding", "utf-8", "--load-info-json", tmp, "--print", "filename",
               "-o", output_template(item, o), "-P", settings["download_dir"]]
        if o["mode"] == "audio" and o.get("audio_format", "best") != "best":
            cmd += ["-f", "ba/b"]
        p = subprocess.run(cmd, capture_output=True, timeout=30, env=child_env(), creationflags=NO_WINDOW)
        name = decode(p.stdout).strip().splitlines()
        if name and o["mode"] == "audio" and o.get("audio_format", "best") not in ("best", ""):
            base = os.path.splitext(name[-1])[0]
            return base + "." + o["audio_format"].replace("vorbis", "ogg").replace("aac", "m4a")
        return name[-1] if name else None
    except Exception:  # noqa: BLE001
        return None
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass


def auto_format_ids(info, options, settings):
    """Ask yt-dlp which formats it would pick with the current Options.
    Returns a list of format ids (e.g. ["137", "140"]) or []."""
    tool = tool_path("yt-dlp")
    if not tool or not info or is_playlist_info(info) or settings.get("engine", "yt-dlp") != "yt-dlp":
        return []
    import tempfile
    args = format_args({}, options, "yt-dlp")
    if not args:
        return []
    fd, tmp = tempfile.mkstemp(suffix=".info.json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(info, f)
        cmd = [tool, "--ignore-config", "--no-warnings", "--load-info-json", tmp, "--simulate",
               "--print", "format_id"] + args
        p = subprocess.run(cmd, capture_output=True, timeout=60, env=child_env(), creationflags=NO_WINDOW)
        lines = decode(p.stdout).strip().splitlines()
        return lines[-1].strip().split("+") if lines else []
    except Exception:  # noqa: BLE001
        return []
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
