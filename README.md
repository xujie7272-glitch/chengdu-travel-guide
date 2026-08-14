# 成都旅游攻略 · Flask 仪表盘

仿 [home.xia0ming.top:8000](http://home.xia0ming.top:8000/)（武汉两江水位仪表盘）的暗色玻璃拟态风格，做一个成都旅游攻略站点：
打卡地图、景点清单、打卡统计、出行指数、天气预报、本地 AI 助手。

## 项目规范（Python 项目统一约定）

- **Python 项目一律使用 uv 管理**：`uv add <包>` 添加依赖、`uv run <脚本>` 运行脚本，不使用 pip/venv。
- 前端依赖（Leaflet / ECharts）本地化在 `static/vendor/`，不依赖外网 CDN 也能跑。
- 前端设计规范来源：**emilkowalski/skills** 三个技能
  - `emil-design-eng` —— 动效 token、入场动画、只动 transform/opacity、≤300ms
  - `apple-design` —— 毛玻璃吸顶、层次阴影、大标题负字距
  - `pick-ui-library` —— 用成熟库不造轮子：Leaflet(地图) + ECharts(图表) + CARTO dark 瓦片 + Open-Meteo(天气)

## 功能

| 区块 | 说明 |
|---|---|
| 🐼 头部 | 玻璃拟态吸顶 + 实时时钟 |
| 打卡点筛选 | 分类 chips（全部/文化/景区/网红/…）带数量，一键过滤 |
| 打卡地图 | Leaflet 暗色地图（CARTO dark 瓦片），已打卡为金色星标，点击标记打卡 |
| 打卡清单 | 景点卡片（名称/分类/区/简介/评分），打卡/取消/删除 |
| 统计图表 | ECharts：打卡进度环、分类分布柱、近 7 日打卡趋势 |
| 出行指数 | 仿参考站「钓鱼指数」：降雨/气温/天气/时段加权环形评分 |
| 天气预报 | Open-Meteo 16 天卡片 + 24h 逐时，点击日期卡片查看当日逐时详情 |
| AI 助手 | 本地规则引擎，零 API key：推荐/美食/路线/雨天策略/打卡进度 |

## 技术栈

- 后端：Flask 3 + SQLite（标准库 sqlite3，无 ORM）
- 前端：原生 JS + Leaflet 1.9 + ECharts 5（本地 vendor）
- 数据：高德开放平台 POI（可选）· Open-Meteo 天气（免费无 key）

## 快速开始

```bash
# 1) 初始化（uv 自动建 .venv，安装 pyproject.toml 里的依赖）
uv sync

# 2) 导入景点数据（未配置 key 时用内置 27 个精选景点）
uv run seed_amap.py

# 3) 启动
uv run python app.py          # 打开 http://127.0.0.1:8001

# 4) 测试
uv run pytest
```

### 扩充景点（高德 POI）

1. 到 [高德开放平台](https://console.amap.com/) 注册 → 创建应用 → 申请 **Web 服务 key**（免费）
2. `cp .env.example .env`，填入 `AMAP_KEY=你的key`
3. 重新拉取并导入（会合并精选 + 高德数据，按 id 去重）：

```bash
uv run seed_amap.py --force
```

> `--force` 会清空现有景点（保留打卡记录表结构，重建数据）。拉取量：每个分类最多 8 页 × 25 条。

### 常用 uv 命令

```bash
uv add flask requests          # 添加运行时依赖
uv add --dev pytest            # 添加开发依赖
uv run python -m py_compile app.py   # 语法检查
uv run pytest -q               # 跑测试
uv run seed_amap.py --force    # 重灌景点数据
```

## 部署（生产）

与参考站同款服务器（Linux + gunicorn），建议新端口 `8001`：

```bash
# 依赖已由 uv 管理，服务器上安装 uv 后：
uv sync --no-dev
uv run gunicorn -w 2 -b 0.0.0.0:8001 app:app
```

systemd 示例（`/etc/systemd/system/chengdu.service`）：

```ini
[Unit]
Description=Chengdu Travel Guide
After=network.target

[Service]
WorkingDirectory=/path/to/chengdu
ExecStart=/path/to/chengdu/.venv/bin/gunicorn -w 2 -b 0.0.0.0:8001 app:app
Restart=always

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload && sudo systemctl enable --now chengdu
```

> 生产环境 `FLASK_DEBUG=0`（默认即 0）。

## API 一览

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/` | 页面 |
| GET | `/api/spots?category=&q=` | 景点列表（含打卡状态） |
| POST | `/api/spots` | 新增景点 |
| PATCH | `/api/spots/<id>` | 更新景点 |
| PATCH | `/api/spots/<id>/checkin` | 打卡/取消打卡 |
| DELETE | `/api/spots/<id>` | 删除景点 |
| GET | `/api/stats` | 打卡进度/分类分布/近7日趋势 |
| GET | `/api/weather` | Open-Meteo 成都预报（缓存 30 分钟） |
| GET | `/api/travel-index` | 出行指数 |
| POST | `/api/chat` | 本地规则引擎问答 `{"message": "..."}` |

## 目录结构

```
app.py               # Flask 入口：页面 + API
config.py            # 配置（.env 读取）
database.py          # SQLite：景点/打卡日志/统计
seed_amap.py         # 数据种子：高德 POI + 内置精选
knowledge.py         # 本地规则引擎知识库
templates/index.html # 单页仪表盘
static/css/style.css # 设计 token（emil-design-eng / apple-design）
static/js/app.js     # 渲染/地图/图表/打卡/聊天
static/vendor/       # leaflet + echarts（本地化）
data/                # spots.json 种子 + chengdu.db（运行时生成）
tests/               # 路由冒烟测试
```

## 数据说明

- **打卡记录**：存本地 SQLite（单用户个人站，无登录）。
- **天气**：Open-Meteo 免费 API，每小时整点更新，服务端缓存 30 分钟，失败优雅降级。
- **地图**：© OpenStreetMap / © CARTO dark 瓦片（免费，需保留署名）。
