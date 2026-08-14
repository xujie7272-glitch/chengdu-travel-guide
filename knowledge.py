"""成都旅游 AI 助手 · 本地规则引擎（同参考站思路：零依赖、无需 API key）

知识库来源：
- 美食/路线/雨天策略：内置精选（不自己造轮子，整理自常见成都攻略）
- 景点推荐：从 SQLite 动态取库内景点（评分 top / 分类过滤）
"""
import re

from database import list_spots, stats

FOOD_KB = {
    "火锅": ["蜀大侠", "大龙燚", "小龙坎", "蜀九香"],
    "串串": ["钢管厂五区小郡肝串串香", "马路边边", "冒椒火辣"],
    "川菜": ["陈麻婆豆腐", "鸡毛店·川菜馆", "饕林餐厅"],
    "小吃": ["龙抄手", "钟水饺", "甜水面", "蛋烘糕", "锅盔"],
    "兔头": ["双流老妈兔头"],
    "蹄花": ["老妈蹄花总店"],
    "冰粉": ["禅泉冰粉", "喜冰粉"],
    "冒菜": ["三顾冒菜", "蜀冒菜"],
}
FOOD_TIPS = (
    "成都美食招牌：火锅、串串、川菜、兔头、蹄花、冰粉。"
    "吃辣入门选『微辣』，配唯怡豆奶解辣；苍蝇馆子往往比大店更地道。"
)

ROUTES = {
    "一日": "一日经典：上午大熊猫基地 → 中午建设路小吃街 → 下午宽窄巷子+人民公园盖碗茶 → 晚上锦里/春熙路夜景。",
    "两日": "两日紧凑：D1 熊猫基地→东郊记忆→九眼桥夜景；D2 武侯祠→锦里→杜甫草堂→宽窄巷子。",
    "三日": "三日精华：D1 熊猫基地→宽窄巷子→人民公园；D2 都江堰→青城山（一日往返）；D3 武侯祠→锦里→春熙路太古里→九眼桥。",
}
ROUTE_KEYS = {"一日": "一日", "1日": "一日", "一天": "一日", "两日": "两日", "2日": "两日",
              "两天": "两日", "三日": "三日", "3日": "三日", "三天": "三日"}

RAIN_STRATEGY = (
    "成都下雨天这样安排：优先室内场馆——成都博物馆、金沙遗址博物馆、"
    "武侯祠（部分廊道）、太古里/环球中心室内商圈、美术馆看展；"
    "火锅店和茶馆也是躲雨好去处，雨天的鹤鸣茶社更有味道。"
)

HELP = (
    "我是成都旅游本地助手，可以问我：\n"
    "· 「今天适合去哪」——按天气给你推荐景点\n"
    "· 「推荐xx类景点/哪里好玩」——按分类推荐（景区/文化/公园/美食/网红…）\n"
    "· 「吃什么/火锅/串串推荐」——成都美食清单\n"
    "· 「一日/两日/三日路线」——经典行程\n"
    "· 「下雨怎么办」——雨天应对策略\n"
    "· 「打卡进度」——看看你打卡了多少地方"
)

WEATHER_CODE_TEXT = {
    0: "晴", 1: "晴", 2: "多云", 3: "阴", 45: "雾", 48: "雾",
    51: "毛毛雨", 53: "毛毛雨", 55: "毛毛雨", 56: "冻雨", 57: "冻雨",
    61: "小雨", 63: "中雨", 65: "大雨", 66: "冻雨", 67: "冻雨",
    71: "小雪", 73: "中雪", 75: "大雪", 77: "雪粒",
    80: "阵雨", 81: "阵雨", 82: "强阵雨", 85: "阵雪", 86: "阵雪",
    95: "雷雨", 96: "雷雨伴冰雹", 99: "雷雨伴冰雹",
}
RAIN_CODES = {51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82, 95, 96, 99}
INDOOR_CATEGORIES = {"文化", "美食", "商圈"}


def _weather_now(weather):
    if not weather:
        return None
    cur = weather.get("current") or {}
    code = cur.get("weather_code")
    return {
        "code": code,
        "text": WEATHER_CODE_TEXT.get(code, "未知"),
        "temp": cur.get("temperature_2m"),
        "is_rain": code in RAIN_CODES,
        "precip_prob": cur.get("precipitation_probability"),
    }


def _pick_spots(kw, limit=6):
    """关键词命中的分类；命中分类则取该分类高分景点，否则全库高分"""
    cats = [c for c in ("景区", "公园", "文化", "美食", "商圈", "网红", "地标", "自然", "休闲")
            if c in kw]
    spots = list_spots(category=cats[0]) if cats else list_spots()
    spots.sort(key=lambda s: (s["checked_in"], s["rating"]), reverse=True)
    return spots[:limit]


