"""
配置管理 — 线程安全的单一配置源。
"""
import asyncio
import json
import os

from astrbot.api import logger
from astrbot.core.utils.astrbot_path import get_astrbot_config_path

DEFAULT_CONFIG = {
    "enable_auto_parse": True,
    "show_cover": True,
    "max_parse_count": 3,
    "timeout": 10,
    "cookie": "",
    "group_mode": "all",
    "group_configs": {},
    "is_reply": True,
    "enable_bv_dedup": True,
    "bv_dedup_timeout": 60,
}
ASTRBOT_CONFIG_PATH = os.path.join(
    get_astrbot_config_path(), "astrbot_plugin_bilibili_parser_config.json"
)


class ConfigManager:
    """插件配置的编辑与读写（asyncio.Lock 保证线程安全）。"""

    def __init__(self, config):
        self._config = config
        self._lock = asyncio.Lock()

    # ── 属性 ──────────────────────────────────────────────────

    @property
    def enable_auto_parse(self) -> bool:
        return self._config.get("enable_auto_parse", True)

    @enable_auto_parse.setter
    def enable_auto_parse(self, value: bool):
        self._config["enable_auto_parse"] = value

    @property
    def show_cover(self) -> bool:
        return self._config.get("show_cover", True)

    @show_cover.setter
    def show_cover(self, value: bool):
        self._config["show_cover"] = value

    @property
    def is_reply(self) -> bool:
        return self._config.get("is_reply", True)

    @is_reply.setter
    def is_reply(self, value: bool):
        self._config["is_reply"] = value

    @property
    def max_parse_count(self) -> int:
        return self._config.get("max_parse_count", 3)

    @max_parse_count.setter
    def max_parse_count(self, value: int):
        self._config["max_parse_count"] = value

    @property
    def timeout(self) -> int:
        return self._config.get("timeout", 10)

    @timeout.setter
    def timeout(self, value: int):
        self._config["timeout"] = value

    @property
    def cookie(self) -> str:
        return self._config.get("cookie", "")

    @cookie.setter
    def cookie(self, value: str):
        self._config["cookie"] = value

    @property
    def enable_bv_dedup(self) -> bool:
        return self._config.get("enable_bv_dedup", False)

    @enable_bv_dedup.setter
    def enable_bv_dedup(self, value: bool):
        self._config["enable_bv_dedup"] = value

    @property
    def bv_dedup_timeout(self) -> int:
        return self._config.get("bv_dedup_timeout", 60)

    @bv_dedup_timeout.setter
    def bv_dedup_timeout(self, value: int):
        self._config["bv_dedup_timeout"] = value

    @property
    def group_mode(self) -> str:
        return self._config.get("group_mode", "all")

    @group_mode.setter
    def group_mode(self, value: str):
        self._config["group_mode"] = value

    @property
    def group_configs(self) -> dict:
        return self._config.get("group_configs", {})

    @group_configs.setter
    def group_configs(self, value: dict):
        self._config["group_configs"] = value

    # ── 序列化 ──────────────────────────────────────────────

    def to_dict(self) -> dict:
        return {
            "enable_auto_parse": self.enable_auto_parse,
            "show_cover": self.show_cover,
            "max_parse_count": self.max_parse_count,
            "is_reply": self.is_reply,
            "enable_bv_dedup": self.enable_bv_dedup,
            "bv_dedup_timeout": self.bv_dedup_timeout,
            "timeout": self.timeout,
            "cookie": self.cookie,
            "group_mode": self.group_mode,
            "group_configs": self.group_configs,
        }

    # ── 持久化 ──────────────────────────────────────────────

    async def save(self):
        """将当前配置写入磁盘。"""
        async with self._lock:
            if hasattr(self._config, "save_config"):
                self._config.save_config()
            else:
                logger.warning("[ConfigManager] save_config 不可用，配置未持久化")


