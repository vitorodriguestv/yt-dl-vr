"""Downloads and updates yt-dlp, ffmpeg, youtube-dl and the app itself."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

from . import VERSION, paths
from .engine import NO_WINDOW, child_env, tool_path

UA = {"User-Agent": "yt-dl-vr-updater"}
YTDLP_URLS = {
    "stable": "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe",
    "nightly": "https://github.com/yt-dlp/yt-dlp-nightly-builds/releases/latest/download/yt-dlp.exe",
}
YTDL_URL = "https://github.com/ytdl-org/ytdl-nightly/releases/latest/download/youtube-dl.exe"
FFMPEG_API = "https://api.github.com/repos/yt-dlp/FFmpeg-Builds/releases/tags/latest"
FFMPEG_ASSET = "ffmpeg-master-latest-win64-gpl.zip"


def _get_json(url, timeout=30):
    req = urllib.request.Request(url, headers={**UA, "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def download(url, dest, progress=None, label=""):
    """Download url to dest (atomic). progress(label, done_bytes, total_bytes)."""
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    tmp = dest + ".part"
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while True:
            chunk = r.read(256 * 1024)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            if progress:
                progress(label, done, total)
    os.replace(tmp, dest)
    return dest


def version_tuple(v):
    out = []
    for p in v.lstrip("vV").replace("-", ".").split("."):
        out.append(int(p) if p.isdigit() else 0)
    return tuple(out)


# ------------------------------------------------------------------ tools
def ensure_ytdlp(settings, log, progress):
    exe = os.path.join(paths.BIN, paths.exe("yt-dlp"))
    channel = settings.get("channel", "stable")
    if not paths.IS_WIN:
        if not tool_path("yt-dlp"):
            log("yt-dlp not found (install it with pip on this system).")
        return
    if not os.path.isfile(exe):
        log("Downloading yt-dlp…")
        download(YTDLP_URLS.get(channel, YTDLP_URLS["stable"]), exe, progress, "yt-dlp")
        log("✔️ yt-dlp installed.")
        return
    if not settings.get("update_tools", True):
        return
    log("Checking yt-dlp for updates…")
    p = subprocess.run([exe, "--update-to", channel], capture_output=True, timeout=300,
                       env=child_env(), creationflags=NO_WINDOW)
    out = (p.stdout + p.stderr).decode("utf-8", "replace").strip()
    for line in out.splitlines()[-3:]:
        log("yt-dlp: " + line)


def ensure_ffmpeg(settings, log, progress, force=False):
    ff = os.path.join(paths.BIN, paths.exe("ffmpeg"))
    if not paths.IS_WIN:
        if not shutil.which("ffmpeg"):
            log("ffmpeg not found on this system.")
        return False
    missing = not os.path.isfile(ff)
    due = time.time() - settings.get("ffmpeg_checked", 0) > settings.get("ffmpeg_days", 30) * 86400
    if not (missing or force or (due and settings.get("update_tools", True))):
        return False
    try:
        rel = _get_json(FFMPEG_API)
        asset = next(a for a in rel.get("assets", []) if a["name"] == FFMPEG_ASSET)
    except Exception as e:  # noqa: BLE001
        log(f"❌ Could not check ffmpeg ({e}).")
        return False
    settings["ffmpeg_checked"] = time.time()
    stamp = asset.get("updated_at", "")
    if not missing and not force and stamp == settings.get("ffmpeg_stamp"):
        log("ffmpeg is up to date.")
        return True
    log("Downloading ffmpeg (about 150 MB, one time)…" if missing else "Updating ffmpeg…")
    tmpdir = tempfile.mkdtemp(prefix="ytdlvr-ff-")
    try:
        z = download(asset["browser_download_url"], os.path.join(tmpdir, FFMPEG_ASSET), progress, "ffmpeg")
        with zipfile.ZipFile(z) as zf:
            for name in zf.namelist():
                base = os.path.basename(name)
                if base in ("ffmpeg.exe", "ffprobe.exe"):
                    target = os.path.join(paths.BIN, base)
                    with zf.open(name) as src, open(target + ".new", "wb") as dst:
                        shutil.copyfileobj(src, dst)
                    os.replace(target + ".new", target)
        settings["ffmpeg_stamp"] = stamp
        log("✔️ ffmpeg ready.")
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    return True


def ensure_youtube_dl(settings, log, progress, force=False):
    if not paths.IS_WIN:
        return
    exe = os.path.join(paths.BIN, "youtube-dl.exe")
    due = time.time() - settings.get("ytdl_checked", 0) > 7 * 86400
    if os.path.isfile(exe) and not force and not (due and settings.get("update_tools", True)):
        return
    log("Downloading youtube-dl (nightly)…")
    download(YTDL_URL, exe, progress, "youtube-dl")
    settings["ytdl_checked"] = time.time()
    log("✔️ youtube-dl ready.")


# ------------------------------------------------------------------ app
def check_app_update(settings, log):
    """Return (new_version, download_url) or None."""
    repo = (settings.get("update_repo") or "").strip().strip("/")
    if not repo or not paths.FROZEN or not settings.get("update_app", True):
        return None
    try:
        rel = _get_json(f"https://api.github.com/repos/{repo}/releases/latest")
    except Exception as e:  # noqa: BLE001
        log(f"Could not check for app updates ({e}).")
        return None
    tag = rel.get("tag_name", "")
    if version_tuple(tag) <= version_tuple(VERSION):
        log(f"yt-dl-vr {VERSION} is up to date.")
        return None
    asset = next((a for a in rel.get("assets", []) if a["name"].lower() == paths.EXE_NAME), None)
    if not asset:
        return None
    return tag.lstrip("vV"), asset["browser_download_url"]


def _ps_quote(s):
    return "'" + s.replace("'", "''") + "'"


NEW_EXE = "yt-dl-vr.new.exe"
OLD_EXE = "yt-dl-vr.old.exe"


def fresh_env():
    """Environment for starting another copy of the app as a separate program."""
    env = dict(os.environ)
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    for k in list(env):
        if k.startswith("_PYI") or k == "_MEIPASS2":
            env.pop(k, None)
    return env


def start_detached(exe):
    flags = (getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)) if paths.IS_WIN else 0
    subprocess.Popen([exe], cwd=os.path.dirname(exe), env=fresh_env(), close_fds=True, creationflags=flags)


def apply_app_update(url, progress, log):
    """Download the new exe and swap it in.

    Windows lets a running exe be renamed (not replaced), so: rename ourselves
    to yt-dl-vr.old.exe, move the new file into place, start it and quit. The
    new copy deletes the old file at its next start. If the rename is refused,
    fall back to a helper that waits for us to exit.
    Returns the exe to start after saving and quitting, or None when the
    helper will start it.
    """
    me = sys.executable
    new = os.path.join(paths.APP, NEW_EXE)
    old = os.path.join(paths.APP, OLD_EXE)
    download(url, new, progress, "yt-dl-vr")
    log("Restarting to finish the update…")
    try:
        if os.path.exists(old):
            os.remove(old)
        os.replace(me, old)
    except OSError:
        run_swap_script(new, me)
        return None
    try:
        os.replace(new, me)
    except OSError:
        os.replace(old, me)  # put ourselves back
        raise
    return me


def cleanup_after_update(log=None):
    """Remove files left by an update. Runs at start; retries while the old copy exits."""
    if not (paths.FROZEN and paths.IS_WIN):
        return
    me = os.path.normcase(os.path.abspath(sys.executable))
    for name in (OLD_EXE, NEW_EXE, NEW_EXE + ".part"):
        f = os.path.join(paths.APP, name)
        if os.path.normcase(os.path.abspath(f)) == me or not os.path.exists(f):
            continue
        for _ in range(30):
            try:
                os.remove(f)
                if log:
                    log(f"Removed leftover {name}.")
                break
            except OSError:
                time.sleep(1)


def promote_new_exe():
    """If this copy is yt-dl-vr.new.exe (an update that was not finished),
    make it the real yt-dl-vr.exe and start that instead. Returns True to quit."""
    if not (paths.FROZEN and paths.IS_WIN):
        return False
    me = os.path.abspath(sys.executable)
    if os.path.basename(me).lower() != NEW_EXE:
        return False
    target = os.path.join(os.path.dirname(me), paths.EXE_NAME)
    old = os.path.join(os.path.dirname(me), OLD_EXE)
    try:
        if os.path.exists(target):
            if os.path.exists(old):
                os.remove(old)
            os.replace(target, old)
        shutil.copy2(me, target)
    except OSError:
        return False  # keep running as we are
    start_detached(target)
    return True


def run_swap_script(src, dest, copy=False):
    pids = {os.getpid()}
    try:
        pids.add(os.getppid())  # PyInstaller one-file parent process
    except Exception:  # noqa: BLE001
        pass
    script = os.path.join(tempfile.gettempdir(), f"ytdlvr-swap-{os.getpid()}.ps1")
    op = "Copy-Item" if copy else "Move-Item"
    lines = ["$ErrorActionPreference = 'SilentlyContinue'"]
    for pid in pids:
        lines.append(f"Wait-Process -Id {pid} -Timeout 60")
    lines += [
        # also wait for any other copy still running from the same file
        f"Get-Process | Where-Object {{ $_.Path -eq {_ps_quote(dest)} }} | Wait-Process -Timeout 60",
        "Start-Sleep -Milliseconds 700",
        f"for ($i = 0; $i -lt 60; $i++) {{ try {{ {op} -LiteralPath {_ps_quote(src)} -Destination {_ps_quote(dest)} -Force -ErrorAction Stop; break }} catch {{ Start-Sleep -Milliseconds 1000 }} }}",
        "$env:PYINSTALLER_RESET_ENVIRONMENT = '1'",
        f"Start-Process -FilePath {_ps_quote(dest)} -WorkingDirectory {_ps_quote(os.path.dirname(dest))}",
        "Remove-Item -LiteralPath $MyInvocation.MyCommand.Path",
    ]
    with open(script, "w", encoding="utf-8-sig") as f:
        f.write("\r\n".join(lines))
    subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden",
                      "-File", script], creationflags=NO_WINDOW | getattr(subprocess, "DETACHED_PROCESS", 0))


def make_shortcut(link_path, target, icon=None):
    """Create a Windows shortcut. Returns True if the .lnk file exists afterwards.

    The script goes into a UTF-8 file (not the command line), so paths with
    accents (ç, ã, í …) survive.
    """
    lines = [
        "$ErrorActionPreference = 'Stop'",
        f"$s = (New-Object -ComObject WScript.Shell).CreateShortcut({_ps_quote(link_path)})",
        f"$s.TargetPath = {_ps_quote(target)}",
        f"$s.WorkingDirectory = {_ps_quote(os.path.dirname(target))}",
        f"$s.IconLocation = {_ps_quote((icon or target) + ',0')}",
        "$s.Save()",
    ]
    script = os.path.join(tempfile.gettempdir(), f"ytdlvr-lnk-{os.getpid()}.ps1")
    try:
        os.makedirs(os.path.dirname(link_path), exist_ok=True)
        with open(script, "w", encoding="utf-8-sig") as f:
            f.write("\r\n".join(lines))
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script],
                       capture_output=True, timeout=60, creationflags=NO_WINDOW)
    except Exception:  # noqa: BLE001
        pass
    finally:
        try:
            os.remove(script)
        except OSError:
            pass
    return os.path.isfile(link_path)


def special_folder(name):
    """Desktop or Programs (Start menu) folder, read straight from Windows.

    Uses the Windows API, not PowerShell output, so accented and OneDrive
    paths come back right.
    """
    csidl = {"Desktop": 0x0010, "Programs": 0x0002}.get(name, 0x0010)
    if paths.IS_WIN:
        try:
            import ctypes
            buf = ctypes.create_unicode_buffer(32768)
            if ctypes.windll.shell32.SHGetFolderPathW(None, csidl, None, 0, buf) == 0 and buf.value:
                return buf.value
        except Exception:  # noqa: BLE001
            pass
    if name == "Programs":
        return os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"),
                            "Microsoft", "Windows", "Start Menu", "Programs")
    return os.path.join(os.path.expanduser("~"), "Desktop")


def notify(title, message):
    if not paths.IS_WIN:
        return
    ps = (
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null;"
        "$t=[Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02);"
        "$x=$t.GetElementsByTagName('text');"
        f"$x.Item(0).AppendChild($t.CreateTextNode({_ps_quote(title)}))|Out-Null;"
        f"$x.Item(1).AppendChild($t.CreateTextNode({_ps_quote(message)}))|Out-Null;"
        "$n=[Windows.UI.Notifications.ToastNotification]::new($t);"
        "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("
        "'{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe').Show($n)"
    )
    try:
        subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
                         creationflags=NO_WINDOW)
    except Exception:  # noqa: BLE001
        pass
