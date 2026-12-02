"""Entry point for yt-dl-vr (used by PyInstaller and for running from source)."""
import os
import sys
import tempfile
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def _report(exc_text):
    """Never fail silently: save the error and show it."""
    path = os.path.join(tempfile.gettempdir(), "yt-dl-vr-error.log")
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write(exc_text + "\n")
    except OSError:
        pass
    try:
        import tkinter as tk
        from tkinter import messagebox
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("yt-dl-vr", "yt-dl-vr could not start.\n\n"
                             f"{exc_text[-1500:]}\n\nDetails saved to:\n{path}")
        root.destroy()
    except Exception:  # noqa: BLE001
        pass


if __name__ == "__main__":
    try:
        from ytdlvr.main import run
        run()
    except SystemExit:
        raise
    except BaseException:  # noqa: BLE001
        _report(traceback.format_exc())
