"""
B站链接解析插件 — 入口。

架构:
  config.py       — 本地配置（群列表 + cookie）
  bilibili_api.py — B站 API 操作
  main_handler.py — 主处理逻辑
  web_routes.py   — 前端通信

功能: 自动检测群消息中的 B站链接，解析视频信息并回复。
"""
import os

from astrbot.api import logger
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.star import Context, Star, register
from astrbot.core.utils.astrbot_path import get_astrbot_config_path

from .config import DEFAULT_CONFIG, AstrPluginConfig, ConfigManager
from .main_handler import BilibiliHandler
from .napcat_api import napcat
from .web_routes import WebAPIRegistrar


@register(
    "astrbot_plugin_bilibili_parser",
    "TendoKei_521",
    "自动解析群消息中的B站链接，提取视频信息并回复",
    "v1.0.0",
    "https://github.com/TendoKei/astrbot_plugin_bilibili_parser",
)
class BilibiliParser(Star):
    """B站链接解析插件。"""

    def __init__(self, context: Context):
        super().__init__(context)

        #使用AstrPluginConfig加载配置项，通过context.get_config()获取已有配置项
        self._cfg = ConfigManager(AstrPluginConfig(os.path.join(get_astrbot_config_path(), "astrbot_plugin_bilibili_parser_config.json"), DEFAULT_CONFIG, True))

        # 初始化处理逻辑
        self._handler = BilibiliHandler(config_manager=self._cfg)

        # 注册 WebUI API 路由
        self._web_api = WebAPIRegistrar(
            config_manager=self._cfg
        )
        self._web_api.register(self.context) 

    # ── 生命周期 ─────────────────────────────────────────────

    async def _ensure_napcat(self):
        """调用napcat方法，加载平台实例"""
        if napcat.is_ready:
            return
        try:
            await napcat.preload_napcat(self.context)
        except Exception as e:
            logger.warning(f"[BilibiliParser] NapCat实例加载失败: {e}")

    """在每次状态刷新时尝试捕获NapCat实例"""

    @filter.on_platform_loaded()
    async def on_platform_loaded(self):
        # 插件正常加载，平台加载后
        await self._ensure_napcat()

    @filter.on_plugin_error()
    async def on_plugin_error(self):
        logger.debug(f"[BilibiliParser] 未知的插件错误，napcat:{napcat.is_ready}")

    async def initialize(self):
        # 插件加载时触发
        await self._ensure_napcat()

    async def terminate(self):
        """插件卸载时保存配置。"""
        await self._cfg.save()

    # ── 消息处理 ─────────────────────────────────────────────

    @filter.event_message_type(filter.EventMessageType.GROUP_MESSAGE)
    async def on_message(self, event: AstrMessageEvent):
        """自动检测消息中的 B站链接并解析。"""
        if not self._cfg.enable_auto_parse:
            return

        await self._handler.handle_message(event)
