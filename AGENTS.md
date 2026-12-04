# CS2UID 项目说明

## 项目简介
基于 gsuid_core 的 CS2 游戏机器人插件,支持多平台 Bot 适配(OneBot/QQ/微信/KOOK/Telegram/Discord 等)。

## 目录结构
- `CS2UID/csgo_info/` — 用户信息查询(查询/库存/对局记录/搜索)
- `CS2UID/csgo_info/csgo_event.py` — 赛事图片绘制(赛程/赛事日历/赛事列表/对局分析)
- `CS2UID/csgo_event.py` — 赛事 API & PIL 绘制入口
- `CS2UID/csgo_user/` — 用户登录、绑定、添加 TK/SK
- `CS2UID/csgo_help/` — 帮助图与指令注册
- `CS2UID/csgo_items/` — 道具教学(地图点位/烟雾弹/闪光弹)
- `CS2UID/csgo_download/` — 资源下载
- `CS2UID/csgo_status/` — 插件状态
- `CS2UID/utils/api/` — 平台 API(完美/5E)+ 性能优化
- `CS2UID/utils/database/` — 数据库模型(CS2Bind/CS2User)
- `tests/` — 单元测试

## 工程规范

### 包管理 / 依赖
- **强制使用 uv**(不要用 python3 / pip 直接操作)
- `pyproject.toml` 使用 PEP 621 格式,不再使用 `[tool.poetry]`
- Python 目标版本: **3.11+**(`pyproject.toml: requires-python = ">=3.11"`,与 gsuid-core 的 `>=3.11,<4.0` 对齐;依赖安装器不校验该字段,写高版本会让 3.11 用户装不上)
- **不要声明 `gsuid-core`**:PyPI 上没有这个包,声明后 `uv lock` 直接失败;核心的 `check_pyproject` 也会忽略它
- **不要锁死核心基础依赖版本**(httpx/Pillow/sqlmodel/aiofiles/qrcode 一律写裸名),否则会和 core 的依赖区间冲突
- **不要写 `[tool.uv.sources]` 指向本地路径**,别人装不上

### 代码风格 / Lint
- **强制使用 ruff**(已替代 black/isort/flake8)
- 配置在仓库根 `ruff.toml`:`line-length = 79`、`target-version = "py311"`
- 启用的规则集:`E`/`W`/`F`/`I`/`B`/`UP`/`SIM`
- pre-commit 钩子已配置 `ruff` + `ruff-format`,提交前会自动跑

### 类型注解
- 严格使用 PEP 604 (`X | Y`) / PEP 585 (`dict[str, int]`) 写法
- 所有公共 API 必须有完整签名
- 内部函数可以宽松

### 平台判断
- 用户输入文本解析平台走 `CS2UID/utils/platform.py:resolve_uid_and_platform`
- 不要在 handler 里直接 `if "5E" in text` 等手写判断
- 平台字面量使用 `"pf"` / `"5e"` / `"gf"`(不要用 `"官匹"`/`"完美"`)

### 错误码
- API 调用结果统一封装为 `Result = dict | int`,`int` 表示错误码
- 使用 `CS2UID/utils/error_reply.py:get_error` 翻译错误码为人类语言

### 日志
- 生产路径(API 响应体)走 `safe_log_response` 自动脱敏
- 日志级别:正常请求响应 → `debug`,错误 → `warning`/`error`

### 测试
- 测试统一放 `tests/`,使用 pytest + pytest-asyncio
- 新增可复用工具时,必须在 `tests/` 下加单元测试
- 命名:`tests/test_<module>.py`
- 已覆盖:`platform`、`safe_log`、`cache`、`perf`、`error_reply`、`api` 端点、`csgo_info/utils`

### 业务常量
- 对局类型映射(`天梯`/`pro`/`巅峰`/`周末`/`自定义` → tag)集中在 `CS2UID/utils/csgo_config.py:DEFAULT_MATCH_TYPES`
- 新增/调整走 `csgo_config.get_match_types()`,不要在 handler 里写死字典
- 赛事子类型映射(5=热门/4=Major/1=Blast/2=ESL/3=IEM/6=PGL...)在 `csgo_info/__init__.py:_EVENT_SUB_KEYS`

### 赛事指令
- `cs赛程` — 某日对局赛程(支持今天/昨天/明天/日期),纯数字→matchId分析图
- `cs赛事 / cs比赛` — 赛事列表(默认热门,支持 major/blast/esl/iem/pgl 等子类型)
- 后跟非关键词 → 战队名搜索,自动查近 5 天赛程并筛选
- `cs赛程 <战队> <日期>` — 查询特定日期该战队的比赛

### 赛事图片(PIL 绘制)
- `get_csgo_event_img` — 赛程卡片(按赛事分组,战队 logo/比分/状态/matchId)
- `get_csgo_eventlist_img` — 赛事列表(平铺卡片,名称/等级/🔥/时间/地点/奖金)
- `get_csgo_match_analysis_img` — 对局分析(战队 logo/比分/BO/地图评分/选手 KDA/ADR/Rating/本场数据+近期数据)
- 全部使用暗色主题 + `_load_cover_bg`(等比缩放裁剪) + `footer.png`
- 战队名称 >16 字符自动降级字体(赛程:24→18, 赛事:18→14)

