import os
import subprocess

import imageio_ffmpeg


def convert_to_mp3(src_path, out_path, bitrate="192k"):
    """Transcode any audio/video file into an mp3 at out_path.
    The source file is left untouched."""
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    result = subprocess.run(
        [
            imageio_ffmpeg.get_ffmpeg_exe(),
            "-y",
            "-i", src_path,
            "-vn",
            "-c:a", "libmp3lame",
            "-b:a", bitrate,
            out_path,
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0:
        raise RuntimeError(f"转换成 MP3 失败，文件里可能没有音轨：{(result.stderr or '')[-300:]}")
    return out_path