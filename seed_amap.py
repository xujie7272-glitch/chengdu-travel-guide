"""景点数据种子脚本（uv run seed_amap.py）

内容来源（先搜索、不自己造轮子）：
1. 高德开放平台 POI（需要 .env 里配置 AMAP_KEY）——自动拉取成都景点，字段全、坐标准
2. 未配置 key 时，用内置精选样例（约 22 个成都知名点位）保证站点开箱可跑

用法：
    uv run seed_amap.py            # 有 key：拉高德 + 合并精选；无 key：只导入精选
    uv run seed_amap.py --force    # 清空现有景点再导入（保留打卡日志不影响，景点重建）
"""
import json
import os
import sys
import time
from datetime import datetime

import requests

from config import AMAP_KEY, AMAP_PAGE_SIZE, SEED_JSON
from database import add_spot, count_spots, get_conn, init_db

# ---------------- 内置精选样例（坐标近似，可在地图/管理里微调） ----------------
CURATED = [
    dict(name="宽窄巷子", category="网红", district="青羊区", lat=30.6696, lng=104.0554,
         description="由宽巷子、窄巷子、井巷子组成的历史街区，成都慢生活与市井文化的名片。",
         rating=4.6),
    dict(name="锦里古街", category="网红", district="武侯区", lat=30.6462, lng=104.0472,
         description="紧邻武侯祠的三国主题仿古街，夜晚灯笼亮起最有氛围，小吃与茶馆密集。",
         rating=4.5),
    dict(name="武侯祠博物馆", category="文化", district="武侯区", lat=30.6460, lng=104.0475,
         description="中国唯一的君臣合祀祠庙，三国文化的圣地，红墙竹影很出片。",
         rating=4.7),
    dict(name="杜甫草堂博物馆", category="文化", district="青羊区", lat=30.6604, lng=104.0267,
         description="诗圣杜甫流寓成都时的故居，园林清幽，茅屋、诗史堂值得慢慢逛。",
         rating=4.6),
    dict(name="成都大熊猫繁育研究基地", category="景区", district="成华区", lat=30.7364, lng=104.1486,
         description="看滚滚首选，建议赶早（7:30 开园）看大熊猫吃竹子、小熊猫撒欢。",
         rating=4.8),
    dict(name="春熙路", category="商圈", district="锦江区", lat=30.6539, lng=104.0810,
         description="百年商业步行街，IFS 熊猫爬楼是经典打卡机位，人潮即风景。",
         rating=4.5),
    dict(name="远洋太古里", category="商圈", district="锦江区", lat=30.6513, lng=104.0834,
         description="开放式低密度街区，大慈寺与时尚店铺混搭，夜生活热闹。",
         rating=4.6),
    dict(name="九眼桥", category="网红", district="武侯区", lat=30.6350, lng=104.0906,
         description="合江亭一带的酒吧街与廊桥夜景，府河两岸是成都夜生活的代表。",
         rating=4.3),
    dict(name="人民公园", category="公园", district="青羊区", lat=30.6646, lng=104.0575,
         description="鹤鸣茶社盖碗茶、相亲角、划船，最地道的成都茶馆体验。",
         rating=4.6),
    dict(name="文殊院", category="文化", district="青羊区", lat=30.6780, lng=104.0700,
         description="千年古刹，香火旺盛，周边文殊坊可吃宫廷糕点、看川剧变脸。",
         rating=4.6),
    dict(name="青羊宫", category="文化", district="青羊区", lat=30.6644, lng=104.0431,
         description="川西第一道观，三清殿、八卦亭值得一看，临近文化公园。",
         rating=4.4),
    dict(name="金沙遗址博物馆", category="文化", district="青羊区", lat=30.6840, lng=104.0134,
         description="太阳神鸟金饰出土地，古蜀文明考古现场，遗迹馆非常震撼。",
         rating=4.7),
    dict(name="成都博物馆", category="文化", district="青羊区", lat=30.6570, lng=104.0625,
         description="天府广场旁，免费预约，通史展梳理成都三千年城市脉络。",
         rating=4.7),
    dict(name="东郊记忆", category="网红", district="成华区", lat=30.6580, lng=104.1199,
         description="老工业厂区改造的文创园，红砖厂房、涂鸦与展览，出片圣地。",
         rating=4.4),
    dict(name="天府广场", category="地标", district="锦江区", lat=30.6572, lng=104.0658,
         description="成都城市中心，毛主席像与省科技馆地标，周边博物馆群。",
         rating=4.4),
    dict(name="环球中心", category="商圈", district="高新区", lat=30.5704, lng=104.0670,
         description="世界最大单体建筑之一，含天堂岛海洋乐园，室内避暑好去处。",
         rating=4.4),
    dict(name="都江堰景区", category="景区", district="都江堰市", lat=30.9977, lng=103.6195,
         description="两千多年仍在使用的无坝引水工程，世界文化遗产，鱼嘴、宝瓶口必看。",
         rating=4.8),
    dict(name="青城山", category="景区", district="都江堰市", lat=30.9005, lng=103.5443,
         description="道教发祥地，前山道观古迹多、后山清幽，『青城天下幽』名副其实。",
         rating=4.7),
    dict(name="西岭雪山", category="自然", district="大邑县", lat=30.6670, lng=103.1960,
         description="『窗含西岭千秋雪』即指此处，冬季滑雪、夏季避暑观云海。",
         rating=4.6),
    dict(name="洛带古镇", category="景区", district="龙泉驿区", lat=30.6450, lng=104.2920,
         description="西部客家第一镇，会馆建筑与伤心凉粉，周末一日游方便。",
         rating=4.4),
    dict(name="黄龙溪古镇", category="景区", district="双流区", lat=30.3137, lng=103.9680,
         description="千年水码头，古街临水，夏季玩水纳凉人气极高。",
         rating=4.5),
    dict(name="望江楼公园", category="公园", district="武侯区", lat=30.6225, lng=104.0820,
         description="为纪念薛涛而建，竹林与崇丽阁（望江楼）是锦江边散步好去处。",
         rating=4.4),
    dict(name="昭觉寺", category="文化", district="成华区", lat=30.7015, lng=104.1050,
         description="川西『第一丛林』，古木参天，与成都动物园一墙之隔。",
         rating=4.4),
    dict(name="永陵博物馆", category="文化", district="金牛区", lat=30.6742, lng=104.0487,
         description="前蜀开国皇帝王建墓，唯一发掘的地上皇陵，棺床石刻精美。",
         rating=4.5),
    dict(name="三圣乡", category="休闲", district="锦江区", lat=30.5910, lng=104.1420,
         description="花乡农居与农家乐聚集地，赏花、骑行、喝坝坝茶的周末选择。",
         rating=4.3),
    dict(name="安仁古镇", category="景区", district="大邑县", lat=30.5100, lng=103.6200,
         description="民国风情小镇，建川博物馆聚落与老公馆群落，博物馆游首选。",
         rating=4.6),
    dict(name="平乐古镇", category="景区", district="邛崃市", lat=30.3400, lng=103.3300,
         description="南方丝绸之路重镇，川西竹海环绕，乐善桥与古街适合慢游。",
         rating=4.4),
    dict(name="海窝子村", category="景区", district="彭州市", lat=31.1500, lng=103.8800,
         description="古蜀文明发源地之一，湔江河谷里的川西村落，青石板街巷与老院坝，适合慢慢逛。",
         rating=4.2),
    dict(name="白鹿音乐小镇", category="网红", district="彭州市", lat=31.2900, lng=103.8620,
         description="彭州白鹿镇，法式风情『音乐小镇』，欧式建筑与上书院遗址，网红出片地。",
         rating=4.5),
    dict(name="彭州龙兴寺", category="文化", district="彭州市", lat=30.9940, lng=103.9410,
         description="彭州城北千年古刹，以龙兴寺舍利宝塔闻名，塔身巍峨，香火旺盛。",
         rating=4.5),
    dict(name="川西竹海", category="自然", district="邛崃市", lat=30.3280, lng=103.3330,
         description="邛崃平乐古镇旁的万亩竹海，玻璃栈道与竹海观光，天然氧吧。",
         rating=4.6),
    dict(name="乐山大佛", category="景区", district="乐山市", lat=29.5450, lng=103.7700,
         description="世界最大石刻坐佛，岷江、青衣江、大渡河三江汇流处，世界文化与自然双遗产。",
         rating=4.8),
]

