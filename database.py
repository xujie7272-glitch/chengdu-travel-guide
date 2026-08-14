"""SQLite 存取：景点、打卡日志、统计"""
import sqlite3
from datetime import date, datetime, timedelta

from config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS spots (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    category    TEXT DEFAULT '景区',
    district    TEXT DEFAULT '',
    address     TEXT DEFAULT '',
    description TEXT DEFAULT '',
    rating      REAL DEFAULT 0,
    lat         REAL NOT NULL,
    lng         REAL NOT NULL,
    checked_in  INTEGER NOT NULL DEFAULT 0,
    checked_at  TEXT,
    amap_id     TEXT,
    source      TEXT DEFAULT 'curated',
    created_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS checkin_log (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    spot_id  INTEGER NOT NULL,
    action   TEXT NOT NULL,
    ts       TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_spots_category ON spots(category);
CREATE INDEX IF NOT EXISTS idx_checkin_ts ON checkin_log(ts);
"""


def get_conn():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_conn() as conn:
        conn.executescript(SCHEMA)


def _row_to_spot(row):
    d = dict(row)
    d["checked_in"] = bool(d["checked_in"])
    return d


def list_spots(category=None, q=None):
    """返回景点列表，可按分类/关键词过滤，按已打卡置顶后按评分降序"""
    sql = "SELECT * FROM spots"
    conds, args = [], []
    if category and category != "全部":
        conds.append("category = ?")
        args.append(category)
    if q:
        conds.append("(name LIKE ? OR district LIKE ? OR description LIKE ?)")
        like = f"%{q}%"
        args += [like, like, like]
    if conds:
        sql += " WHERE " + " AND ".join(conds)
    sql += " ORDER BY checked_in DESC, rating DESC, id ASC"
    with get_conn() as conn:
        rows = conn.execute(sql, args).fetchall()
    return [_row_to_spot(r) for r in rows]


def count_spots():
    with get_conn() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS total, "
            "SUM(checked_in) AS checked FROM spots"
        ).fetchone()
    return {"total": row["total"], "checked": row["checked"] or 0}


def get_spot(spot_id):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM spots WHERE id = ?", (spot_id,)).fetchone()
    return _row_to_spot(row) if row else None


def add_spot(data):
    """新增景点；返回新记录。data 必须含 name/lat/lng，其余可缺省"""
    name = (data.get("name") or "").strip()
    lat = float(data.get("lat") or 0)
    lng = float(data.get("lng") or 0)
    if not name or not (-90 <= lat <= 90) or not (-180 <= lng <= 180):
        raise ValueError("name/lat/lng 不合法")
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO spots (name, category, district, address, description,"
            " rating, lat, lng, amap_id, source, created_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (
                name,
                (data.get("category") or "景区").strip(),
                (data.get("district") or "").strip(),
                (data.get("address") or "").strip(),
                (data.get("description") or "").strip(),
                float(data.get("rating") or 0),
                lat,
                lng,
                (data.get("amap_id") or "").strip() or None,
                data.get("source") or "manual",
                datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            ),
        )
        spot_id = cur.lastrowid
    return get_spot(spot_id)


def update_spot(spot_id, data):
    """更新景点字段（名称/分类/区/坐标/简介/评分），返回更新后的记录"""
    spot = get_spot(spot_id)
    if not spot:
        return None
    fields = {}
    for key in ("name", "category", "district", "address", "description"):
        if key in data and data[key] is not None:
            fields[key] = str(data[key]).strip()
    if "rating" in data and data["rating"] is not None:
        fields["rating"] = float(data["rating"])
    if "lat" in data and data["lat"] is not None:
        fields["lat"] = float(data["lat"])
    if "lng" in data and data["lng"] is not None:
        fields["lng"] = float(data["lng"])
    if fields:
        cols = ", ".join(f"{k} = ?" for k in fields)
        with get_conn() as conn:
            conn.execute(f"UPDATE spots SET {cols} WHERE id = ?",
                         (*fields.values(), spot_id))
    return get_spot(spot_id)


def delete_spot(spot_id):
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM spots WHERE id = ?", (spot_id,))
        conn.execute("DELETE FROM checkin_log WHERE spot_id = ?", (spot_id,))
    return cur.rowcount > 0


def toggle_checkin(spot_id):
    """打卡/取消打卡；返回 (spot, action)。打卡与取消都写日志，供 7 日趋势统计"""
    spot = get_spot(spot_id)
    if not spot:
        return None, None
    new_state = not spot["checked_in"]
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with get_conn() as conn:
        conn.execute(
            "UPDATE spots SET checked_in = ?, checked_at = ? WHERE id = ?",
            (1 if new_state else 0, ts if new_state else None, spot_id),
        )
        conn.execute(
            "INSERT INTO checkin_log (spot_id, action, ts) VALUES (?,?,?)",
            (spot_id, "on" if new_state else "off", ts),
        )
    return get_spot(spot_id), ("on" if new_state else "off")


def stats():
    """打卡进度、分类分布、近 7 日打卡趋势"""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT category, COUNT(*) AS total, SUM(checked_in) AS checked"
            " FROM spots GROUP BY category ORDER BY total DESC"
        ).fetchall()
    categories = [
        {"category": r["category"], "total": r["total"], "checked": r["checked"] or 0}
        for r in rows
    ]
    total = sum(c["total"] for c in categories)
    checked = sum(c["checked"] for c in categories)

    # 近 7 日打卡（on 动作）次数
    today = date.today()
    days, trend = [], []
    with get_conn() as conn:
        for i in range(6, -1, -1):
            d = today - timedelta(days=i)
            key = d.strftime("%Y-%m-%d")
            row = conn.execute(
                "SELECT COUNT(*) AS n FROM checkin_log"
                " WHERE action = 'on' AND ts LIKE ?",
                (key + "%",),
            ).fetchone()
            days.append(d.strftime("%m-%d"))
            trend.append(row["n"])
    return {"total": total, "checked": checked, "categories": categories,
            "days": days, "trend": trend}
