/* ============================================================
   成都旅游攻略 · 前端逻辑
   库：Leaflet(地图) + ECharts(图表)，均本地 vendor，无外网依赖
   规范：emilkowalski/skills —— 只做必要动效，全部 ≤300ms、缓动走 token
   ============================================================ */
"use strict";

/* ---------------- 设计 token（与 CSS 同步） ---------------- */
const C = {
  acc: "#4cc9f0", acc2: "#9d7bf5", gold: "#f6c453", up: "#37d67a",
  dim: "#8b98ad", faint: "#5b6880", line: "rgba(148,176,220,.13)",
  lineStrong: "rgba(148,176,220,.22)", warn: "#f4c43b",
};

/* WMO 天气码 → [文字, 图标] */
const WMO = {
  0: ["晴", "☀️"], 1: ["晴", "🌤️"], 2: ["多云", "⛅"], 3: ["阴", "☁️"],
  45: ["雾", "🌫️"], 48: ["雾", "🌫️"],
  51: ["毛毛雨", "🌦️"], 53: ["毛毛雨", "🌦️"], 55: ["毛毛雨", "🌦️"],
  56: ["冻雨", "🌧️"], 57: ["冻雨", "🌧️"],
  61: ["小雨", "🌧️"], 63: ["中雨", "🌧️"], 65: ["大雨", "🌧️"],
  66: ["冻雨", "🌧️"], 67: ["冻雨", "🌧️"],
  71: ["小雪", "🌨️"], 73: ["中雪", "🌨️"], 75: ["大雪", "❄️"], 77: ["雪粒", "❄️"],
  80: ["阵雨", "🌦️"], 81: ["阵雨", "🌧️"], 82: ["强阵雨", "⛈️"],
  85: ["阵雪", "🌨️"], 86: ["阵雪", "🌨️"],
  95: ["雷雨", "⛈️"], 96: ["雷暴", "⛈️"], 99: ["雷暴", "⛈️"],
};
const wmo = (code) => WMO[code] || ["未知", "❓"];

const $ = (sel) => document.querySelector(sel);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g,
  (m) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[m]));

/* ---------------- 全局状态 ---------------- */
const state = {
  spots: [],      // 全部景点
  stats: null,
  weather: null,
  index: null,
  category: "全部",
  map: null,
  mapLayer: null,
  charts: {},
};

/* ---------------- 工具 ---------------- */
async function api(url, opts) {
  const res = await fetch(url, opts);
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.error || `请求失败 ${res.status}`);
  }
  return res.json();
}

function fmtTime(ts) {
  const d = new Date(ts);
  const p = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
}

/* ---------------- 时钟 ---------------- */
function startClock() {
  const dEl = $("#clockDate"), tEl = $("#clockTime");
  const week = ["周日", "周一", "周二", "周三", "周四", "周五", "周六"];
  const tick = () => {
    const now = new Date();
    dEl.textContent = `${now.getFullYear()}/${String(now.getMonth() + 1).padStart(2, "0")}/${String(now.getDate()).padStart(2, "0")}${week[now.getDay()]}`;
    tEl.textContent = now.toTimeString().slice(0, 8);
  };
  tick();
  setInterval(tick, 1000);
}

/* ---------------- 筛选 chips ---------------- */
function renderChips() {
  const st = state.stats;
  const cats = st ? st.categories.map((c) => c.category) : [];
  const row = $("#chipRow");
  row.innerHTML = "";
  const mk = (label, count, cls) => {
    const b = document.createElement("button");
    b.className = "chip" + (cls ? " " + cls : "");
    b.dataset.cat = label;
    b.innerHTML = `${esc(label)}<span class="n">${count ?? ""}</span>`;
    b.addEventListener("click", () => {
      state.category = label;
      renderChips();   // 重建 chips（含 on 态）+ 汇总/提示同步
      renderSpots();
      renderMap();
    });
    return b;
  };
  row.appendChild(mk("全部", st ? st.total : "", state.category === "全部" ? "on" : ""));
  cats.forEach((c) => row.appendChild(mk(c, st ? st.categories.find((x) => x.category === c)?.total : "", state.category === c ? "on" : "")));
  $("#checkinSummary").textContent = st ? `已打卡 ${st.checked} / ${st.total}` : "--";
  $("#listHint").textContent = state.category === "全部"
    ? `共 ${state.spots.length} 个打卡点`
    : `「${state.category}」共 ${state.spots.filter((s) => s.category === state.category).length} 个`;
}