### 赛事 API(utils/api/)
| 方法 | 用途 |
|------|------|
| `get_event_match_list` | 赛程对局列表 |
| `get_event_card_detail` | 赛事日历(按月) |
| `get_event_list` | 赛事列表(按 eventSubType) |
| `get_event_match_detail` | 对局详情(含地图/选手数据) |
| `get_player_analysis` | 选手分析(KAST/KPR/ADR/Rating) |
| `get_match_share` | 赛事分享信息(eventName) |
| `get_vrs_invites` | VRS 邀请列表 |

### 战队别名搜索
- `_TEAM_ALIAS`(csgo_info/__init__.py) — 各国战队英文名→中文别名词库
- `_match_team(query, team_name)` — 大小写/别名/模糊匹配
- 支持: `cs赛程 猎鹰`→Falcons, `cs赛程 绿龙`→Spirit

### 配置项
- `EventPageSize` — cs赛事指令请求数量(默认10), 通过 `GsIntConfig` 配置

### 性能
- HTTP 请求统一走 `utils/api/perf/pool.py:ConnectionPool`(HTTP/2 + keepalive)
- **HTTP/2 按可用性开启**:Core 只声明裸 `httpx`,缺 `h2` 时 `httpx.AsyncClient(http2=True)` 会直接抛 `ImportError` 导致全部 API 不可用;用 `find_spec("h2")` 探测后再决定
- 缓存使用 `utils/cache.py:cs2_cache`(内存 TTL)
- 同 key 并发请求走 `utils/api/perf/coalescer.py:RequestCoalescer`
- **合并器必须设 TTL 与 LRU 上限**:无 TTL 会把 GET 响应永久冻结成旧快照;错误码(int)不入缓存
- 图片下载走 `csgo_info/utils.py` 的共享连接池 + `Semaphore(6)`,**不要在循环里新建 `AsyncClient`**,也不要无上限 `gather`

### 网络请求
- 第三方响应**必须先判状态码**(2xx 才继续),非 2xx 只记状态码、**不要回显响应体**
- `httpx.HTTPError` 必须捕获并转成业务错误码,不要让它冒泡到 handler(用户会看到 Python 栈)
- 轮询类请求要容忍单次网络抖动(连续失败上限 3 次),不要一次抖动就中断整场流程
- **不要硬编码设备指纹 / 用户标识**:请求头里的 `device` 之类必须按进程随机生成

### 登录与凭据
- 凭据类指令必须 `area="DIRECT"`,只在私聊触发
- 扫码登录的凭据与绑定要写在**同一事务**里(`CS2User.save_login_result`),避免"登录成功但绑定丢失"
- 日志里只记指纹(`token_fingerprint`)与掩码,不要打印 JWT payload / 完整响应体

### 数据库
- 迁移 SQL 放 `utils/database/migrations.py` 的 `MIGRATIONS` 元组,由 `register_migrations()` 追加到 `exec_list`
- 不要用 `exec()` 执行 SQL 文件;列定义必须跨 SQLite/MySQL/PostgreSQL 通用(用 `VARCHAR` + 单引号默认值)
- 表模型必须写 `__table_args__ = {"extend_existing": True}`,否则热重载会报 `Table ... is already defined`
- 纯查询用 `@with_read_session`,写操作用 `@with_session`;写方法内不要做 HTTP / sleep

### 推送 / 订阅
- 定时提醒走 `gsuid_core.subscribe:gs_subscribe`,**不要遍历 `gss.active_bot` 硬推**
- `task_name` 用带前缀的业务名(如 `CS2UID比赛提醒`),订阅状态存在核心 `Subscribe` 表,不要自己维护 JSON
- 订阅类任务用 `scheduler.add_job(..., id=..., replace_existing=True)`;重排任务挂 `@on_core_start`,不要在模块导入期执行
- **job id 与删除都要带 bot_id**:框架 `delete_subscribe(single)` 只按 `task_name+uid+user_id` 过滤,不含 bot_id → 会误删别的 bot 的同名订阅;逐行删要用 `Subscribe.delete_row(id=row.id)`
- **推送失败不要删订阅**:`Subscribe.send` 返回 0 才是成功,-1 是解析不到 bot;失败要重试(间隔 + 次数上限),超限才放弃

### 资源下载
- 下载完成后**必须重建道具索引**(`csgo_items.build_directory_index`),否则新下载的道具要等 core 重启才能查
- 框架 `download_all_file` 不回传成功与否,下载后要自己校验落盘文件数再决定回什么文案
- 下载要可重入(并发锁),避免连点两次并发下载几百个文件
- "还没下载过"(目录不存在)与"下载了但目录是空的"要分开提示

## 常用命令
```bash
uv sync                  # 安装依赖
uv run pytest tests/     # 跑测试
uv run ruff check .      # lint
uv run ruff format .     # format
uv run basedpyright       # 类型检查
```
