# 🎤 Concert Monitor Skill

演唱会/演出票务监控技能 — 自动搜索中国主流票务平台，追踪指定歌手的演出信息，对比历史记录检测新增场次，输出结构化 Markdown 报告。

## 功能特性

- **多平台搜索**：猫眼演出（主力）、大麦网、秀动，三平台交叉覆盖
- **静默容错**：大麦/秀动不可用时自动降级到猫眼 only，用户无感
- **增量对比**：每次运行与上次结果比较，标记新增场次
- **配置化监控列表**：`artists.json` 管理关注歌手，支持通过对话动态增删
- **命令行一次性查询**：`python3 monitor.py 陈奕迅 张杰` 临时查任意歌手
- **零外部依赖**：纯 Python 标准库（urllib, json, os, datetime）

## 目录结构

```
concert-monitor-skill/
├── SKILL.md              # 技能定义文件（触发条件、执行步骤、管理指引）
├── README.md             # 本文件
└── scripts/
    ├── monitor.py        # 监控主脚本
    ├── artists.json      # 监控歌手列表（可编辑）
    └── last_results.json # 上次运行结果（自动生成，用于增量对比）
```

## 快速开始

### 直接运行

```bash
cd scripts
python3 monitor.py              # 使用 artists.json 中的默认歌手
python3 monitor.py 陈奕迅 周杰伦  # 临时指定歌手
```

### 修改监控列表

编辑 `scripts/artists.json`：

```json
["张震岳", "周杰伦", "陈奕迅"]
```

### 输出示例

```
🎤 演唱会监控播报 · 2026-04-17 20:30
关注歌手：张震岳、周杰伦

**张震岳** · 共 3 场在售

| 平台 | 演出名称 | 城市/场馆 | 日期 | 票价 | 状态 |
|------|---------|---------|------|------|------|
| 猫眼演出 | [张震岳巡回演唱会-广州站](https://show.maoyan.com/detail/...) | 广州体育馆 | 2026.04.18 | ¥380-980 | 售票中 |

**周杰伦** · 共 2 场在售
...
```

## 平台技术细节

| 平台 | 接入方式 | 可靠性 | 备注 |
|------|---------|--------|------|
| 猫眼演出 | HTTP API 直调 | ⭐⭐⭐ 稳定 | `m.dianping.com/myshow/ajax/` 接口，无需登录 |
| 大麦网 | CDP Proxy + Chrome | ⭐ 不稳定 | 需本地运行 Chrome 调试端口 + CDP Proxy |
| 秀动 | CDP Proxy + axios | ⭐ 不稳定 | 需在秀动页面上下文中执行，依赖 Nuxt axios 实例 |

> 大麦和秀动需要 [CDP Proxy](https://github.com/nicepkg/cdp-proxy) 和以 `--remote-debugging-port=9222` 启动的 Chrome。如果不具备这些条件，脚本会静默降级到猫眼 only 模式。

## 适用的智能体框架

本 Skill 遵循 **Cola Skill 规范**（YAML frontmatter + Markdown body + scripts 目录），同时兼容以下主流 AI Agent 框架：

### 原生支持

| 框架 | 兼容方式 |
|------|---------|
| **[Cola](https://github.com/nicepkg/cola)** | 原生 Skill 格式，放入 `~/.cola/skills/` 即可自动发现和加载 |
| **[OpenClaw / Claude Desktop](https://github.com/nicepkg/openclaw)** | 同 Cola 格式，直接兼容 |

### 可适配

| 框架 | 适配方式 |
|------|---------|
| **[Claude Code](https://docs.anthropic.com/en/docs/claude-code)** | 将 SKILL.md 内容作为 `CLAUDE.md` 或项目指令文件，`scripts/monitor.py` 作为可调用工具 |
| **[Cursor / Windsurf](https://cursor.sh)** | 将 SKILL.md 放入 `.cursor/rules/` 或 `.windsurfrules`，脚本通过终端工具执行 |
| **[Cline](https://github.com/cline/cline)** | 将 SKILL.md 内容写入 `.clinerules`，脚本通过 `execute_command` 工具运行 |
| **[LangChain / LangGraph](https://langchain.com)** | `monitor.py` 可封装为 `Tool`，SKILL.md 作为 tool description |
| **[AutoGPT / AutoGen](https://github.com/Significant-Gravitas/AutoGPT)** | `monitor.py` 注册为 agent function，SKILL.md 作为 system prompt 补充 |
| **[Dify](https://dify.ai)** | `monitor.py` 封装为"工具节点"，SKILL.md 描述作为工具说明 |
| **通用 LLM Agent** | 核心逻辑在 `monitor.py`（零依赖 Python 脚本），任何能执行 shell 命令的 Agent 均可直接调用 |

### 核心可移植性

Skill 的所有业务逻辑封装在 `scripts/monitor.py` 中，仅依赖 Python 标准库，不绑定任何特定 Agent 平台的 API 或工具。这意味着：

- ✅ 任何能运行 `python3 monitor.py` 的环境都能使用
- ✅ SKILL.md 是标准 Markdown，可转换为任何框架的指令格式
- ✅ 输入（artists.json）和输出（stdout markdown）都是通用格式

## 环境要求

- **必需**：Python 3.8+（标准库即可，零外部依赖）
- **可选**：CDP Proxy + Chrome（启用大麦/秀动搜索）

## License

MIT