/* ---------------- 打卡点卡片 ---------------- */
function renderSpots() {
  const grid = $("#spotsGrid");
  const spots = state.category === "全部"
    ? state.spots
    : state.spots.filter((s) => s.category === state.category);
  grid.innerHTML = spots.map((s, i) => `
    <article class="spot-card ${s.checked_in ? "done" : ""}" style="animation-delay:${Math.min(i, 12) * 40}ms">
      <div class="spot-top">
        <h3 class="spot-name">${esc(s.name)}</h3>
        <span class="badge ${s.checked_in ? "done" : "undo"}">${s.checked_in ? "已打卡" : "未打卡"}</span>
      </div>
      <div class="spot-tags">
        <span class="tag">${esc(s.category)}</span>
        ${s.district ? `<span class="tag">${esc(s.district)}</span>` : ""}
      </div>
      <p class="spot-desc">${esc(s.description || "暂无简介")}</p>
      <div class="spot-foot">
        <span class="spot-rating">${s.rating ? "★ " + s.rating.toFixed(1) : '<span class="off">暂无评分</span>'}</span>
        <span>
          <button class="btn ${s.checked_in ? "done" : ""}" data-act="checkin" data-id="${s.id}">${s.checked_in ? "取消打卡" : "打卡 ✓"}</button>
          <button class="btn danger" data-act="del" data-id="${s.id}" title="删除" aria-label="删除">✕</button>
        </span>
      </div>
    </article>`).join("") || `<p class="card-sub">该分类暂无打卡点</p>`;
}

/* ---------------- 地图 ---------------- */
function renderMap() {
  if (!state.map) {
    state.map = L.map("map", { zoomControl: true, attributionControl: true });
    // 暗色底图（dark_all，与站点暗色风格一致）+ CSS 滤镜把地名转成金色
    L.tileLayer("https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png", {
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> &copy; <a href="https://carto.com/attributions">CARTO</a>',
      subdomains: "abcd",
      maxZoom: 19,
    }).addTo(state.map);
  }
  if (state.mapLayer) state.map.removeLayer(state.mapLayer);
  if (state.pinLayer) state.map.removeLayer(state.pinLayer);
  const spots = state.category === "全部"
    ? state.spots
    : state.spots.filter((s) => s.category === state.category);
  // 未打卡点位（700+）用聚合，避免市级视图糊成一团；放大到 z15 后显示单个 pin
  const layer = L.markerClusterGroup({
    maxClusterRadius: 46,
    disableClusteringAtZoom: 15,
    spiderfyOnMaxZoom: true,
    showCoverageOnHover: false,
  }).addTo(state.map);
  // 已打卡点位单独一层，永不聚合 —— 打卡地图的核心内容必须始终可见
  const pinLayer = L.layerGroup().addTo(state.map);
  const pins = [];
  spots.forEach((s) => {
    const icon = L.divIcon({
      className: "",
      html: `<div class="spot-pin ${s.checked_in ? "done" : "hot"}"><span class="inner">${s.checked_in ? "" : "·"}</span></div>`,
      iconSize: [30, 30],
      iconAnchor: [15, 30],
      popupAnchor: [0, -28],
    });
    const marker = L.marker([s.lat, s.lng], { icon, title: s.name, zIndexOffset: s.checked_in ? 500 : 0 });
    marker.bindPopup(`
      <div class="pop-title">${esc(s.name)}</div>
      <div class="pop-meta">${esc(s.category)}${s.district ? " · " + esc(s.district) : ""}${s.rating ? " · ★ " + s.rating.toFixed(1) : ""}</div>
      ${s.description ? `<div class="pop-meta">${esc(s.description.slice(0, 60))}</div>` : ""}
      <button class="pop-btn ${s.checked_in ? "done" : ""}" data-act="checkin" data-id="${s.id}">${s.checked_in ? "★ 已打卡（点击取消）" : "○ 去打卡"}</button>
    `, { maxWidth: 220 });
    // 弹窗打卡按钮：在 popup 打开后绑定（弹窗容器禁用 click 冒泡，不能委托到地图；
    // 且按钮在 popup 元素内而非 marker 图标内，必须取 popup.getElement()）
    marker.on("popupopen", () => {
      const popEl = marker.getPopup() && marker.getPopup().getElement();
      popEl && popEl.querySelector(".pop-btn")?.addEventListener("click", () => toggleCheckin(s.id, null));
    });
    if (s.checked_in) marker.addTo(pinLayer); else marker.addTo(layer);
    pins.push(marker);
  });
  state.mapLayer = layer;
  state.pinLayer = pinLayer;
  // 首次渲染：视野放大到全域（含乐山/彭州/邛崃），打开即见四川/成都都市圈脉络
  if (!state._viewInit) {
    state._viewInit = true;
    if (pins.length) {
      state.map.fitBounds(L.featureGroup(pins).getBounds().pad(0.3), { maxZoom: 12 });
    }
  }
}