# 高德 POI 分类 → 站点分类（(类型码, 分类, 最多拉取页数, 首页内容校验词)）
# 类型码实测：110300/110400 空；050000/060000 偶发 count=0，改用 050100/060100 更稳；
# 140100/140400 偶发串到学校等垃圾结果，用 expect 词校验首页并重试
AMAP_TYPES = [
    ("110100", "景区", 6, ""),    # 旅游景点
    ("110200", "公园", 6, ""),    # 公园广场
    ("140100", "文化", 6, "博物馆"),   # 博物馆
    ("140400", "文化", 4, "美术馆"),   # 美术馆/文化馆
    ("050100", "美食", 3, "餐饮"),     # 中餐厅（量大，少拉）
    ("060100", "商圈", 3, "商场"),     # 商场（量大，少拉）
]


def fetch_amap(category, type_code, max_pages=6, expect=""):
    """分页拉取高德 POI，返回归一化景点列表；失败返回 []

    高德偶发返回 status:1 但页被截断/清空/内容串类（限流或索引抖动），
    对非末页的短页与首页内容不符做最多 3 次重试，页间留 1s 间隔。
    """
    sess = requests.Session()
    sess.trust_env = False  # 绕过 Windows 系统代理（可能不可用）

    def ask(page):
        resp = sess.get(
            "https://restapi.amap.com/v3/place/text",
            params={
                "key": AMAP_KEY,
                "city": "成都",
                "citylimit": "true",
                "types": type_code,
                "offset": AMAP_PAGE_SIZE,
                "page": page,
                "extensions": "all",
            },
            timeout=15,
        )
        if os.getenv("AMAP_DEBUG"):
            d = resp.json()
            print(f"    [debug] {type_code} p{page}: HTTP {resp.status_code} "
                  f"status={d.get('status')} count={d.get('count')} "
                  f"n={len(d.get('pois') or [])} raw={resp.text[:160]!r}")
        return resp.json()

    def looks_wrong(page_pois):
        """首页结果与预期类别不符（高德偶发串到其他类别）则重试"""
        if not expect or not page_pois:
            return False
        return expect not in (page_pois[0].get("type") or "")

    pois = []
    for page in range(1, max_pages + 1):
        page_pois = []
        for attempt in range(3):
            try:
                data = ask(page)
            except Exception as exc:  # noqa: BLE001
                print(f"  高德请求失败（{type_code} 第{page}页）：{exc}")
                time.sleep(1.5 * (attempt + 1))
                continue
            total = int(data.get("count") or 0)
            if data.get("status") == "1" and data.get("pois") and not looks_wrong(data["pois"]):
                page_pois = data["pois"]
                # 短页只有在确实是末页时才接受（page*size >= total）
                if len(page_pois) >= AMAP_PAGE_SIZE or page * AMAP_PAGE_SIZE >= total:
                    break
            # 截断/空页/串类：重试
            if attempt < 2:
                print(f"  第{page}页异常（{len(page_pois)}/{AMAP_PAGE_SIZE}），"
                      f"{(attempt + 1) * 1.5:.0f}s 后重试…")
                time.sleep(1.5 * (attempt + 1))
        for poi in page_pois:
            lng, _, lat = poi.get("location", ",,").partition(",")
            try:
                pois.append({
                    "name": poi.get("name", "").strip(),
                    "category": category,
                    "district": (poi.get("adname") or "").strip(),
                    "address": (poi.get("address") or "").strip(),
                    "description": (poi.get("name", "") or "").strip(),
                    "rating": float(poi.get("biz_ext", {}).get("rating") or 0) or 0,
                    "lat": float(lat),
                    "lng": float(lng),
                    "amap_id": poi.get("id"),
                    "source": "amap",
                })
            except ValueError:
                continue
        if len(page_pois) < AMAP_PAGE_SIZE:
            break  # 末页或重试后仍拿不满，结束本类
        time.sleep(5.0)  # 页间间隔：高德对突发请求会返回空页，实测 5s 间隔可规避
    print(f"  {type_code}（{category}）拉到 {len(pois)} 条")
    return pois


