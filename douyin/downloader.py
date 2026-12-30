import os
import re
import subprocess
import time

import imageio_ffmpeg
import requests

from .api import COMMON_HEADERS, QUALITY_RATIOS, get_play_url, probe_size

DOWNLOADS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "douyin_downloads")

ILLEGAL_CHARS_RE = re.compile(r'[\\/:*?"<>|]')
RESOLUTION_RE = re.compile(r",\s(\d{2,5})x(\d{2,5})")
MAX_ATTEMPTS = 6
CHUNK_SIZE = 1024 * 1024


def sanitize_filename(name):
    name = ILLEGAL_CHARS_RE.sub("_", name).strip()
    name = re.sub(r"\s+", " ", name)
    return name[:120].strip()


def pick_play_url(video_id):
    """Try the quality ratios from high to low and return the first one that
    actually serves bytes. Douyin silently rejects unsupported ratios."""
    for ratio in QUALITY_RATIOS:
        url = get_play_url(video_id, ratio)
        size = probe_size(url)
        if size:
            return url, ratio, size
    raise RuntimeError("所有清晰度的播放地址都拿不到内容，视频可能已删除或需要登录。")


def _download_once(url, dest_path, expected_size=0, on_progress=None):
    """Download (or resume) the file. Returns True when the file is complete."""
    downloaded = os.path.getsize(dest_path) if os.path.exists(dest_path) else 0

    if expected_size and downloaded >= expected_size:
        if downloaded == expected_size:
            return True
        # 同名文件比目标还大，多半是上一次残留或另一个同名视频，丢掉重下。
        os.remove(dest_path)
        downloaded = 0

    headers = dict(COMMON_HEADERS)
    if downloaded:
        headers["Range"] = f"bytes={downloaded}-"

    resp = requests.get(url, headers=headers, stream=True, timeout=30, allow_redirects=True)
    if resp.status_code == 416:
        resp.close()
        return True
    resp.raise_for_status()

    if downloaded and resp.status_code != 206:
        downloaded = 0

    total = int(resp.headers.get("content-length", 0) or 0) + downloaded
    mode = "ab" if downloaded else "wb"

    with open(dest_path, mode) as f:
        for chunk in resp.iter_content(chunk_size=CHUNK_SIZE):
            if not chunk:
                continue
            f.write(chunk)
            downloaded += len(chunk)
            if total and on_progress:
                on_progress(min(downloaded / total * 100, 100.0))

    resp.close()
    return total > 0 and downloaded >= total


def probe_resolution(path):
    """Read the real resolution out of the downloaded file. Douyin silently
    falls back to a lower ratio for unsupported ones, so the requested ratio
    can't be trusted as a label."""
    try:
        proc = subprocess.run(
            [imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-i", path],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
    except Exception:
        return None

    match = RESOLUTION_RE.search(proc.stderr or "")
    if not match:
        return None
    return f"{match.group(1)}x{match.group(2)}"


def download_video(title, video_id, on_stage=None):
    """on_stage(stage, percent) is called as 'downloading' -> 'done'.
    Returns (output_path, quality_label, size_bytes)."""
    os.makedirs(DOWNLOADS_DIR, exist_ok=True)

    def emit(stage, percent):
        if on_stage:
            on_stage(stage, percent)

    url, ratio, size = pick_play_url(video_id)
    safe_title = sanitize_filename(title) or f"douyin_{video_id}"
    out_path = os.path.join(DOWNLOADS_DIR, f"{safe_title}.mp4")

    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            if _download_once(url, out_path, size, lambda p: emit("downloading", p)):
                break
        except requests.RequestException as e:
            if attempt == MAX_ATTEMPTS:
                raise RuntimeError(f"下载失败（重试 {MAX_ATTEMPTS} 次仍未完成）：{e}")
            emit("downloading", 0)
            time.sleep(min(2 * attempt, 8))

    final_size = os.path.getsize(out_path) if os.path.exists(out_path) else 0
    if size and final_size < size:
        raise RuntimeError(f"文件不完整（已下载 {final_size} / 应为 {size} 字节），请重试。")

    emit("done", 100)
    quality = probe_resolution(out_path) or ratio
    return out_path, quality, final_size