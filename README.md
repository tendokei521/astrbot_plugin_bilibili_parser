# B站链接解析器

自动检测群消息中的 B站视频链接，解析视频详情并回复。

## 功能

- **链接识别** — 自动识别 `b23.tv` 短链、`bilibili.com/video/` 等格式
- **短链解析** — 自动解析 `b23.tv` 短链接还原完整 BV 号
- **QQ 卡片提取** — 从 QQ 小程序 JSON 卡片中提取 B站链接
- **视频信息** — 获取视频标题、UP 主、播放量、封面图等信息
- **群组管理** — 支持全部开启 / 部分 / 全部关闭三种群组模式
- **回复模式** — 可选是否引用原消息回复
- **Cookie 支持** — 可填写 B站 Cookie 提高 API 频率限制

## 架构

```
main.py          — 入口，注册生命周期钩子
main_handler.py  — 核心业务（文本提取 / 链接匹配 / 视频解析 / 消息构建）
bilibili_api.py  — B站 API 操作（视频信息 / 短链解析 / 链接提取）
napcat_api.py    — NapCat API 封装
config.py        — 线程安全配置读写
web_routes.py    — 前端配置页 API 路由
pages/settings/  — WebUI 配置页
```

## 配置项

### 解析设置

| 配置项 | 类型 | 默认值 | 说明 |
|--------|------|--------|------|
| `enable_auto_parse` | bool | true | 是否自动检测并解析 B站链接 |
| `show_cover` | bool | true | 是否在解析结果中附带封面图 |
| `max_parse_count` | int | 3 | 单条消息最多解析的视频数 |
| `timeout` | int | 10 | B站 API 请求超时（秒） |
| `is_reply` | bool | true | 是否引用原消息回复 |

### 高级设置

| 配置项 | 类型 | 默认值 | 说明 |
|--------|------|--------|------|
| `cookie` | str | `""` | B站 Cookie，填写后可提高 API 频率限制 |
| `group_mode` | str | `"all"` | 群组模式：`all` / `partial` / `none` |
| `group_configs` | dict | `{}` | 各群的解析配置 |

## 支持链接格式

- `https://www.bilibili.com/video/BV1xx411c7mD`
- `https://b23.tv/xxxxxx`
- `https://www.bilibili.com/video/av123456`
- QQ 小程序卡片中的 B站链接

## 依赖

- AstrBot ≥ 4.16
- aiocqhttp (NapCat / LLOneBot)

## 安装

将插件目录放入 `data/plugins/` 下，重启 AstrBot 即可。

```bash
cd data/plugins
git clone https://github.com/TendoKei/astrbot_plugin_bilibili_parser
```

## 许可证

MIT