def import_spots(spots, force=False):
    """导入景点；force 时先备份已打卡的景点名，重建后再按名恢复打卡状态；
    非 force（合并模式）跳过库内已存在的同名景点。"""
    init_db()
    saved_checkins = []
    if force:
        with get_conn() as conn:
            saved_checkins = [r["name"] for r in
                              conn.execute("SELECT name FROM spots WHERE checked_in = 1")]
            conn.execute("DELETE FROM spots")
            conn.execute("DELETE FROM checkin_log")
        print(f"已清空旧景点（--force），暂存 {len(saved_checkins)} 个已打卡名称待恢复")
    else:
        with get_conn() as conn:
            existing = {r["name"] for r in conn.execute("SELECT name FROM spots")}
        before = len(spots)
        spots = [s for s in spots if (s.get("name") or "").strip() not in existing]
        if before - len(spots):
            print(f"合并模式：跳过 {before - len(spots)} 条已存在景点")
    seen = 0
    for s in spots:
        try:
            add_spot(s)
            seen += 1
        except ValueError as exc:
            print(f"  跳过非法记录 {s.get('name')}：{exc}")
    restored = recheckin(saved_checkins) if force and saved_checkins else []
    return seen, restored


# 重灌后按名恢复打卡时的别名映射（精选名 → 高德常见名）
CHECKIN_ALIASES = {
    "海窝子村": ["海窝子"],
    "白鹿音乐小镇": ["白鹿镇", "白鹿"],
    "川西竹海": ["竹海"],
    "彭州龙兴寺": ["龙兴寺", "龙兴禅院"],
    "乐山大佛": ["乐山大佛"],
}


