#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
演唱会监控系统 monitor.py
监控指定歌手在大麦网、猫眼演出的演出信息
有新演出时推送通知到 Cola 对话

依赖：仅标准库 (urllib, json, os, datetime)
"""

import json
import os
import sys
import urllib.request
import urllib.parse
from datetime import datetime

# ─────────────────────────────────────────────
# 配置
# ─────────────────────────────────────────────
OUTPUT_DIR = os.path.dirname(os.path.abspath(__file__))
ARTISTS_FILE = os.path.join(OUTPUT_DIR, "artists.json")
CITIES_FILE = os.path.join(OUTPUT_DIR, "cities.json")
LAST_RESULTS_FILE = os.path.join(OUTPUT_DIR, "last_results.json")

def load_watch_artists():
    """从 artists.json 加载监控歌手列表，文件不存在则返回默认值"""
    if os.path.exists(ARTISTS_FILE):
        try:
            with open(ARTISTS_FILE, "r", encoding="utf-8") as f:
                artists = json.load(f)
                if isinstance(artists, list) and artists:
                    return artists
        except Exception:
            pass
    return ["张震岳", "周杰伦"]


def load_watch_cities():
    """从 cities.json 加载城市过滤列表，空列表表示监控所有城市"""
    if os.path.exists(CITIES_FILE):
        try:
            with open(CITIES_FILE, "r", encoding="utf-8") as f:
                cities = json.load(f)
                if isinstance(cities, list):
                    return cities
        except Exception:
            pass
    return []  # 空列表 = 不过滤，监控所有城市

WATCH_ARTISTS = load_watch_artists()
WATCH_CITIES = load_watch_cities()

# ─────────────────────────────────────────────
# HTTP 工具
# ─────────────────────────────────────────────
def http_get(url, headers=None, timeout=10):
    """发起 GET 请求，返回响应文本"""
    req = urllib.request.Request(url)
    req.add_header("User-Agent", "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36")
    req.add_header("Referer", "https://show.maoyan.com/")
    if headers:
        for k, v in headers.items():
            req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="replace")
    except Exception as e:
        return None


# ─────────────────────────────────────────────
# 猫眼演出搜索
# ─────────────────────────────────────────────
def get_maoyan_detail(performance_id):
    """
    获取猫眼演出详情（主要用于拿票价 priceRange）
    接口: m.dianping.com/myshow/ajax/performance/{id};poi=false
    """
    url = f"https://m.dianping.com/myshow/ajax/performance/{performance_id};poi=false"
    raw = http_get(url)
    if not raw:
        return {}
    try:
        d = json.loads(raw)
        return d.get("data") or {}
    except Exception:
        return {}


def search_maoyan(keyword, city_id=0, page_size=20):
    """
    猫眼演出搜索（无需登录，无验证码）
    接口: m.dianping.com/myshow/ajax/performances/{catId};st=0;k={keyword};p=1;s=N;tft=0?cityId=N
    catId=1 演唱会
    返回: list of dict {platform, name, city, date, price_range, status, url, id}
    """
    encoded_kw = urllib.parse.quote(keyword)
    url = (
        f"https://m.dianping.com/myshow/ajax/performances/"
        f"1;st=0;k={encoded_kw};p=1;s={page_size};tft=0?cityId={city_id}"
    )
    raw = http_get(url)
    if not raw:
        return []

    try:
        data = json.loads(raw)
    except Exception:
        return []

    if not data.get("success") or not data.get("data"):
        return []

    results = []
    for item in data["data"]:
        pid = item.get("performanceId", "")
        name = item.get("name", "")
        shop = item.get("shopName", "")         # 场馆名
        show_time = item.get("showTimeRange", "")

        # 过滤推广内容（格瓦拉等广告块）
        item_text = f"{name}{shop}"
        if "格瓦拉" in item_text or "广告" in name:
            continue

        # 从场馆名提取城市（前两字）
        city = shop[:2] if shop else "未知"

        # 调详情接口拿票价
        detail = get_maoyan_detail(pid)
        price_raw = detail.get("priceRange") or detail.get("sellPriceRange")
        if price_raw:
            price_range = f"¥{price_raw}"
        else:
            price_range = "待定"

        # 票态
        ticket_status = detail.get("ticketStatus", 0)
        status_map = {1: "售票中", 2: "即将开售", 3: "售票中", 4: "已售罄", 5: "演出结束"}
        status = status_map.get(ticket_status, "售票中")

        # 城市（详情里有 cityName 更准确）
        city = detail.get("cityName") or city

        results.append({
            "platform": "猫眼演出",
            "id": f"maoyan_{pid}",
            "name": name,
            "city": city,
            "venue": shop,
            "date": show_time,
            "price_range": price_range,
            "status": status,
            "url": f"https://show.maoyan.com/detail/{pid}",
        })

    return results


# ─────────────────────────────────────────────
# 大麦网搜索（通过 CDP Proxy）
# ─────────────────────────────────────────────
def search_damai_via_cdp(keyword, tab_id, cdp_proxy="http://localhost:3456"):
    """
    大麦演唱会关键词搜索，通过 CDP Proxy 在浏览器上下文执行
    绕过大麦的签名/验证码限制，直接调 api-gw.damai.cn 接口
    """
    encoded_kw = urllib.parse.quote(keyword)
    # 大麦接口返回的是首页推荐，需在本地过滤包含关键词的演出
    js = f"""(async () => {{
  const r = await fetch(
    "https://api-gw.damai.cn/search.html?cat=1&keyword={encoded_kw}&destCity=%E5%85%A8%E5%9B%BD",
    {{ headers: {{ "Referer": "https://www.damai.cn/" }} }}
  );
  const text = await r.text();
  try {{
    const d = JSON.parse(text);
    const all = d.data || [];
    const kw = "{keyword}";
    // 本地过滤：演出名或艺人字段包含关键词
    const items = all.filter(i =>
      (i.name||"").includes(kw) ||
      (i.actors||"").includes(kw) ||
      (i.artistName||"").includes(kw)
    );
    return JSON.stringify(items.map(i => ({{
      id: "damai_" + i.id,
      name: i.name || "",
      city: i.destCity || i.venueCity || "",
      venue: i.venueName || "",
      date: i.showTime || "",
      price_range: i.formattedPriceStr ? "\\u00a5" + i.formattedPriceStr : "\\u5f85\\u5b9a",
      status: "\\u552e\\u7968\\u4e2d",
      url: "https://detail.damai.cn/item.htm?id=" + i.id,
      platform: "\\u5927\\u9ea6\\u7f51"
    }})));
  }} catch(e) {{ return "ERR:" + e.message; }}
}})()"""

    url = f"{cdp_proxy}/eval?target={tab_id}"
    req = urllib.request.Request(url, data=js.encode("utf-8"), method="POST")
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read().decode("utf-8")
        result = json.loads(raw)
        val = result.get("value", "")
        if not val or (isinstance(val, str) and val.startswith("ERR:")) or isinstance(val, dict):
            return []
        return json.loads(val)
    except Exception as e:
        return []


# ─────────────────────────────────────────────
# 秀动搜索（通过 CDP Proxy + axios）
# ─────────────────────────────────────────────
def search_showstart_via_cdp(keyword, tab_id, cdp_proxy="http://localhost:3456"):
    """
    秀动演出关键词搜索，通过 CDP Proxy 调用页面内 axios 实例
    axios 自带签名 interceptor，无需手动处理鉴权
    """
    js = f"""(async () => {{
  const axios = window.$nuxt?.context?.$axios;
  if (!axios) return "NO_AXIOS";
  try {{
    const res = await axios.post("/web/activity/list", {{
      cityCode: "", keyword: "{keyword}", pageNo: 1, pageSize: 20, sortType: 0
    }});
    const items = res.data?.result?.result || [];
    return JSON.stringify(items.map(i => ({{
      id: "showstart_" + i.id,
      name: i.title || "",
      city: i.cityName || "",
      venue: i.siteName || "",
      date: i.showTime || "",
      price_range: i.price || "\\u5f85\\u5b9a",
      status: i.soldOut ? "\\u5df2\\u552e\\u7f44" : "\\u552e\\u7968\\u4e2d",
      url: "https://www.showstart.com/event/" + i.id,
      platform: "\\u79c0\\u52a8"
    }})));
  }} catch(e) {{ return "ERR:" + e.message; }}
}})()"""

    url = f"{cdp_proxy}/eval?target={tab_id}"
    req = urllib.request.Request(url, data=js.encode("utf-8"), method="POST")
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read().decode("utf-8")
        result = json.loads(raw)
        val = result.get("value", "")
        if val in ("NO_AXIOS", "") or val.startswith("ERR:"):
            return []
        return json.loads(val)
    except Exception as e:
        return []


# ─────────────────────────────────────────────
# CDP Proxy 管理：打开秀动页面供 axios 调用
# ─────────────────────────────────────────────
def open_tab(url, cdp_proxy="http://localhost:3456", wait=4):
    """打开一个新 tab，等待加载后返回 targetId"""
    import time
    req = urllib.request.Request(f"{cdp_proxy}/new?url={urllib.parse.quote(url, safe=':/?=&')}")
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            tab_id = data.get("targetId")
            if tab_id and wait > 0:
                time.sleep(wait)
            return tab_id
    except Exception as e:
        return None


def close_tab(tab_id, cdp_proxy="http://localhost:3456"):
    """关闭 tab"""
    try:
        urllib.request.urlopen(f"{cdp_proxy}/close?target={tab_id}", timeout=3)
    except Exception:
        pass


def ensure_showstart_tab(cdp_proxy="http://localhost:3456"):
    """打开秀动 tab（供 axios 搜索使用），返回 tab_id"""
    return open_tab("https://www.showstart.com/event/list", cdp_proxy, wait=4)


def ensure_damai_tab(cdp_proxy="http://localhost:3456"):
    """打开大麦 tab（供 fetch 搜索使用），返回 tab_id"""
    return open_tab("https://www.damai.cn/", cdp_proxy, wait=3)


# ─────────────────────────────────────────────
# 对比逻辑
# ─────────────────────────────────────────────
def load_last_results():
    """加载上次保存的结果"""
    if not os.path.exists(LAST_RESULTS_FILE):
        return {}
    try:
        with open(LAST_RESULTS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_results(data):
    """保存本次结果"""
    with open(LAST_RESULTS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def diff_results(artist, new_results, last_results):
    """比较新旧结果，返回新增的演出列表"""
    last_artist = last_results.get(artist, {}).get("results", [])
    last_ids = {r["id"] for r in last_artist}
    new_ids = {r["id"] for r in new_results}
    added = [r for r in new_results if r["id"] not in last_ids]
    removed_ids = last_ids - new_ids
    return added, list(removed_ids)


# ─────────────────────────────────────────────
# 格式化推送报告
# ─────────────────────────────────────────────
def format_report(results_by_artist, diff_by_artist, now_str):
    """
    生成推送报告文本（Discord 友好格式，避免链接预览卡片）
    """
    import re

    lines = [f"🎤 演唱会监控播报 · {now_str}"]
    artist_str = '、'.join(WATCH_ARTISTS)
    if WATCH_CITIES:
        city_str = '、'.join(WATCH_CITIES)
        lines.append(f"关注歌手：{artist_str}（城市：{city_str}）")
    else:
        lines.append(f"关注歌手：{artist_str}（全国）")
    lines.append("")

    has_any = False
    for artist in WATCH_ARTISTS:
        results = results_by_artist.get(artist, [])
        diff = diff_by_artist.get(artist, {"added": [], "removed": []})
        added = diff["added"]

        if not results:
            lines.append(f"**{artist}** · 0 场")
            lines.append("三平台均无在售演出，持续监控中。")
            lines.append("")
            continue

        has_any = True
        lines.append(f"🎸 {artist} · {len(results)} 场在售")

        if added:
            lines.append(f"⚡ 新增 {len(added)} 场")

        lines.append("")

        for i, r in enumerate(results, 1):
            # 清理演出名：去掉开头的 [前缀] 干扰内容
            name = re.sub(r'^\[[^\]]{1,15}\]', '', r["name"])
            # 截断过长的名字
            if len(name) > 20:
                name = name[:20] + "…"
            venue = r.get("venue", r.get("city", ""))
            # URL 用 < > 包裹，防止 Discord 生成预览卡片
            url = f"<{r['url']}>"

            lines.append(f"{i}\u20e3 {name}")
            lines.append(f"   📍 {venue} | {r['date']}")
            lines.append(f"   💰 {r['price_range']} | 🎫 {r['status']}")
            lines.append(f"   🔗 <{r['url']}>")
            lines.append("")

    if not has_any:
        lines.append("📭 所有关注歌手当前三平台均无在售演出，持续监控中。")

    return "\n".join(lines)


# ─────────────────────────────────────────────
# 秀动搜索（需要浏览器上下文，通过 browser 工具调用）
# 返回 JSON 字符串供 monitor.py 解析
# ─────────────────────────────────────────────
SHOWSTART_JS = """
async (keyword) => {
  // 秀动必须通过页面内 axios 实例（带签名 interceptor）才能调通
  const axios = window.$nuxt?.context?.$axios;
  if (!axios) return JSON.stringify({ error: 'axios not found' });
  try {
    const res = await axios.post('/web/activity/list', {
      cityCode: '', keyword: keyword, pageNo: 1, pageSize: 20, sortType: 0
    });
    const items = res.data?.result?.result || [];
    return JSON.stringify(items.map(i => ({
      platform: '秀动',
      id: 'showstart_' + i.id,
      name: i.title,
      city: i.cityName || '',
      venue: i.siteName || '',
      date: i.showTime || '',
      price_range: i.price || '待定',
      status: i.soldOut ? '已售罄' : '售票中',
      url: 'https://www.showstart.com/event/' + i.id
    })));
  } catch(e) {
    return JSON.stringify({ error: e.message });
  }
}
"""


def search_showstart_via_browser(keyword):
    """
    秀动搜索：需要浏览器上下文，在 monitor.py 中留空，
    由 cron prompt 中的 browser 工具单独调用并传入结果。
    """
    # 占位：实际在 cron 执行时通过 browser act evaluate 调用
    return []


# ─────────────────────────────────────────────
# 主流程
# ─────────────────────────────────────────────
def main():
    now = datetime.now()
    now_str = now.strftime("%Y-%m-%d %H:%M")

    last_results = load_last_results()
    results_by_artist = {}
    diff_by_artist = {}
    new_data = {}

    # 初始化 CDP tab（秀动+大麦共用一个浏览器上下文）
    cdp_proxy = "http://localhost:3456"
    showstart_tab = None
    cdp_available = False

    try:
        req = urllib.request.Request(f"{cdp_proxy}/health")
        with urllib.request.urlopen(req, timeout=3) as resp:
            cdp_available = True
    except Exception:
        pass  # 静默降级到猫眼 only

    damai_tab = None
    if cdp_available:
        showstart_tab = ensure_showstart_tab(cdp_proxy)
        damai_tab = ensure_damai_tab(cdp_proxy)

    for artist in WATCH_ARTISTS:
        # 猫眼（Python 直调，无需 CDP）
        maoyan = search_maoyan(artist)

        # 大麦（CDP，独立 tab）
        damai = []
        if cdp_available and damai_tab:
            damai = search_damai_via_cdp(artist, damai_tab, cdp_proxy)

        # 秀动（CDP + axios）
        showstart = []
        if cdp_available and showstart_tab:
            showstart = search_showstart_via_cdp(artist, showstart_tab, cdp_proxy)

        combined = maoyan + damai + showstart

        # 去重（按 performanceId，id 字段已包含平台前缀如 maoyan_xxx）
        seen_ids = set()
        deduped = []
        for r in combined:
            rid = r["id"]
            if rid not in seen_ids:
                seen_ids.add(rid)
                deduped.append(r)

        # 城市过滤（WATCH_CITIES 非空时只保留指定城市的演出）
        if WATCH_CITIES:
            deduped = [r for r in deduped if r.get("city", "") in WATCH_CITIES]

        results_by_artist[artist] = deduped
        added, removed = diff_results(artist, deduped, last_results)
        diff_by_artist[artist] = {"added": added, "removed": removed}

        new_data[artist] = {
            "last_check": now.isoformat(),
            "results": deduped
        }

        print(f"  {artist}: {len(deduped)}场在售, 新增{len(added)}场", flush=True)

    # 关闭 CDP tab
    if showstart_tab:
        close_tab(showstart_tab, cdp_proxy)
    if damai_tab:
        close_tab(damai_tab, cdp_proxy)

    # 保存本次结果
    save_results(new_data)

    # 生成并输出报告
    report = format_report(results_by_artist, diff_by_artist, now_str)
    print("\n" + "="*60)
    print(report)
    print("="*60)

    return report


if __name__ == "__main__":
    # 支持命令行指定歌手：python3 monitor.py 陈奕迅 张杰
    if len(sys.argv) > 1:
        WATCH_ARTISTS = sys.argv[1:]
    main()
