"""Where everything lives. The app is portable: all files sit next to the exe."""
import os
import sys

IS_WIN = sys.platform == "win32"
FROZEN = bool(getattr(sys, "frozen", False))


def app_dir():
    if FROZEN:
        return os.path.dirname(os.path.abspath(sys.executable))
    # running from source: repo root (parent of app/)
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def resource(*parts):
    base = getattr(sys, "_MEIPASS", None) or app_dir()
    return os.path.join(base, "assets", *parts)


APP = app_dir()
BIN = os.path.join(APP, "bin")
DATA = os.path.join(APP, "data")
LOGS = os.path.join(DATA, "logs")
EXE_NAME = "yt-dl-vr.exe"

SETTINGS_FILE = os.path.join(DATA, "settings.json")
PRESETS_FILE = os.path.join(DATA, "presets.json")
QUEUE_FILE = os.path.join(DATA, "queue.json")
HISTORY_FILE = os.path.join(DATA, "history.json")
WATCHED_FILE = os.path.join(DATA, "watched.json")


def archive_file(mode):
    return os.path.join(DATA, f"archive-{mode}.txt")


def ensure_dirs():
    for d in (BIN, DATA, LOGS):
        os.makedirs(d, exist_ok=True)


def exe(name):
    return name + ".exe" if IS_WIN else name