def recheckin(saved_names):
    """按名称在重建后的库里恢复打卡；返回 (matched, missing) 两组名称"""
    with get_conn() as conn:
        all_names = [r["name"] for r in conn.execute("SELECT name FROM spots")]
    matched, missing = [], []
    for name in saved_names:
        hit = None
        if name in all_names:
            hit = name
        else:
            cand = {n for n in all_names if name in n or n in name}
            for alias in CHECKIN_ALIASES.get(name, []):
                cand |= {n for n in all_names if alias in n}
            if cand:
                hit = min(cand, key=len)
        if hit:
            ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            with get_conn() as conn:
                conn.execute("UPDATE spots SET checked_in = 1, checked_at = ? WHERE name = ?",
                             (ts, hit))
                conn.execute(
                    "INSERT INTO checkin_log (spot_id, action, ts)"
                    " SELECT id, 'on', ? FROM spots WHERE name = ?",
                    (ts, hit))
            matched.append(f"{name} → {hit}")
        else:
            missing.append(name)
    return matched, missing


def main():
    force = "--force" in sys.argv
    spots = list(CURATED)

    # 单类拉取模式：uv run seed_amap.py --cat 140100
    # 高德对"同一进程内连续多类请求"会触发限流（返回空页），单类独立进程更稳
    if "--cat" in sys.argv:
        code = sys.argv[sys.argv.index("--cat") + 1]
        entry = next((e for e in AMAP_TYPES if e[0] == code), None)
        if not entry:
            print(f"未知类型码 {code}，可用：{[e[0] for e in AMAP_TYPES]}")
            return
        code, label, pages, expect = entry
        fetched = fetch_amap(label, code, max_pages=pages, expect=expect)
        n, _ = import_spots(fetched, force=False)
        print(f"分类 {label}（{code}）合并完成：本次新增 {n} 条，库内共 {count_spots()['total']} 个景点。")
        return

    if AMAP_KEY:
        print(f"检测到 AMAP_KEY，开始拉取高德成都 POI（{len(AMAP_TYPES)} 个分类）…")
        for code, label, pages, expect in AMAP_TYPES:
            try:
                spots += fetch_amap(label, code, max_pages=pages, expect=expect)
            except Exception as exc:  # noqa: BLE001
                print(f"  分类 {label} 拉取失败：{exc}")
    else:
        print("未配置 AMAP_KEY，仅导入内置精选样例。"
              "配置后执行 uv run seed_amap.py --force 即可扩充高德 POI。")

    # 去重（按名称，CURATED 在前优先保留；高德同名 POI 跳过）
    seen_names, deduped = set(), []
    for s in spots:
        name = (s.get("name") or "").strip()
        if not name:
            continue
        if name in seen_names:
            continue
        seen_names.add(name)
        deduped.append(s)

    seen, restored = import_spots(deduped, force=force)
    total = count_spots()
    if restored:
        matched, missing = restored
        if matched:
            print(f"  打卡已恢复（{len(matched)}）：{('；'.join(matched))}")
        if missing:
            print(f"  打卡未能匹配（{len(missing)}）：{('、'.join(missing))}")
    print(f"导入完成：本次 {seen} 条，库内共 {total['total']} 个景点。")
    if SEED_JSON:
        SEED_JSON.write_text(json.dumps(deduped, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"已同步种子清单到 {SEED_JSON}")


if __name__ == "__main__":
    main()
