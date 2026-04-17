---
name: concert-monitor-skill
description: >
  Monitor concert/show ticket availability for specified artists across Chinese ticketing platforms
  (Maoyan, Damai, Showstart). Searches for live performances, compares with previous results to
  detect new listings, and outputs a formatted markdown report. Use when the user asks to "check
  concerts", "monitor shows", "演唱会监控", "查演唱会", "查票", "有没有新演出", or when a
  scheduled cron task triggers concert monitoring.
---

# Concert Monitor

Search Chinese ticketing platforms for live concert listings and report results in a structured markdown format.

## Overview

The monitoring script (`scripts/monitor.py`) handles all data fetching, deduplication, diffing, and report formatting. It searches three platforms:

- **Maoyan (猫眼演出)** — direct HTTP API, always available, primary data source
- **Damai (大麦网)** — optional, requires CDP Proxy + Chrome debug port
- **Showstart (秀动)** — optional, requires CDP Proxy + page-level axios context

Damai and Showstart silently degrade — if CDP Proxy is unavailable or either platform times out, the script continues with Maoyan data only. No error messages are shown to the user for platform failures.

## Execution Steps

### 1. Pre-flight checks

Before running the monitor script, verify infrastructure:

```bash
# Check CDP Proxy
curl -s http://localhost:3456/health

# If not running, start it (requires Chrome with remote debugging on port 9222)
node ~/.cola/.agents/skills/web-access/scripts/cdp-proxy.mjs &
sleep 3
```

If CDP Proxy cannot start or Chrome debug port is not available, proceed anyway — the script will fall back to Maoyan-only mode.

### 2. Run the monitor

```bash
cd <skill-dir>/scripts && python3 monitor.py
```

The script reads the watched artist list from its `WATCH_ARTISTS` variable (default: `["张震岳", "周杰伦"]`).

To monitor different artists in a one-off run:

```bash
python3 monitor.py 陈奕迅 张杰
```

### 3. Output the report

The script prints a complete markdown report to stdout. Relay it to the user **exactly as printed** — do not rewrite, summarize, or restructure. The format is:

```
🎤 演唱会监控播报 · {datetime}
关注歌手：{artist1}、{artist2}

**{artist1}** · 共 N 场在售

| 平台 | 演出名称 | 城市/场馆 | 日期 | 票价 | 状态 |
|------|---------|---------|------|------|------|
| ... | [...](url) | ... | ... | ... | ... |

**{artist2}**：三平台均无在售演出，持续监控中。
```

Key rules:
- Output the markdown table as-is, never convert to prose
- Each artist gets its own section
- New listings since last check are flagged with ⚡
- If an artist has zero results: "{artist}：三平台均无在售演出，持续监控中。"

## State Management

- Results are persisted to `scripts/last_results.json` (auto-managed by the script)
- Each run compares against the previous run to detect new/removed listings
- No manual state management needed

## Managing the Watched Artist List

The watched artist list lives in `scripts/artists.json` — a simple JSON array of names:

```json
["张震岳", "周杰伦"]
```

When the user asks to add or remove an artist (e.g. "把陈奕迅加到监控列表", "不用监控张震岳了"):

1. Read `<skill-dir>/scripts/artists.json`
2. Add or remove the requested name
3. Write back the updated array
4. Confirm the change to the user, show the current full list

The script also accepts command-line arguments for one-off searches without modifying the config:

```bash
python3 monitor.py 陈奕迅 张杰
```

## Troubleshooting

- **Damai/Showstart return 0 results**: Usually means CDP Proxy or Chrome isn't running. Check `curl -s http://localhost:3456/health` and `curl -s http://localhost:9222/json/version`.
- **HTTP 500 on tab creation**: The target site may be blocking automated access. This is intermittent — the next run usually works. Maoyan results are unaffected.
- **"CDP Proxy 不可用" in output**: Script is running in degraded mode (Maoyan only). Start CDP Proxy if full coverage is needed.
