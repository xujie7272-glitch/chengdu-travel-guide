"""成都旅游攻略 · Flask 入口（uv run python app.py 启动）

路由：
    GET  /                         页面
    GET  /api/spots                景点列表（?category=&q=）
    POST /api/spots                新增景点
    PATCH /api/spots/<id>          更新景点
    PATCH /api/spots/<id>/checkin  打卡/取消打卡
    DELETE /api/spots/<id>         删除景点
    GET  /api/stats                打卡进度/分类分布/近7日趋势
    GET  /api/weather              成都天气预报（Open-Meteo，带缓存）
    GET  /api/travel-index         出行指数（基于天气计算）
    POST /api/chat                 本地规则引擎问答
"""
import time
from datetime import date

import requests
from flask import Flask, jsonify, render_template, request

import database
import knowledge
from config import CHENGDU_LAT, CHENGDU_LON, DEBUG, WEATHER_CACHE_TTL

app = Flask(__name__)

# 天气缓存：{ "at": ts, "data": {...} }
_weather_cache = {"at": 0, "data": None}


# ---------------- 页面 ----------------
@app.get("/")
def index():
    return render_template("index.html")


# ---------------- 景点 API ----------------
@app.get("/api/spots")
def api_spots():
    return jsonify(database.list_spots(
        category=request.args.get("category"),
        q=request.args.get("q"),
    ))


@app.post("/api/spots")
def api_add_spot():
    try:
        spot = database.add_spot(request.get_json(force=True) or {})
    except (ValueError, TypeError) as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify(spot), 201


@app.patch("/api/spots/<int:spot_id>")
def api_update_spot(spot_id):
    spot = database.update_spot(spot_id, request.get_json(force=True) or {})
    if not spot:
        return jsonify({"error": "景点不存在"}), 404
    return jsonify(spot)


@app.patch("/api/spots/<int:spot_id>/checkin")
def api_checkin(spot_id):
    spot, action = database.toggle_checkin(spot_id)
    if not spot:
        return jsonify({"error": "景点不存在"}), 404
    return jsonify({"spot": spot, "action": action})


@app.delete("/api/spots/<int:spot_id>")
def api_delete_spot(spot_id):
    ok = database.delete_spot(spot_id)
    return (jsonify({"ok": True}) if ok
            else (jsonify({"error": "景点不存在"}), 404))


@app.get("/api/stats")
def api_stats():
    return jsonify(database.stats())


# ---------------- 天气 ----------------
def _fetch_weather():
    """Open-Meteo 成都预报：当前 + 16 天逐日 + 24h 逐时。失败返回 None"""
    try:
        sess = requests.Session()
        sess.trust_env = False  # 绕过 Windows 系统代理（可能不可用）
        resp = sess.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": CHENGDU_LAT,
                "longitude": CHENGDU_LON,
                "current": "temperature_2m,weather_code,relative_humidity_2m,"
                           "precipitation_probability",
                "daily": "weather_code,temperature_2m_max,temperature_2m_min,"
                         "precipitation_probability_max",
                "hourly": "temperature_2m,weather_code,precipitation_probability",
                "timezone": "Asia/Shanghai",
                "forecast_days": 16,
            },
            timeout=10,
        )
        resp.raise_for_status()
        return resp.json()
    except Exception as exc:  # noqa: BLE001
        app.logger.warning("天气获取失败：%s", exc)
        return None


def get_weather(force=False):
    now = time.time()
    if force or now - _weather_cache["at"] > WEATHER_CACHE_TTL:
        data = _fetch_weather()
        if data:
            _weather_cache.update(at=now, data=data)
    return _weather_cache["data"]


@app.get("/api/weather")
def api_weather():
    data = get_weather()
    if not data:
        return jsonify({"error": "天气数据暂不可用，稍后重试"}), 503
    return jsonify(data)


# ---------------- 出行指数（仿参考站「钓鱼指数」） ----------------
def _compute_travel_index(weather):
    """基于天气给今日出行评分（0-100）：降雨 40 + 气温舒适 30 + 天气 20 + 时段 10"""
    if not weather:
        return None
    daily = (weather.get("daily") or {})
    idx = 0
    try:
        today = date.today().isoformat()
        dpos = daily["time"].index(today)
    except (ValueError, IndexError, KeyError):
        dpos = 0
    codes = daily.get("weather_code") or []
    code = codes[dpos] if dpos < len(codes) else 0

    # 降雨（40 分）：降水概率越高分越低
    prob = (daily.get("precipitation_probability_max") or [0])[dpos] or 0
    rain = max(0, 40 - int(prob) * 40 // 100)

    # 气温舒适度（30 分）：15-28℃ 满分
    hi = (daily.get("temperature_2m_max") or [20])[dpos]
    lo = (daily.get("temperature_2m_min") or [15])[dpos]
    avg = round((hi + lo) / 2, 1)
    comfort = round(max(0, 30 - abs(avg - 22) * 2))

    # 天气（20 分）：按 WMO 码给分
    weather_score = {0: 20, 1: 19, 2: 16, 3: 12, 45: 10, 48: 10,
                     51: 8, 53: 8, 55: 7, 61: 5, 63: 4, 65: 3,
                     80: 6, 81: 5, 82: 4, 95: 2}.get(code, 5)

    # 时段（10 分）：周末 +10
    weekday = date.today().weekday()
    time_score = 10 if weekday >= 5 else 7

    idx = int(round(rain + comfort + weather_score + time_score))
    label = ("宜出行" if idx >= 75 else "适合出行" if idx >= 60
             else "看情况" if idx >= 40 else "不建议")
    factors = [
        {"name": "降雨", "score": rain, "weight": 40},
        {"name": "气温", "score": comfort, "weight": 30},
        {"name": "天气", "score": weather_score, "weight": 20},
        {"name": "时段", "score": time_score, "weight": 10},
    ]
    return {"score": idx, "label": label, "factors": factors,
            "weather_text": knowledge.WEATHER_CODE_TEXT.get(code, "未知"),
            "rain_prob": prob, "temp_avg": avg}


@app.get("/api/travel-index")
def api_travel_index():
    index = _compute_travel_index(get_weather())
    if not index:
        return jsonify({"error": "暂不可用"}), 503
    return jsonify(index)


# ---------------- AI 助手 ----------------
@app.post("/api/chat")
def api_chat():
    payload = request.get_json(force=True) or {}
    question = (payload.get("message") or "").strip()
    reply = knowledge.answer(question, weather=get_weather())
    return jsonify({"reply": reply})


if __name__ == "__main__":
    database.init_db()
    app.run(host="0.0.0.0", port=8001, debug=DEBUG)