/* ---------------- 打卡 / 删除 ---------------- */
async function toggleCheckin(id, markerEl) {
  try {
    const { spot } = await api(`/api/spots/${id}/checkin`, { method: "PATCH" });
    const idx = state.spots.findIndex((s) => s.id === id);
    if (idx >= 0) state.spots[idx] = spot;
    state.stats = await api("/api/stats");
    renderChips();
    renderSpots();
    renderCharts();
    renderMap();
    if (markerEl) markerEl.closePopup?.();
  } catch (err) {
    alert("打卡失败：" + err.message);
  }
}

async function deleteSpot(id) {
  if (!confirm("确定删除这个打卡点吗？")) return;
  try {
    await api(`/api/spots/${id}`, { method: "DELETE" });
    state.spots = state.spots.filter((s) => s.id !== id);
    state.stats = await api("/api/stats");
    renderChips();
    renderSpots();
    renderCharts();
    renderMap();
  } catch (err) {
    alert("删除失败：" + err.message);
  }
}

$("#spotsGrid")?.addEventListener("click", (e) => {
  const btn = e.target.closest("[data-act]");
  if (!btn) return;
  if (btn.dataset.act === "checkin") toggleCheckin(Number(btn.dataset.id));
  if (btn.dataset.act === "del") deleteSpot(Number(btn.dataset.id));
});
$("#btnReload")?.addEventListener("click", () => loadAll());

/* ---------------- 统计图表（ECharts） ---------------- */
function chartBase(id) {
  const el = document.getElementById(id);
  if (!el) return null;
  if (state.charts[id]) {
    state.charts[id].dispose();
    delete state.charts[id];
  }
  const chart = echarts.init(el);
  state.charts[id] = chart;
  return chart;
}

function renderCharts() {
  const st = state.stats;
  if (!st) return;

  // 打卡进度：环形
  const c1 = chartBase("chartProgress");
  if (c1) {
    c1.setOption({
      series: [{
        type: "pie", radius: ["64%", "84%"], center: ["50%", "52%"],
        avoidLabelOverlap: false, label: { show: false }, labelLine: { show: false },
        data: [
          { value: st.checked, itemStyle: { color: C.gold, borderRadius: 8 } },
          { value: Math.max(st.total - st.checked, 0), itemStyle: { color: "rgba(148,176,220,.12)" } },
        ],
        animationDuration: 700,
        animationEasing: "cubicOut",
      }],
      title: {
        text: `${st.checked}/${st.total}`,
        subtext: st.total ? `${Math.round((st.checked / st.total) * 100)}%` : "暂无",
        left: "center", top: "38%",
        textStyle: { color: "#e8eefb", fontSize: 20, fontWeight: 750 },
        subtextStyle: { color: C.dim, fontSize: 12 },
      },
    });
  }

  // 分类分布：横向柱状（总数 + 已打卡）
  const c2 = chartBase("chartCategory");
  if (c2) {
    const cats = st.categories;
    c2.setOption({
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
      grid: { left: 8, right: 20, top: 10, bottom: 4, containLabel: true },
      xAxis: { type: "value", splitLine: { lineStyle: { color: C.line } }, axisLabel: { color: C.dim } },
      yAxis: {
        type: "category", data: cats.map((c) => c.category),
        axisLabel: { color: C.dim }, axisLine: { lineStyle: { color: C.lineStrong } },
        axisTick: { show: false },
      },
      series: [
        { name: "总数", type: "bar", data: cats.map((c) => c.total),
          barWidth: 10, itemStyle: { color: "rgba(148,176,220,.18)", borderRadius: [0, 5, 5, 0] } },
        { name: "已打卡", type: "bar", data: cats.map((c) => c.checked),
          barWidth: 10, itemStyle: { color: new echarts.graphic.LinearGradient(0, 0, 1, 0, [
            { offset: 0, color: C.acc }, { offset: 1, color: C.gold }]), borderRadius: [0, 5, 5, 0] } },
      ],
      animationDuration: 600,
      animationEasing: "cubicOut",
    });
  }

  // 近 7 日打卡趋势：折线
  const c3 = chartBase("chartTrend");
  if (c3) {
    c3.setOption({
      tooltip: { trigger: "axis" },
      grid: { left: 8, right: 16, top: 16, bottom: 4, containLabel: true },
      xAxis: {
        type: "category", data: st.days,
        axisLabel: { color: C.dim }, axisLine: { lineStyle: { color: C.lineStrong } },
        axisTick: { show: false },
      },
      yAxis: { type: "value", minInterval: 1, splitLine: { lineStyle: { color: C.line } }, axisLabel: { color: C.dim } },
      series: [{
        name: "新打卡", type: "line", data: st.trend, smooth: true, symbol: "circle", symbolSize: 7,
        lineStyle: { color: C.acc, width: 2 },
        itemStyle: { color: C.acc, borderColor: "#04070d", borderWidth: 1.5 },
        areaStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: "rgba(76,201,240,.28)" }, { offset: 1, color: "rgba(76,201,240,0)" }]),
        },
      }],
      animationDuration: 600,
      animationEasing: "cubicOut",
    });
  }
}

