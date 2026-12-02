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


def apply_app_update(url, progress, log):
    """Download the new exe and start a helper that swaps it in after we exit."""
    me = sys.executable
    new = os.path.join(paths.APP, "yt-dl-vr.new.exe")
    download(url, new, progress, "yt-dl-vr")
    log("Restarting to finish the update…")
    run_swap_script(new, me)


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
        "Start-Sleep -Milliseconds 700",
        f"for ($i = 0; $i -lt 20; $i++) {{ try {{ {op} -LiteralPath {_ps_quote(src)} -Destination {_ps_quote(dest)} -Force -ErrorAction Stop; break }} catch {{ Start-Sleep -Milliseconds 500 }} }}",
        f"Start-Process -FilePath {_ps_quote(dest)} -WorkingDirectory {_ps_quote(os.path.dirname(dest))}",
        "Remove-Item -LiteralPath $MyInvocation.MyCommand.Path",
    ]
    with open(script, "w", encoding="utf-8-sig") as f:
        f.write("\r\n".join(lines))
    subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden",
                      "-File", script], creationflags=NO_WINDOW | getattr(subprocess, "DETACHED_PROCESS", 0))


def make_shortcut(link_path, target, icon=None):
    ps = (f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut({_ps_quote(link_path)});"
          f"$s.TargetPath={_ps_quote(target)};$s.WorkingDirectory={_ps_quote(os.path.dirname(target))};"
          f"$s.IconLocation={_ps_quote((icon or target) + ',0')};$s.Save()")
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
                   capture_output=True, creationflags=NO_WINDOW)


def special_folder(name):
    """Desktop / Programs (Start menu) folder."""
    if name == "Desktop":
        ps = "[Environment]::GetFolderPath('Desktop')"
    else:
        ps = "[Environment]::GetFolderPath('Programs')"
    try:
        p = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True,
                           timeout=30, creationflags=NO_WINDOW)
        out = p.stdout.decode(errors="replace").strip()
        if out:
            return out
    except Exception:  # noqa: BLE001
        pass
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
