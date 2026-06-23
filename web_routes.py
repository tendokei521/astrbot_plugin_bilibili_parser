"""
前端配置页的后端 API 路由。
"""
from .napcat_api import napcat


class WebAPIRegistrar:
    """注册前端配置页所需的后端 API 路由。"""

    def __init__(self, config_manager):
        self._cfg = config_manager

    def register(self, context):
        from quart import jsonify, request

        # ── GET astrbot_plugin_bilibili_parser/groups ──────────────

        async def handle_get_groups():
            """获取群列表及每个群的启用配置。"""
            if not napcat.is_ready:
                return jsonify(
                    {"ok": False, "error": "NapCat not ready", "groups": []}
                )

            resp = await napcat.get_group_list()
            if not resp:
                return jsonify(
                    {"ok": False, "error": "Failed to fetch group list", "groups": []}
                )

            if isinstance(resp, list):
                raw_groups = resp
            elif isinstance(resp, dict):
                raw_groups = resp.get("data", [])
                if not isinstance(raw_groups, list):
                    raw_groups = []
            else:
                raw_groups = []

            group_configs = self._cfg.group_configs
            groups = []
            for g in raw_groups:
                gid = str(g.get("group_id", ""))
                if not gid:
                    continue
                cfg = group_configs.get(gid, {})
                groups.append(
                    {
                        "group_id": gid,
                        "group_name": g.get("group_name", ""),
                        "member_count": g.get("member_count", 0),
                        "max_member_count": g.get("max_member_count", 0),
                        "enabled": cfg.get("enabled", True),
                        "index": cfg.get("index", len(groups)),
                    }
                )

            groups.sort(key=lambda x: x["index"])
            return jsonify(
                {"ok": True, "groups": groups, "group_mode": self._cfg.group_mode}
            )

        # ── GET astrbot_plugin_bilibili_parser/config ──────────────

        async def handle_get_config():
            """获取当前插件配置。"""
            return jsonify({"ok": True, "config": self._cfg.to_dict()})

        # ── POST astrbot_plugin_bilibili_parser/config ─────────────

        async def handle_save_config():
            """保存插件配置。"""
            try:
                data = await request.get_json()
            except Exception:
                return jsonify({"ok": False, "error": "Invalid JSON"})

            if data is None:
                return jsonify({"ok": False, "error": "Empty request body"})

            if "enable_auto_parse" in data:
                self._cfg.enable_auto_parse = bool(data["enable_auto_parse"])
            if "show_cover" in data:
                self._cfg.show_cover = bool(data["show_cover"])
            if "is_reply" in data:
                self._cfg.is_reply = bool(data["is_reply"])
            if "enable_bv_dedup" in data:
                self._cfg.enable_bv_dedup = bool(data["enable_bv_dedup"])
            if "bv_dedup_timeout" in data:
                self._cfg.bv_dedup_timeout = int(data["bv_dedup_timeout"])
            if "max_parse_count" in data:
                self._cfg.max_parse_count = int(data["max_parse_count"])
            if "timeout" in data:
                self._cfg.timeout = int(data["timeout"])
            if "cookie" in data:
                self._cfg.cookie = str(data["cookie"])
            if "group_mode" in data:
                self._cfg.group_mode = data["group_mode"]
            if "group_configs" in data:
                self._cfg.group_configs = data["group_configs"]

            await self._cfg.save()
            return jsonify({"ok": True})

        # ── 注册路由 ──────────────────────────────────────────

        context.register_web_api(
            route="astrbot_plugin_bilibili_parser/groups",
            view_handler=handle_get_groups,
            methods=["GET"],
            desc="获取群列表及解析配置",
        )
        context.register_web_api(
            route="astrbot_plugin_bilibili_parser/config",
            view_handler=handle_get_config,
            methods=["GET"],
            desc="获取插件配置",
        )
        context.register_web_api(
            route="astrbot_plugin_bilibili_parser/config",
            view_handler=handle_save_config,
            methods=["POST"],
            desc="保存插件配置",
        )
