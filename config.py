"""应用配置：从 .env / 环境变量读取（Python 项目统一用 uv 管理，见 README 规范）"""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

# 高德开放平台 Web 服务 key（可选；未配置时站点用内置精选数据，配置后跑 uv run seed_amap.py 扩充）
AMAP_KEY = os.getenv("AMAP_KEY", "").strip()

# 成都中心坐标（Open-Meteo 天气预报、出行指数用）
CHENGDU_LAT = 30.5728
CHENGDU_LON = 104.0668

# 数据目录与数据库
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "chengdu.db"
SEED_JSON = DATA_DIR / "spots.json"

# 天气缓存 TTL（秒）
WEATHER_CACHE_TTL = int(os.getenv("WEATHER_CACHE_TTL", "1800"))

# 高德 POI 拉取参数：每页 25 条，每个分类最多拉 MAX_PAGES 页
AMAP_PAGE_SIZE = 25
AMAP_MAX_PAGES = 8

# 运行参数
HOST = os.getenv("HOST", "127.0.0.1")
PORT = int(os.getenv("PORT", "5000"))
DEBUG = os.getenv("FLASK_DEBUG", "0") == "1"
