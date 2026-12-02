# yt-dl-vr

A dark-mode Windows app for downloading video and audio. It is built on
[yt-dlp](https://github.com/yt-dlp/yt-dlp), which supports about 1,800 sites, plus any web page
with a normal video player. You can switch to the original
[youtube-dl](https://github.com/ytdl-org/youtube-dl) in Settings.

- One portable `.exe`. No installer.
- On first start it asks for a folder, then downloads yt-dlp and ffmpeg into it.
- At every start it updates itself, yt-dlp and ffmpeg.

---

## 1. Get the app (one time, about 10 minutes)

GitHub builds the `.exe` for you and hosts the updates. You don't need to install git.

1. **Create a GitHub account** at <https://github.com/signup>, if you don't have one.
2. **Create the repository**
   - Click **+** (top right) → **New repository**.
   - Name: `yt-dl-vr`. Choose **Public**. Don't tick any boxes.
   - Click **Create repository**.

   Public is needed: the app reads updates from it without a password.
3. **Upload the files**
   - Unzip `yt-dl-vr-source.zip` on your PC.
   - On the new repository page, click **uploading an existing file**.
   - Open the unzipped `yt-dl-vr` folder and select **everything inside it**:
     `.github`, `app`, `assets`, `README.md`, `build.bat`, `requirements.txt` and `.gitignore`.
   - Drag them onto the browser page. Use Chrome or Edge, which can upload folders.
   - Wait until all files are listed, then click **Commit changes**.

   Make sure the `.github` folder is included. It holds the build recipe.
4. **Let it build**
   - Open the **Actions** tab. If GitHub asks, click **I understand my workflows, go ahead and enable them**.
   - A run called **Build yt-dl-vr** starts by itself.
   - If no run starts, click **Build yt-dl-vr** → **Run workflow**.
   - Wait 3–5 minutes for the green tick.
5. **Download the exe**
   - On the repository main page, click **Releases** (right side).
   - Open the newest release and download **yt-dl-vr.exe**.

   To share the app, send people this exe or the Releases link.

> **Windows warning:** the exe isn't signed, so Windows may say "Windows protected your PC".
> Click **More info** → **Run anyway**. This happens only the first time.
> Some antivirus tools also flag self-built Python apps. Your own build from your repo is safe to allow.

---

## 2. First start

1. Double-click `yt-dl-vr.exe`.
2. Choose:
   - **App folder**: where yt-dl-vr keeps all its files.
   - **Save downloads to**: where your videos go.
   - Whether you want Desktop and Start menu shortcuts.
3. Click **Install here**. The app copies itself into that folder and restarts from there.

   You can then delete the exe you downloaded.
4. The first start downloads yt-dlp and ffmpeg (about 170 MB). After that, starts are quick.

The app folder looks like this:

```
yt-dl-vr\
  yt-dl-vr.exe
  bin\     yt-dlp.exe, ffmpeg.exe, ffprobe.exe (and youtube-dl.exe if used)
  data\    settings.json, presets.json, queue.json, history.json, watched.json,
           archive-video.txt, archive-audio.txt, logs\
```

To move the app, move the whole folder. To remove it, delete the folder and the shortcuts.

---

## 3. Basic use

### Download something quickly
1. Paste one or more links into the box on the **Download** tab.
   - Use one link per line, the **Paste** button, drag and drop, or **Import .txt**.
2. Pick a **Preset**, or set your choices on the **Options** tab.
3. Click **Add & start**.

### Choose the exact quality
1. Paste a link and click **Analyze link**. The app lists every format the site offers, up to 4K or 8K.
2. Pick a row and click **Use selected format(s)**.
   - Ctrl+click one video row and one audio row to combine them.
   - A video-only row gets the best audio added for you.
3. Click **Add to queue** or **Add & start**.

### Playlists, channels and pages with several videos
1. Click **Analyze link**. Every video is listed with a tick box.
2. Use **Select all**, **Select none** or **Invert**, or click rows to tick and untick them.
3. "One queue item per video" lets you pause or retry each video on its own.

### Options (Options tab)
| Option | What it does |
|---|---|
| What to download | Video, Audio only, Metadata only, or Thumbnails only |
| Video | Quality (best, up to 8K, or a limit), container (MP4/MKV/WebM), preferred codec |
| Audio | MP3, AAC, M4A, Opus, FLAC, WAV or Vorbis, plus quality |
| Subtitles | Download, auto-generated, languages (`en,pt` or `all`), embed in video |
| Thumbnail & metadata | Embed cover, save thumbnail, convert to JPG, embed metadata, save description and info |
| SponsorBlock | Off, remove sponsor segments, or mark them as chapters |
| Files & folders | File name pattern (with **Insert** and **Preview**), own folder per video, playlist folders |

With "Own folder per video" on **Auto**, a video gets its own folder whenever extra files are saved
(subtitles, thumbnail, description, info). Everything for that video stays together.

**Presets:** save any set of options with **Save as new…**. Built-in presets include
"Audio + data", "Metadata only" and "Thumbnails only".

### Queue tab
- **Start queue** and **Stop all**.
- For the selected items: **Pause**, **Resume**, **Retry**, **Remove**, move up or down (▲ ▼),
  **Open folder**, **Open file**, **Copy link**, **Show log**. Right-click an item for the same list.
- Stopped or interrupted downloads continue where they left off, including after a restart.

### Watched tab
1. Click **Add…** and paste a channel or playlist link.
2. yt-dl-vr checks it at each start (or click **Check all**) and lists the new videos to tick.
   - **Auto-download on/off**: new videos go straight into the queue.
   - **Use current options**: that channel will use your current Options.

### History, Log, Settings
- **History**: everything finished or failed. You can retry, open, or copy the link.
- **Log**: the full engine output.
  - **Export log…** saves it to a file you can send for help.
  - A daily log is also kept in `data\logs`.
- **Settings**: engine (yt-dlp or youtube-dl), update options, downloads at the same time, speed limit,
  proxy, browser cookies, skip already-downloaded videos (archive) and the Windows notification.

---

## 4. Problems

| Problem | Fix |
|---|---|
| "Sign in to confirm your age", or members-only videos | Settings → **Use cookies from browser** → pick the browser where you are logged in. Firefox works best; close Chrome/Edge before downloading. |
| A site stopped working | Settings → **Check for updates now**, or set the yt-dlp channel to **nightly** |
| "ffmpeg not found" / no MP3 | Settings → **Reinstall tools** |
| Video was skipped | It's in the archive (already downloaded). Use **Retry**, or Settings → **Clear archive** |
| Anything else | Log tab → **Export log…** and send the file |

Sites with DRM (Netflix, Disney+, Spotify and similar) can't be downloaded. 4K and 8K are only
available when the site offers them.

---

## 5. Updates and changes

- Every change to the files in your GitHub repository builds a new release by itself.
- Installed copies update themselves at their next start. You can turn this off in Settings.
- To change something, edit the file on GitHub (pencil icon → **Commit changes**), or ask Claude for new files and upload them the same way.

## Build on your own PC (optional)
1. Install Python from python.org.
2. Double-click `build.bat`. The exe appears in `dist\`.

A local build doesn't update itself.

---

Download only content you have the right to download, and respect each site's terms.