def answer(question, weather=None):
    """本地规则引擎主入口：返回回复文本"""
    q = (question or "").strip()
    if not q:
        return HELP

    now = _weather_now(weather)
    rain_note = ""
    if now and now["is_rain"]:
        rain_note = f"（当前{now['text']}，外出记得带伞）"

    # 1) 今天适合去哪 / 下雨怎么办
    if re.search(r"今天|现在|此刻|当前", q) and re.search(r"去哪|去哪玩|适合|好玩|推荐|安排", q):
        if now and now["is_rain"]:
            best = [s for s in list_spots() if s["category"] in INDOOR_CATEGORIES]
            best.sort(key=lambda s: s["rating"], reverse=True)
            names = "、".join(f"{s['name']}（{s['category']}）" for s in best[:3]) or "成都博物馆"
            return (f"成都现在{now['text']}、约{now['temp']:.0f}℃，{rain_note}\n"
                    f"建议转室内：{names}。\n{RAIN_STRATEGY}")
        top = _pick_spots(q, limit=5)
        names = "、".join(f"{s['name']}（{s['category']}）" for s in top)
        temp = f"，当前{now['temp']:.0f}℃" if now and now.get("temp") is not None else ""
        return (f"今天{now['text'] if now else '天气不错'}{temp}{rain_note}，推荐：\n{names}\n"
                f"都江堰、青城山路程较远建议留一整天；熊猫基地务必赶早。")

    # 2) 下雨怎么办
    if re.search(r"下雨|雨天|雨", q):
        return RAIN_STRATEGY

    # 3) 路线（先于泛「推荐」，避免"三日路线推荐"被抢）
    for key, route in ROUTE_KEYS.items():
        if key in q:
            return ROUTES[route]

    # 4) 推荐景点 / 哪里好玩 / 分类
    if re.search(r"推荐|哪里好玩|好玩|好耍|去逛|去哪|景点|推荐一下", q):
        cats = [c for c in ("景区", "公园", "文化", "美食", "商圈", "网红", "地标", "自然", "休闲")
                if c in q]
        if cats:
            spots = list_spots(category=cats[0])[:5]
            names = "、".join(f"{s['name']}（{s['district']}，评分{s['rating']:.1f}）"
                              for s in spots) or "该分类暂无收录景点"
            return f"{cats[0]}类推荐：{names}"
        top = _pick_spots(q, limit=6)
        names = "、".join(f"{s['name']}（{s['district']}）" for s in top)
        return f"成都人气推荐：{names}。想细分可以问我『推荐文化类/美食类/公园』。"

    # 5) 美食
    if re.search(r"吃什么|美食|吃啥|吃饭|宵夜|夜宵", q):
        return f"{FOOD_TIPS}\n火锅推荐：{'、'.join(FOOD_KB['火锅'])}；串串：{'、'.join(FOOD_KB['串串'])}。"
    for food_key, shops in FOOD_KB.items():
        if food_key in q:
            return f"{food_key}推荐：{'、'.join(shops)}。{FOOD_TIPS}"

    # 6) 打卡进度
    if re.search(r"打卡|进度|统计|战绩", q):
        st = stats()
        rate = (st["checked"] / st["total"] * 100) if st["total"] else 0
        cat_parts = "、".join(
            f"{c['category']} {c['checked']}/{c['total']}"
            for c in st["categories"] if c["total"]
        )
        return (f"你已打卡 {st['checked']}/{st['total']} 个景点（{rate:.0f}%）。\n"
                f"分类进度：{cat_parts}。\n"
                "打卡集中在今天就能在这页看到『近7日打卡趋势』涨起来。")

    # 7) 天气
    if re.search(r"天气|气温|冷不冷|热不热", q):
        if not now:
            return "天气数据暂时拿不到，稍后再问我吧。"
        prob = now.get("precip_prob")
        prob_note = f"、降水概率{prob:.0f}%" if prob is not None else ""
        return (f"成都当前：{now['text']}、{now['temp']:.0f}℃{prob_note}。\n"
                f"详细预报请看页面『天气预报』区块。{rain_note}")

    # 8) 熊猫
    if re.search(r"熊猫|滚滚", q):
        return ("看熊猫去成都大熊猫繁育研究基地：早上 7:30 开园，9 点前是熊猫最活跃的时段；"
                "建议地铁+接驳车到门口，园区走完约 3-4 小时。别在中午去，都在睡。")

    return HELP


if __name__ == "__main__":
    print(answer("今天适合去哪"))
    print("---")
    print(answer("推荐文化类的"))
    print("---")
    print(answer("下雨怎么办"))