/* ---------------- 出行指数（仿参考站钓鱼指数） ---------------- */
function renderIndex() {
  const box = $("#travelIndex");
  const idx = state.index;
  if (!idx) {
    box.innerHTML = `<p class="card-sub">出行指数暂不可用（天气数据缺失）</p>`;
    return;
  }
  const R = 68, CIRC = 2 * Math.PI * R;
  const offset = CIRC * (1 - idx.score / 100);
  box.innerHTML = `
    <div class="index-ring">
      <svg viewBox="0 0 170 170">
        <defs>
          <linearGradient id="idxGrad" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stop-color="${idx.score >= 60 ? C.up : C.warn}"/>
            <stop offset="1" stop-color="${idx.score >= 60 ? C.acc : C.acc2}"/>
          </linearGradient>
        </defs>
        <circle class="bg-ring" cx="85" cy="85" r="${R}"></circle>
        <circle class="fg-ring" cx="85" cy="85" r="${R}" stroke-dasharray="${CIRC}"
                stroke-dashoffset="${offset}"></circle>
      </svg>
      <div class="center"><div><b>${idx.score}</b><span>${idx.label}</span></div></div>
    </div>
    <div class="index-factors">
      ${idx.factors.map((f) => `
        <div class="factor">
          <span class="fname">${esc(f.name)}</span>
          <span class="ftrack"><span class="ffill" data-w="${(f.score / f.weight) * 100}"></span></span>
          <span class="fval">${f.score}/${f.weight}</span>
        </div>`).join("")}
      <p class="index-note">今日 ${idx.weather_text}${idx.rain_prob != null ? ` · 降水概率 ${idx.rain_prob}%` : ""}
        ${idx.temp_avg != null ? ` · 均温 ${idx.temp_avg.toFixed(1)}℃` : ""}
        ｜ 分数口径：降雨×40 + 气温×30 + 天气×20 + 时段×10</p>
    </div>`;
  requestAnimationFrame(() => {
    box.querySelectorAll(".ffill").forEach((el) => { el.style.width = el.dataset.w + "%"; });
  });
}

