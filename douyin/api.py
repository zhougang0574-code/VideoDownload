import json
import re

import requests

USER_AGENT = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 13_2_3 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/13.0.3 Mobile/15E148 Safari/604.1"
)

SHARE_PAGE_URL = "https://www.iesdouyin.com/share/video/{aweme_id}/"
PLAY_URL = "https://aweme.snssdk.com/aweme/v1/play/"

COMMON_HEADERS = {
    "User-Agent": USER_AGENT,
    "Referer": "https://www.douyin.com/",
}

AWEME_ID_RE = re.compile(r"/video/(\d+)")
ROUTER_DATA_RE = re.compile(r"window\._ROUTER_DATA\s*=\s*(\{.*?\})\s*</script>", re.S)
URL_RE = re.compile(r"https?://[^\s]+")
BARE_URL_RE = re.compile(r"(?:v|www)\.douyin\.com/[^\s]+")
BARE_ID_RE = re.compile(r"(?<!\d)(\d{19})(?!\d)")

QUALITY_RATIOS = ["1080p", "720p", "540p"]

TRAILING_CHARS = "，,。.、！!？?；;：:'\"）)】]》>\u3000"


def _find_url(text):
    """Pull the first usable url out of a raw douyin share message.

    The app's '复制链接' produces a blob like
    '8.79 ygB:/ 02/14 ... 文案 https://v.douyin.com/xxxx/ 复制此链接，打开Dou音搜索...',
    so the url is buried in the middle instead of being the whole input.
    """
    match = URL_RE.search(text)
    if match:
        return match.group(0).rstrip(TRAILING_CHARS)

    match = BARE_URL_RE.search(text)
    if match:
        return "https://" + match.group(0).rstrip(TRAILING_CHARS)

    return None


def extract_aweme_id(text):
    """Accept a short link, a full share link, a bare aweme id, or a whole
    share message copied from the app."""
    text = text.strip()
    if text.isdigit():
        return text

    match = AWEME_ID_RE.search(text)
    if match:
        return match.group(1)

    url = _find_url(text)
    if url:
        try:
            resp = requests.get(url, headers=COMMON_HEADERS, timeout=10, allow_redirects=True)
            match = AWEME_ID_RE.search(resp.url) or AWEME_ID_RE.search(resp.text)
            if match:
                return match.group(1)
        except requests.RequestException:
            pass

    match = BARE_ID_RE.search(text)
    if match:
        return match.group(1)

    return None


def _load_router_data(aweme_id):
    resp = requests.get(SHARE_PAGE_URL.format(aweme_id=aweme_id), headers=COMMON_HEADERS, timeout=15)
    resp.raise_for_status()

    match = ROUTER_DATA_RE.search(resp.text)
    if not match:
        raise RuntimeError("没有从分享页里解析出视频数据，可能是链接失效或该内容需要登录。")

    try:
        data = json.loads(match.group(1))
    except json.JSONDecodeError as e:
        raise RuntimeError(f"分享页数据结构解析失败：{e}")

    loader_data = data.get("loaderData") or {}
    for key, page in loader_data.items():
        if not isinstance(page, dict):
            continue
        info = page.get("videoInfoRes")
        if not info:
            continue
        items = info.get("item_list") or []
        if items:
            return items[0]

    raise RuntimeError("分享页里没有找到视频条目，可能是图文/合集等暂不支持的类型。")


def get_video_info(aweme_id):
    item = _load_router_data(aweme_id)

    video = item.get("video") or {}
    play_addr = video.get("play_addr") or {}
    video_id = play_addr.get("uri")
    if not video_id:
        if item.get("images"):
            raise RuntimeError("这是一个图文作品，本工具只支持下载视频。")
        raise RuntimeError("没有从视频信息里拿到播放标识，无法下载。")

    author = (item.get("author") or {}).get("nickname") or ""
    duration_ms = video.get("duration") or 0

    return {
        "aweme_id": item.get("aweme_id") or aweme_id,
        "title": item.get("desc") or f"douyin_{aweme_id}",
        "author": author,
        "video_id": video_id,
        "duration": duration_ms / 1000 if duration_ms else 0,
        "width": video.get("width"),
        "height": video.get("height"),
    }


def get_play_url(video_id, ratio="1080p"):
    """Build a watermark-free play url. Douyin redirects this to a CDN link
    that honours Range requests, so it can be downloaded (and resumed) directly."""
    return f"{PLAY_URL}?video_id={video_id}&ratio={ratio}&line=0"


def probe_size(url):
    """Return the final content length after following the CDN redirect."""
    resp = requests.get(url, headers=COMMON_HEADERS, stream=True, timeout=15, allow_redirects=True)
    try:
        if resp.status_code != 200:
            return 0
        return int(resp.headers.get("content-length", 0) or 0)
    finally:
        resp.close()