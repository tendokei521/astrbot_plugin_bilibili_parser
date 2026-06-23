"""
B站 API 操作 — 链接检测、短链解析、视频信息获取、消息格式化。

从旧项目 module_main.py 提取核心逻辑，适配 AstrBot API。
"""
import json
import re
import urllib.parse
from pathlib import PurePosixPath
from typing import Optional

import aiohttp
from astrbot.api import logger
from astrbot.api.message_components import Image, Plain, Json, Reply

# ═══════════════════════════════════════════════════════════════
# 常量
# ═══════════════════════════════════════════════════════════════

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/116.0.0.0 Safari/537.36 Edg/116.0.1938.69"
    ),
    "Referer": "https://www.bilibili.com/",
}

# 正则
REGEX_SHORT = re.compile(r"(?:https?://)?b23\.tv/[a-zA-Z0-9]+", re.IGNORECASE)
REGEX_VIDEO = re.compile(r"(BV[a-zA-Z0-9]{10}|av\d+)", re.IGNORECASE)
REGEX_DIRECT_LINK = re.compile(
    r"https?://(?:www\.)?bilibili\.com/video/(BV[a-zA-Z0-9]{10}|av\d+)/?[^\s]*",
    re.IGNORECASE,
)

# B站允许的域名白名单
_ALLOWED_DOMAINS = (
    "bilibili.com", "b23.tv", "bilivideo.com", "bilivideo.cn",
    "bilivideo.net", "hdslb.com", "bili2233.cn", "bili22.cn",
    "bili23.cn", "bili33.cn",
)


# ═══════════════════════════════════════════════════════════════
# 工具函数
# ═══════════════════════════════════════════════════════════════


def format_number(num: int) -> str:
    """格式化数字（万 / 亿）。"""
    if not isinstance(num, int):
        return "0"
    if num >= 100_000_000:
        return f"{round(num / 100_000_000, 1)}亿"
    if num >= 10_000:
        return f"{round(num / 10_000, 1)}万"
    return str(num)


def _is_allowed_domain(url: str) -> bool:
    """检查 URL 域名是否在 B站白名单内。"""
    try:
        parsed = urllib.parse.urlparse(url)
        host = (parsed.hostname or "").lower().rstrip(".")
        return any(host == d or host.endswith("." + d) for d in _ALLOWED_DOMAINS)
    except Exception:
        return False


def _find_qqdocurl(data: dict) -> str:
    """从已解析的 JSON dict 中查找 B站相关的 qqdocurl。"""
    meta = data.get("meta")
    if not isinstance(meta, dict):
        return ""
    for _key, val in meta.items():
        if isinstance(val, dict):
            url = val.get("qqdocurl", "") or val.get("url", "")
            if url and _is_allowed_domain(url):
                return url
    return ""


# ═══════════════════════════════════════════════════════════════
# 链接提取（从 QQ 小程序卡片 / 消息文本）
# ═══════════════════════════════════════════════════════════════


def extract_from_text(raw: list[str]) -> list:
    """从 raw_message 中提取 QQ 小程序 B站 URL。

    raw_message 可能是 dict / list / str（CQ 码或 JSON 字符串）。
    """
    if raw is None:
        return []
    bv_list = []

    for item in raw:
        for match in REGEX_DIRECT_LINK.finditer(item):
            bv_list.append(match.group(1).strip())
        for match in REGEX_VIDEO.finditer(item):
            bv_list.append(match.group(0).strip())
        for match in REGEX_SHORT.finditer(item):
            bv_list.append(match.group().strip())
    return bv_list



def extract_from_json(raw: list[dict]) -> list:
    """从 JSON 字符串中提取 B站 URL。"""
    bv_list = []
    for item in raw:
        qqdocurl = _find_qqdocurl(item)
        if qqdocurl:
            for match in REGEX_SHORT.finditer(qqdocurl):
                bv_list.append(match.group().strip())
    return bv_list


