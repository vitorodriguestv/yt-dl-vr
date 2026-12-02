"""yt-dl-vr: a dark-mode Windows front end for yt-dlp."""

APP_NAME = "yt-dl-vr"

try:  # written by the GitHub build
    from ._build import VERSION, REPO  # type: ignore
except Exception:  # running from source
    VERSION = "0.0.0-dev"
    REPO = ""