class AstrPluginConfig(dict):
    """从配置文件中加载的配置，支持直接通过点号操作符访问根配置项。
    - 修改自AstrBotConfig
    - 初始化时会将传入的 default_config 与配置文件进行比对，如果配置文件中缺少配置项则会自动插入默认值并进行一次写入操作
    - 如果配置文件路径对应的文件不存在，则会自动创建并写入默认配置。
    """

    config_path: str
    default_config: dict
    ignore_default: bool = False

    def __init__(
        self,
        config_path: str = ASTRBOT_CONFIG_PATH,
        default_config: dict = DEFAULT_CONFIG,
        ignore_default: bool = True,
    ) -> None:
        super().__init__()

        # 调用父类的 __setattr__ 方法，防止保存配置时将此属性写入配置文件
        object.__setattr__(self, "config_path", config_path)
        object.__setattr__(self, "default_config", default_config)
        object.__setattr__(self, "ignore_default", ignore_default)

        if not self.check_exist():
            """不存在时载入默认配置"""
            with open(config_path, "w", encoding="utf-8-sig") as f:
                json.dump(default_config, f, indent=4, ensure_ascii=False)
                object.__setattr__(self, "first_deploy", True)  # 标记第一次部署

        with open(config_path, encoding="utf-8-sig") as f:
            conf_str = f.read()
            # Handle UTF-8 BOM if present
            if conf_str.startswith("﻿"):
                conf_str = conf_str[1:]
            conf = json.loads(conf_str)
        # 检查配置完整性，并插入
        has_new = self.check_config_integrity(default_config, conf)
        self.update(conf)
        if has_new:
            self.save_config()

        self.update(conf)

    def check_config_integrity(self, refer_conf: dict, conf: dict, path=""):
        """检查配置完整性，如果有新的配置项或顺序不一致则返回 True"""
        has_new = False

        # 创建一个新的有序字典以保持参考配置的顺序
        new_conf = {}

        # 先按照参考配置的顺序添加配置项
        for key, value in refer_conf.items():
            if key not in conf:
                # 配置项不存在，插入默认值
                path_ = path + "." + key if path else key
                logger.info("Config key missing; added default.")
                new_conf[key] = value
                has_new = True
            elif conf[key] is None:
                # 配置项为 None，使用默认值
                new_conf[key] = value
                has_new = True
            elif isinstance(value, dict):
                # 递归检查子配置项
                if not isinstance(conf[key], dict):
                    # 类型不匹配，使用默认值
                    new_conf[key] = value
                    has_new = True
                elif not value:
                    # 默认配置为空值，则继承已有配置
                    new_conf[key] = conf[key]
                    has_new = True
                else:
                    # 递归检查并同步顺序
                    child_has_new = self.check_config_integrity(
                        value,
                        conf[key],
                        path + "." + key if path else key,
                    )
                    new_conf[key] = conf[key]
                    has_new |= child_has_new
            else:
                # 直接使用现有配置
                new_conf[key] = conf[key]

        # 检查是否存在参考配置中没有的配置项
        for key in list(conf.keys()):
            if key not in refer_conf:
                path_ = path + "." + key if path else key
                logger.info("Config key removed: %s", path_)
                has_new = True

        # 顺序不一致也算作变更
        if list(conf.keys()) != list(new_conf.keys()):
            if path:
                logger.info("Config key order fixed: %s", path)
            else:
                logger.info("Config key order fixed")
            has_new = True

        # 更新原始配置
        conf.clear()
        conf.update(new_conf)

        return has_new

    def save_config(self, replace_config: dict | None = None) -> None:
        """将配置写入文件

        如果传入 replace_config，则将配置替换为 replace_config
        """
        if replace_config:
            self.update(replace_config)
        with open(self.config_path, "w", encoding="utf-8-sig") as f:
            json.dump(self, f, indent=2, ensure_ascii=False)

    def __getattr__(self, item):
        try:
            return self[item]
        except KeyError:
            return None

    def __delattr__(self, key) -> None:
        try:
            del self[key]
            self.save_config()
        except KeyError:
            raise AttributeError(f"没有找到 Key: '{key}'")

    def __setattr__(self, key, value) -> None:
        self[key] = value

    def check_exist(self) -> bool:
        if not self.config_path:  # 加判空
            return False
        return os.path.exists(self.config_path)