def extract_from_direct_link(raw: str) -> str:
    """从 raw_message 中提取 QQ 小程序 B站 URL。"""
    for match in REGEX_DIRECT_LINK.finditer(raw):
        return match.group(1).strip()
    return ""

# ═══════════════════════════════════════════════════════════════
# B站 API 调用
# ═══════════════════════════════════════════════════════════════

async def extract_b23(bv_list: list[str]) -> list[str]:
    """从 bv站 URL 中提取 b23.tv 短链接。"""
    b23_list = []
    bili_list = []
    for item in bv_list:
        for match in REGEX_SHORT.finditer(item):
            b23_list.append(match.group().strip())
        if not REGEX_SHORT.match(item):
            bili_list.append(item)
    for b23_url in b23_list:
        bili_list.append(extract_from_direct_link(await resolve_short_link(b23_url)))
    return bili_list


async def resolve_short_link(url: str, timeout: int = 10) -> str:
    """解析 b23.tv 短链接，返回真实 URL。"""
    if not url.startswith("http"):
        url = "https://" + url
    try:
        async with aiohttp.ClientSession(headers=HEADERS) as session:
            async with session.head(
                url, allow_redirects=True, timeout=aiohttp.ClientTimeout(total=timeout)
            ) as resp:
                return str(resp.url)
    except Exception as e:
        logger.debug(f"[BilibiliAPI] 短链解析失败: {e}")
        return url


async def get_video_info(
    vid: str, timeout: int = 10, cookie: str = ""
) -> Optional[dict]:
    """通过 B站 API 获取视频信息。"""
    vid = vid.strip()
    params = {}
    if vid.lower().startswith("bv"):
        params["bvid"] = vid
    elif vid.lower().startswith("av"):
        params["aid"] = vid[2:]
    else:
        return None

    headers = dict(HEADERS)
    if cookie:
        headers["Cookie"] = cookie

    url = "https://api.bilibili.com/x/web-interface/view"
    try:
        async with aiohttp.ClientSession(headers=headers) as session:
            async with session.get(
                url, params=params, timeout=aiohttp.ClientTimeout(total=timeout)
            ) as resp:
                data = await resp.json()
                return data["data"] if data.get("code") == 0 else None
    except Exception as e:
        logger.error(f"[BilibiliAPI] 获取视频信息失败: {e}")
        return None

# ═══════════════════════════════════════════════════════════════
# 消息格式化（构建 AstrBot 消息链）
# ═══════════════════════════════════════════════════════════════


def build_video_message(info: dict, show_cover: bool = True) -> list:
    """将 B站视频信息构建为 AstrBot 消息链（Plain + Image）。"""
    bvid = info.get("bvid", "")
    title = info.get("title", "未知标题")
    pic = info.get("pic", "")
    owner_name = info.get("owner", {}).get("name", "未知UP")
    stat = info.get("stat", {})

    desc = info.get("desc", "") or "无简介"
    desc = desc.replace("\n", " ")
    if len(desc) > 100:
        desc = desc[:100] + "..."

    segments = []
    segments.append({"type": "text", "data": {"text": f"📺 {title}\n"}})

    # 封面图
    if show_cover and pic:
        if pic.startswith("http"):
            segments.append({"type": "image", "data": {"file": pic}})
        elif pic.startswith("//"):
            segments.append({"type": "image", "data": {"file": f"https:{pic}"}})
        segments.append({"type": "text", "data": {"text": "\n"}})

    # 详细信息


    info_text = (
        f"UP主：{owner_name}\n"
        f"点赞：{format_number(stat.get('like', 0))}  |  收藏：{format_number(stat.get('favorite', 0))}\n"
        f"投币：{format_number(stat.get('coin', 0))}  |  转发：{format_number(stat.get('share', 0))}\n"
        f"播放：{format_number(stat.get('view', 0))}  |  弹幕：{format_number(stat.get('danmaku', 0))}\n"
        f"简介：{desc}\n"
        f"https://www.bilibili.com/video/{bvid}"
    )
    segments.append({"type": "text", "data": {"text": info_text}})
    return segments
