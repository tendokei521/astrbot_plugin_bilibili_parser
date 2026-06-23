"""
B站链接解析 — 主处理逻辑。

流程:
  消息到达 → 检查群启用 → 提取文本/raw → 匹配链接
  → 解析短链 → BV 去重检查 → 获取视频信息 → 构建消息链 → 回复
"""
import time

from astrbot.api import logger
from astrbot.api.event import AstrMessageEvent
from . import bilibili_api as bapi
from .napcat_api import napcat


class BilibiliHandler:
    """处理 B站链接解析的核心类。"""

    def __init__(self, config_manager):
        self._cfg = config_manager
        self._bv_cache: dict[str, float] = {}  # bv_number -> stored_at timestamp

    # ── 主入口 ──────────────────────────────────────────────

    async def handle_message(
        self, event: AstrMessageEvent
    ):
        """解析消息中的 B站链接并生成回复。"""
        # 1. 群组权限检查
        group_id = event.get_group_id()
        if group_id and not self._check_group(str(group_id)):
            return
        message_id = event.message_obj.message_id

        bv_list = []
        # 2. 处理文本链接
        bv_list.extend(self._extract_text(event.message_obj))

        # 3. 解析json链接
        bv_list.extend(self._extract_json(event.message_obj))

        bv_list = await bapi.extract_b23(bv_list)

        # 4. 提取视频 ID（去重保序）
        video_ids = list(dict.fromkeys(bv_list))

        if not video_ids:
            return

        # 4.5 BV 去重：跳过指定时间内已解析过的 BV 号
        if self._cfg.enable_bv_dedup:
            video_ids = self._filter_bv_dedup(video_ids)
            if not video_ids:
                return

        # 限制数量
        max_count = self._cfg.max_parse_count
        is_reply = self._cfg.is_reply
        video_ids = video_ids[:max_count]

        source = f"群{group_id}" if group_id else "私聊"
        logger.info(f"[BilibiliParser] {source} 识别到 {len(video_ids)} 个视频: {video_ids}")

        # 5. 逐个查询视频信息并构建消息链
        chain = []
        if is_reply:
            chain.append({"type": "reply", "data": {"id": message_id}})
        for i, vid in enumerate(video_ids):
            try:
                info = await bapi.get_video_info(
                    vid,
                    timeout=self._cfg.timeout,
                    cookie=self._cfg.cookie,
                )
                if info:
                    if i > 0:
                        chain.append({"type": "text", "data": {"text": "\n──────────────\n"}})
                    chain.extend(bapi.build_video_message(info, self._cfg.show_cover))
            except Exception as e:
                logger.error(f"[BilibiliParser] 解析 {vid} 失败: {e}")

        if not chain:
            return
        await napcat.send_group_msg(int(event.message_obj.group.group_id), chain)  # pyright: ignore[reportOptionalMemberAccess]


    # ── 群组检查 ────────────────────────────────────────────

    def _check_group(self, group_id: str) -> bool:
        """检查群组是否允许使用。"""
        mode = self._cfg.group_mode
        group_configs = self._cfg.group_configs

        if mode == "all":
            return group_configs.get(group_id, {}).get("enabled", True)
        if mode == "none":
            return False
        # partial
        return group_configs.get(group_id, {}).get("enabled", False)

    # ── 文本收集 ────────────────────────────────────────────

    def _extract_text(self, message) -> list[str]:
        """从事件中收集所有需要检测的文本。

        1. 消息链中的纯文本段
        2. raw_message（用于检测 QQ小程序 JSON 卡片中的链接）
        """
        text_parts = []
        bv_list = []
        try:
            msg_chain = message.message
            for msg in msg_chain:
                if isinstance(msg, bapi.Plain):
                    text_parts.append(msg.text)
        except Exception:
            pass

        # 从 raw_message 提取 QQ小程序卡片中的链接
        try:
            extracted = bapi.extract_from_text(text_parts)
            if extracted:
                bv_list = extracted
        except Exception:
            pass

        return bv_list

    def _extract_json(self, message) -> list[str]:
        """从事件中收集所有需要检测的 JSON 链接。

        1. 消息链中的纯文本段
        2. raw_message（用于检测 QQ小程序 JSON 卡片中的链接）
        """
        json_parts = []
        bv_list = []
        try:
            msg_chain = message.message
            for msg in msg_chain:
                if isinstance(msg, bapi.Json):
                    json_parts.append(msg.data)
        except Exception:
            pass

        # 从 raw_message 提取 QQ小程序 JSON 卡片中的链接
        try:
            extracted = bapi.extract_from_json(json_parts)
            if extracted:
                bv_list = extracted
        except Exception:
            pass

        return bv_list

    # ── BV 去重 ──────────────────────────────────────────────

    def _filter_bv_dedup(self, video_ids: list[str]) -> list[str]:
        """过滤掉在超时时间内已解析过的 BV 号。

        未过期的 BV 记录会被保留在缓存中，过期的会被清除。
        每个 BV 号在超时时间内只允许解析一次（用于防止多 bot 重复解析）。
        """
        now = time.time()
        timeout = self._cfg.bv_dedup_timeout
        fresh_ids = []

        for vid in video_ids:
            last = self._bv_cache.get(vid)
            if last is not None and (now - last) < timeout:
                logger.info(f"[BilibiliParser] BV {vid} 在 {timeout}s 内已解析，跳过")
                continue
            self._bv_cache[vid] = now
            fresh_ids.append(vid)

        # 清理全局过期缓存
        stale = [k for k, v in self._bv_cache.items() if (now - v) >= timeout]
        for k in stale:
            del self._bv_cache[k]

        return fresh_ids

