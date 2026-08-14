"""路由冒烟测试：uv run pytest"""
import tempfile
from pathlib import Path

import pytest

# 使用临时数据库，避免污染本地数据
import config
import database

_tmp = tempfile.mkdtemp(prefix="chengdu_test_")
config.DB_PATH = Path(_tmp) / "test.db"
database.DB_PATH = config.DB_PATH

import app as app_module  # noqa: E402

@pytest.fixture()
def client():
    # 每个用例重置数据库，避免跨用例累计
    with database.get_conn() as conn:
        conn.execute("DROP TABLE IF EXISTS spots")
        conn.execute("DROP TABLE IF EXISTS checkin_log")
    database.init_db()
    database.add_spot({
        "name": "测试景点A", "category": "文化", "district": "青羊区",
        "lat": 30.66, "lng": 104.05, "description": "测试", "rating": 4.0,
    })
    database.add_spot({
        "name": "测试景点B", "category": "景区", "district": "都江堰市",
        "lat": 30.99, "lng": 103.61, "description": "测试", "rating": 4.5,
    })
    app_module.app.config["TESTING"] = True
    return app_module.app.test_client()


def test_index(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "成都旅游攻略" in r.get_data(as_text=True)


def test_spots_list_and_filter(client):
    r = client.get("/api/spots")
    assert r.status_code == 200
    assert len(r.get_json()) == 2
    r2 = client.get("/api/spots?category=文化")
    assert [s["name"] for s in r2.get_json()] == ["测试景点A"]


def test_add_and_checkin_and_delete(client):
    r = client.post("/api/spots", json={
        "name": "测试景点C", "category": "公园", "lat": 30.6, "lng": 104.0,
    })
    assert r.status_code == 201
    sid = r.get_json()["id"]

    r = client.patch(f"/api/spots/{sid}/checkin")
    assert r.status_code == 200
    body = r.get_json()
    assert body["action"] == "on" and body["spot"]["checked_in"] is True

    r = client.patch(f"/api/spots/{sid}/checkin")
    assert r.get_json()["action"] == "off"

    r = client.delete(f"/api/spots/{sid}")
    assert r.status_code == 200
    names = [s["name"] for s in client.get("/api/spots").get_json()]
    assert "测试景点C" not in names


def test_stats_shape(client):
    r = client.get("/api/stats")
    data = r.get_json()
    assert data["total"] == 2
    assert data["checked"] == 0
    assert len(data["trend"]) == 7
    assert len(data["days"]) == 7
    assert any(c["category"] == "文化" for c in data["categories"])


def test_bad_spot_rejected(client):
    r = client.post("/api/spots", json={"name": "", "lat": 999, "lng": 999})
    assert r.status_code == 400


def test_weather_and_index_graceful(client):
    # 天气依赖外网，失败时应 503 而非崩溃
    r = client.get("/api/weather")
    assert r.status_code in (200, 503)
    r2 = client.get("/api/travel-index")
    assert r2.status_code in (200, 503)


def test_chat(client, monkeypatch):
    monkeypatch.setattr(app_module, "get_weather", lambda force=False: None)
    r = client.post("/api/chat", json={"message": "推荐文化类的景点"})
    assert r.status_code == 200
    assert "文化类推荐" in r.get_json()["reply"]
    r2 = client.post("/api/chat", json={"message": "三日路线推荐"})
    assert "三日精华" in r2.get_json()["reply"]
