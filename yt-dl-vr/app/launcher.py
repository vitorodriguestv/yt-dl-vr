"""Entry point for yt-dl-vr (used by PyInstaller and for running from source)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ytdlvr.main import run  # noqa: E402

if __name__ == "__main__":
    run()