/* ---------------- 天气（Open-Meteo） ---------------- */
function renderWeather() {
  const w = state.weather;
  const strip = $("#weatherDays");
  const hoursStrip = $("#weatherHours");
  if (!w || !strip) {
    if (strip) strip.innerHTML = `<p class="card-sub">天气数据暂不可用</p>`;
    return;
  }
  const daily = w.daily, hourly = w.hourly;
  const week = ["周日", "周一", "周二", "周三", "周四", "周五", "周六"];
  const today = new Date().toISOString().slice(0, 10);
  let detailDiv = $("#weatherDayDetail");

  strip.innerHTML = daily.time.map((t, i) => {
    const [label, ico] = wmo(daily.weather_code[i]);
    const isToday = t === today;
    const wd = isToday ? "今天" : week[new Date(t + "T00:00:00").getDay()];
    const prob = daily.precipitation_probability_max?.[i];
    return `
      <button class="wday ${isToday ? "today" : ""}" data-date="${t}">
        <div class="wd ${isToday ? "today" : ""}">${wd} ${t.slice(5)}</div>
        <div class="wico">${ico}</div>
        <div class="wt"><b>${Math.round(daily.temperature_2m_max[i])}°</b> ${Math.round(daily.temperature_2m_min[i])}°</div>
        <div class="wsub">${label}${prob != null ? ` · 降水${prob}%` : ""}</div>
      </button>`;
  }).join("");

  const nowHour = new Date().getHours();
  const fromIdx = hourly.time.findIndex((t) => new Date(t).getHours() === nowHour);
  const start = Math.max(0, fromIdx);
  hoursStrip.innerHTML = hourly.time.slice(start, start + 24).map((t, i) => {
    const [label, ico] = wmo(hourly.weather_code[start + i]);
    const prob = hourly.precipitation_probability?.[start + i];
    return `
      <div class="whour">
        <div>${t.slice(11, 16)}</div>
        <div class="wico">${ico}</div>
        <div class="wt">${Math.round(hourly.temperature_2m[start + i])}°</div>
        <div>${prob != null && prob > 0 ? prob + "%" : label}</div>
      </div>`;
  }).join("");

  // 点击日期卡片查看当日详情（逐时）
  strip.querySelectorAll(".wday").forEach((btn) => {
    btn.addEventListener("click", () => {
      strip.querySelectorAll(".wday").forEach((x) => x.classList.remove("today"));
      btn.classList.add("today");
      const date = btn.dataset.date;
      const hours = hourly.time.map((t, i) => ({ t, i }))
        .filter(({ t }) => t.startsWith(date))
        .map(({ i }) => {
          const [label, ico] = wmo(hourly.weather_code[i]);
          return `<div class="whour"><div>${hourly.time[i].slice(11, 16)}</div><div class="wico">${ico}</div>
                  <div class="wt">${Math.round(hourly.temperature_2m[i])}°</div><div>${label}</div></div>`;
        }).join("");
      if (!detailDiv) {
        detailDiv = document.createElement("div");
        detailDiv.id = "weatherDayDetail";
        detailDiv.innerHTML = `<h3 class="sub-hd">${date} 逐时详情</h3>`;
        const stripWrap = document.createElement("div");
        stripWrap.className = "scroll-strip";
        stripWrap.innerHTML = hours;
        detailDiv.appendChild(stripWrap);
        strip.parentElement.appendChild(detailDiv);
      } else {
        detailDiv.querySelector(".scroll-strip").innerHTML = hours;
        detailDiv.querySelector(".sub-hd").textContent = `${date} 逐时详情`;
      }
      detailDiv.scrollIntoView({ behavior: "smooth", block: "nearest" });
    });
  });
}

/* ---------------- AI 助手 ---------------- */
function chatAdd(text, who, typing) {
  const log = $("#chatLog");
  const m = document.createElement("div");
  m.className = "msg " + who + (typing ? " typing" : "");
  m.textContent = text;
  log.appendChild(m);
  log.scrollTop = log.scrollHeight;
  return m;
}

async function chatAsk(q) {
  if (!q) return;
  $("#chatInput").value = "";
  chatAdd(q, "user");
  const typingEl = chatAdd("正在思考…", "bot", true);
  try {
    const { reply } = await api("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: q }),
    });
    typingEl.remove();
    chatAdd(reply, "bot");
  } catch (err) {
    typingEl.remove();
    chatAdd("抱歉，助手暂时走神了：" + err.message, "bot");
  }
}

$("#chatForm")?.addEventListener("submit", (e) => {
  e.preventDefault();
  chatAsk($("#chatInput").value.trim());
});
$("#chatQuick")?.addEventListener("click", (e) => {
  const btn = e.target.closest(".qchip");
  if (btn) chatAsk(btn.dataset.q);
});

/* ---------------- 加载 ---------------- */
async function loadAll() {
  try {
    const [spots, stats, weather, index] = await Promise.all([
      api("/api/spots"),
      api("/api/stats"),
      api("/api/weather").catch(() => null),
      api("/api/travel-index").catch(() => null),
    ]);
    state.spots = spots;
    state.stats = stats;
    state.weather = weather;
    state.index = index;
    renderChips();
    renderSpots();
    renderMap();
    renderCharts();
    renderIndex();
    renderWeather();
  } catch (err) {
    console.error(err);
    $("#listHint").textContent = "加载失败：" + err.message;
  }
}

startClock();
loadAll();
