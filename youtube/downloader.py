import os

import imageio_ffmpeg
import yt_dlp

DOWNLOADS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "youtube_downloads")


def download_video(url, on_progress=None, audio_only=False):
    """Download a YouTube video with yt-dlp, merging best video+audio into mp4.
    With audio_only=True only the best audio track is fetched (as .m4a/.webm,
    later converted to mp3).
    Returns (title, output_path)."""
    os.makedirs(DOWNLOADS_DIR, exist_ok=True)

    def hook(d):
        if not on_progress or d.get("status") != "downloading":
            return
        total = d.get("total_bytes") or d.get("total_bytes_estimate")
        if total:
            on_progress(d["downloaded_bytes"] / total * 100)

    opts = {
        "format": "bestaudio/best" if audio_only else "bestvideo*+bestaudio/best",
        "outtmpl": os.path.join(DOWNLOADS_DIR, "%(title)s.%(ext)s"),
        "restrictfilenames": False,
        "ffmpeg_location": imageio_ffmpeg.get_ffmpeg_exe(),
        "progress_hooks": [hook],
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
    }
    if not audio_only:
        opts["merge_output_format"] = "mp4"
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)
        filepath = ydl.prepare_filename(info)
        if not audio_only:
            base, _ = os.path.splitext(filepath)
            merged_path = base + ".mp4"
            if os.path.exists(merged_path):
                filepath = merged_path
        return info.get("title", "video"), filepath