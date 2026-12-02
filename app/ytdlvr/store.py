"""Saved settings, presets, queue, history and watched lists (JSON files in data/)."""
import copy
import json
import os

from . import REPO, paths

DEFAULT_OPTIONS = {
    "mode": "video",            # video | audio | metadata | thumbs
    "quality": "best",          # best | 4320 | 2160 | 1440 | 1080 | 720 | 480 | 360 | worst
    "container": "mp4",         # mp4 | mkv | webm | any
    "vcodec": "any",            # any | h264 | vp9 | av1
    "audio_format": "mp3",      # mp3 | aac | m4a | opus | flac | wav | vorbis | best
    "audio_quality": "0",       # 0 (best) .. 10, or e.g. 192K
    "subs": False,
    "auto_subs": False,
    "sub_langs": "en",
    "embed_subs": False,
    "write_thumb": False,
    "embed_thumb": True,
    "thumb_jpg": True,
    "embed_meta": True,
    "write_desc": False,
    "write_info": False,
    "keep_av": False,           # keep the separate video and audio files too
    "sponsorblock": "off",      # off | remove | mark
    "sb_cats": "sponsor,selfpromo,interaction",
    "group_folder": "auto",     # auto | always | never
    "playlist_folder": True,
    "template": "%(title)s.%(ext)s",
    "extra_args": "",
}


def _default_download_dir():
    preferred = r"G:\Vitor\Documentos\Desktops\yt-dl-vr"
    if paths.IS_WIN and os.path.isdir("G:\\"):
        return preferred
    return os.path.join(os.path.expanduser("~"), "Downloads", "yt-dl-vr")


DEFAULT_SETTINGS = {
    "download_dir": _default_download_dir(),
    "engine": "yt-dlp",          # yt-dlp | youtube-dl
    "channel": "stable",         # stable | nightly (yt-dlp)
    "update_app": True,
    "update_tools": True,
    "ffmpeg_days": 30,
    "ffmpeg_checked": 0,
    "ffmpeg_stamp": "",
    "ytdl_checked": 0,
    "auto_resume": True,
    "parallel": 1,
    "clipboard_watch": False,
    "notify": True,
    "check_watched": True,
    "cookies_browser": "none",
    "proxy": "",
    "rate_limit": "",
    "fragments": 4,
    "retries": 10,
    "use_archive": True,
    "update_repo": REPO,
    "geometry": "1100x760",
    "preset": "",
    "options": copy.deepcopy(DEFAULT_OPTIONS),
}


def _preset(**kw):
    o = copy.deepcopy(DEFAULT_OPTIONS)
    o.update(kw)
    return o


BUILTIN_PRESETS = {
    "Best video (MP4)": _preset(mode="video", container="mp4"),
    "Best video 4K/8K (MKV)": _preset(mode="video", container="mkv", quality="best"),
    "1080p MP4": _preset(mode="video", container="mp4", quality="1080"),
    "Audio MP3 (best)": _preset(mode="audio", audio_format="mp3", audio_quality="0"),
    "Audio + data": _preset(
        mode="audio", audio_format="mp3", audio_quality="0", write_thumb=True,
        thumb_jpg=True, embed_thumb=True, embed_meta=True, write_desc=True,
        template="%(upload_date)s - %(title)s.%(ext)s"),
    "Video + subtitles + data": _preset(
        mode="video", container="mkv", subs=True, auto_subs=True, embed_subs=True,
        write_thumb=True, write_desc=True, write_info=True),
    "Metadata only": _preset(
        mode="metadata", write_info=True, write_desc=True, write_thumb=True, subs=True,
        sub_langs="all", group_folder="never",
        template="%(channel)s/%(upload_date)s - %(title)s [%(id)s].%(ext)s"),
    "Thumbnails only": _preset(mode="thumbs", template="%(title)s(%(id)s).%(ext)s",
                               group_folder="never"),
}


def load_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return copy.deepcopy(default)


def save_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def load_settings():
    s = copy.deepcopy(DEFAULT_SETTINGS)
    s.update(load_json(paths.SETTINGS_FILE, {}))
    opts = copy.deepcopy(DEFAULT_OPTIONS)
    opts.update(s.get("options") or {})
    s["options"] = opts
    if not s.get("update_repo"):
        s["update_repo"] = REPO
    return s


def load_presets():
    p = load_json(paths.PRESETS_FILE, {})
    if not p.get("_builtins_added"):
        for k, v in BUILTIN_PRESETS.items():
            p.setdefault(k, v)
        p["_builtins_added"] = True
        save_json(paths.PRESETS_FILE, p)
    for k, v in list(p.items()):
        if k.startswith("_"):
            continue
        o = copy.deepcopy(DEFAULT_OPTIONS)
        o.update(v)
        p[k] = o
    return p


def preset_names(presets):
    return [k for k in presets if not k.startswith("_")]
