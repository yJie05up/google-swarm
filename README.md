# Google Swarm: Cross-Host Multi-Agent Coordination Protocol
# Google Swarm：跨宿主多智能体协同协议与工具包

<div align="center">

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python: 3.8+](https://img.shields.io/badge/Python-3.8%2B-green.svg)](https://www.python.org/)
[![Hosts: Antigravity | Claude Code | Codex | DSH](https://img.shields.io/badge/Hosts-Antigravity%20%7C%20Claude%20Code%20%7C%20Codex%20%7C%20DSH-orange.svg)]()
[![Spec: Agent Skills](https://img.shields.io/badge/Spec-Agent%20Skills-4285F4.svg)](https://agentskills.io/specification)

[English](#english) | [中文说明](#chinese)

</div>

---

<a name="english"></a>
## 🌐 English Documentation

### 1. Overview
**Google Swarm** is a cross-host multi-agent coordination protocol and zero-dependency Python toolkit originated from the Google DeepMind Antigravity architecture and compliant with the [Agent Skills specification](https://agentskills.io/specification). It runs seamlessly on **Google Antigravity**, **Anthropic Claude Code**, **OpenAI Codex**, **DeepSeek Harness (DSH)**, and generic CLI hosts, solving three major failure modes in parallel agent workloads:
1. **Context Explosion**: Uncontrolled CC-ing and copy-pasting causing exponential token waste.
2. **Concurrent Race Collisions**: Multiple agents editing the same files simultaneously.
3. **Silent Stalls & Deadlocks**: All agents parking in idle states waiting on each other with no wake-up trigger.

By combining an **append-only shared message board**, **zero-collision file ownership**, **doorbell wake-up mentions**, and an **independent anti-stall watchdog**, Google Swarm keeps parallel agent swarms reliable and deterministic.

---

### 2. Architecture & The 5-Role Model

```
                 +-------------------+
                 |       User        |
                 +---------+---------+
                           |
                           v
                 +-------------------+
                 |    Coordinator    | -------------------> [plan.json] (Swarm UI Overview)
                 +---+-----+-----+---+ <--------------------+
                     |     |     |                          |
       +-------------+     |     +-------------+            |
       v                   v                   v            |
+--------------+    +--------------+    +--------------+    |
| Worker 1     |    | Worker 2     |    | Verifier     |    |
| (Feature A)  |    | (Feature B)  |    | (QA & Tests) |    |
+-------+------+    +-------+------+    +-------+------+    |
        |                   |                   |           |
        +-------------+     |     +-------------+           |
                      v     v     v                         |
          =======================================           |
          SHARED MESSAGE BOARD (Append-only seq)            |
          =======================================           |
                 ^                      ^                   |
                 |                      |                   |
        +--------+-------+     +--------+-------+           |
        | Narrator (opt) |     | Stall Monitor  | ----------+
        | (view.json)    |     | (Anti-Deadlock)| (Wake on stall)
        +----------------+     +----------------+
```

| Role | Core Mandate | Strict Boundary |
|---|---|---|
| **Coordinator** | Task decomposition, initial brief dispatch, `plan.json` Overview maintenance (`swarm_pane`), milestone evaluation, quota model switching, user reporting. | **NEVER write code or run builds directly.** Writing code blinds the coordinator and causes the swarm to stall. |
| **Worker (Author)** | Autonomous implementation of scoped modules in isolated workspaces (`share`/`branch` or `git worktree`). | Owns designated files exclusively. Never touches files outside assigned scope. |
| **Verifier (QA)** | End-to-end testing, linting, test suite execution, diff auditing via `#<seq>` refs. Ratio: 1 verifier per 2–4 workers. | **Strictly read-only.** If bugs are found, post to author: `@<author> <issue>`. Never fix code directly. |
| **Stall Monitor** | Scheduled watchdog (Cron `*/3 * * * *` or `swarm_monitor_cron.py`). Inspects member states; rings the agent who can break deadlocks. | Never executes technical tasks. Silent during normal operation; speaks only to break a stall. |
| **Narrator (Optional)** | Only added when explicitly requested (Swarm UI Overview replaces it by default). Atomically updates **only** `view.json` and `prefs.md` (not `plan.json`). | Never calls `post_message`. Zero noise injected into agent conversation loops. |

---

### 3. Core Principles

- **Capability Discovery First**: Inspect the host's real tools before running — choose Native Antigravity Mode (`swarm` tools) or Portable Mode (host subagents + `scripts/swarm_board.py` + `git worktree`).
- **Doorbells, Never CCs (`@name`)**: `@name` wakes the agent and consumes a turn. Peer handoffs (`author <-> verifier`) mention only the next peer; use `@all` only for global rules or critical blockers.
- **Pointer Referencing (`#<seq>`)**: Reference earlier outputs strictly by board sequence number (`@verifier check #12 and #15`), never unnumbered pseudo-tags and never copy-pasting verbose logs.
- **Zero-Collision Partitioning**: Each author works in an isolated workspace (`workspace: "share"` / `"branch"` or `git worktree`). Two agents editing the same file is an architectural failure.
- **Anti-Stall Watchdog**: Detects unaddressed deliverables, unanswered mentions, unread backlogs, circular idle states, and quota exhaustion.

---

### 4. Directory Structure

```
google-swarm/
├── SKILL.md                               # Core skill instructions (Agent Skills spec + Capability Discovery)
├── README.md                              # Bilingual comprehensive documentation (EN & ZH)
├── LICENSE                                # MIT License
├── .gitignore                             # Ignore rules for SQLite DBs, Python cache, and env files
├── adapters/
│   ├── antigravity.md                     # Google Antigravity adapter (~/.gemini/config/skills & GEMINI.md)
│   ├── claude-code.md                     # Anthropic Claude Code adapter (~/.claude/skills & Agent + worktree)
│   ├── codex.md                           # OpenAI Codex adapter (~/.agents/skills & AGENTS.md)
│   └── dsh.md                             # DeepSeek Harness (DSH) adapter (~/.dsh/skills & subagents)
├── scripts/
│   ├── swarm_board.py                     # Standalone message board CLI (Zero-dependency Python + SQLite)
│   ├── swarm_monitor_cron.py              # Anti-stall watchdog script & daemon runner
│   └── test_swarm_board.py                # Unit & integration test suite
├── references/
│   ├── 01_architecture_and_roles.md       # Detailed 5-role contracts & plan.json vs view.json boundaries
│   ├── 02_board_protocol_and_syntax.md    # Board protocol grammar, #seq pointers, and channel routing
│   ├── 03_stall_detection_and_recovery.md # Anti-stall state machine & quota recovery runbook
│   └── 04_antigravity_vs_portable.md      # 5-host capability comparison matrix
└── templates/
    ├── brief_templates.md                 # Ready-to-use brief prompts & plan.json guidance
    ├── plan_template.json                 # Swarm UI Overview schema (owned by Coordinator)
    └── view_template.json                 # Swarm Narrator view model schema (owned by optional Narrator)
```

---

### 5. Quick Start (Portable CLI & Cross-Host Mode)

Run in any terminal or pair with host subagents (`Agent` in Claude Code, Codex threads, DSH subagents):

```bash
# 1. Initialize message board database (zero-dependency SQLite3)
python scripts/swarm_board.py init

# 2. Register swarm members
python scripts/swarm_board.py roster --add coordinator --role coordinator
python scripts/swarm_board.py roster --add parser --role worker --brief "Owns src/ast.py"
python scripts/swarm_board.py roster --add verifier --role verifier --brief "Runs pytest suite"

# 3. Isolate parallel editing authors via git worktree
git worktree add .swarm/wt-parser -b swarm/parser

# 4. Coordinator dispatches task to worker
python scripts/swarm_board.py post --from coordinator "@parser Implement AST module in .swarm/wt-parser/src/ast.py and post [done]"

# 5. Worker waits for doorbell (or reads brief)
python scripts/swarm_board.py wait --for parser --since 0 --timeout 60

# 6. Worker delivers output directly to Verifier
python scripts/swarm_board.py post --from parser "@verifier [done] AST parser ready on branch swarm/parser (see #1)."

# 7. Check swarm stall health (or run swarm_monitor_cron.py --daemon)
python scripts/swarm_board.py check-stall
```

---

### 6. Anti-Stall & Quota Hot-Swapping

- **Breaking Stalls**: When `@coordinator [stall]` arrives, read the cited `#<seq>` messages and immediately dispatch next steps to the idle worker, re-ping unanswered mentions, or hot-swap stalled models.
- **Quota Hot-Swapping**: If an agent hits quota limits (HTTP 429), **never call `kill`** (which deletes conversation memory and any `share`/`branch` workspace).
  - In **Native Mode**: `swarm{action: "model", name: "parser", model: "backup-model"}` preserves full conversation history and resumes seamlessly.
  - In **Portable Mode**: Respawn the worker subagent on a backup model and instruct it to run `python scripts/swarm_board.py read --since <last_read_seq> --reader <name>` to resume from the board.

---

### 7. Installation & Cross-Host Deployment

Choose the target path for your host (detailed instructions and instruction-file snippets live in [`adapters/`](adapters/)):

#### Google Antigravity (User Global / Workspace)
```powershell
# Windows (PowerShell) - User Global
Copy-Item -Recurse "google-swarm" "$HOME\.gemini\config\skills\google-swarm"
```
```bash
# macOS / Linux - User Global or Project
mkdir -p ~/.gemini/config/skills && cp -r google-swarm ~/.gemini/config/skills/google-swarm
# Or project-scoped:
mkdir -p .agents/skills && cp -r google-swarm .agents/skills/google-swarm
```
See [`adapters/antigravity.md`](adapters/antigravity.md).

#### Anthropic Claude Code (`~/.claude/skills/` — does not scan `~/.agents/skills/` by default)
```bash
mkdir -p ~/.claude/skills && cp -r google-swarm ~/.claude/skills/google-swarm
# Or project-scoped:
mkdir -p .claude/skills && cp -r google-swarm .claude/skills/google-swarm
```
See [`adapters/claude-code.md`](adapters/claude-code.md).

#### OpenAI Codex (`~/.agents/skills/` or `.agents/skills/`)
```bash
mkdir -p ~/.agents/skills && cp -r google-swarm ~/.agents/skills/google-swarm
# Or project-scoped:
mkdir -p .agents/skills && cp -r google-swarm .agents/skills/google-swarm
```
See [`adapters/codex.md`](adapters/codex.md).

#### DeepSeek Harness / DSH (`~/.dsh/skills/` or `~/.agents/skills/`)
```bash
mkdir -p ~/.dsh/skills && cp -r google-swarm ~/.dsh/skills/google-swarm
# Or project-scoped (avoid duplicating in both .dsh/skills and .agents/skills):
mkdir -p .dsh/skills && cp -r google-swarm .dsh/skills/google-swarm
```
See [`adapters/dsh.md`](adapters/dsh.md).

---

### 8. License & Acknowledgments
Released under the **MIT License** (see [`LICENSE`](LICENSE)). Core swarm protocol and concepts originated from the **Google DeepMind Antigravity Team**.

---

<br><hr><br>

<a name="chinese"></a>
## 🇨🇳 中文说明文档

### 1. 概述与核心定位
**Google Swarm** 是一套源自 Google DeepMind Antigravity 架构、并遵循 [Agent Skills 规范](https://agentskills.io/specification) 的跨宿主多智能体并行协同协议与零依赖工具包。它可直接运行于 **Google Antigravity**、**Anthropic Claude Code**、**OpenAI Codex**、**DeepSeek Harness (DSH)** 及通用 CLI 宿主，专门解决多智能体协同中的三大顽疾：
1. **上下文爆炸（Context Explosion）**：无节制的抄送与上下文复制粘贴导致 Token 消耗呈指数级膨胀。
2. **并发写冲突（Race Collisions）**：多个 Agent 同时编辑同一批代码文件，造成合并灾难与静默覆盖。
3. **静默死锁与停摆（Silent Stalls）**：所有智能体（包括协调者）因互相等待而陷入休眠，缺乏外部唤醒导致永久挂起。

通过 **只追加共享消息看板（Shared Board）**、**非重叠文件所有权（Zero-Collision）**、**门铃唤醒机制（Doorbells）** 与 **独立防死锁看门狗（Anti-Stall Watchdog）**，Google Swarm 为多 Agent 并行任务提供高可靠、可验证的编排闭环。

---

### 2. 五大角色契约与职责分工

```
                 +-------------------+
                 |       用户        |
                 +---------+---------+
                           |
                           v
                 +-------------------+
                 |    Coordinator    | -------------------> [plan.json] (Swarm UI Overview)
                 +---+-----+-----+---+ <--------------------+
                     |     |     |                          |
       +-------------+     |     +-------------+            |
       v                   v                   v            |
+--------------+    +--------------+    +--------------+    |
| Worker 1     |    | Worker 2     |    | Verifier     |    |
| (模块 A 实现)|    | (模块 B 实现)|    | (测试与门禁) |    |
+-------+------+    +-------+------+    +-------+------+    |
        |                   |                   |           |
        +-------------+     |     +-------------+           |
                      v     v     v                         |
          =======================================           |
          SHARED MESSAGE BOARD (只追加序列号看板)   |
          =======================================           |
                 ^                      ^                   |
                 |                      |                   |
        +--------+-------+     +--------+-------+           |
        | Narrator(可选) |     | Stall Monitor  | ----------+
        | (view.json)    |     | (防死锁看门狗) | (死锁唤醒)
        +----------------+     +----------------+
```

| 角色 | 核心职责 | 绝对红线 (Strict Boundaries) |
|---|---|---|
| **Coordinator（协调者）** | 任务无冲突切分、初始简报派发、维护 `plan.json`（`swarm_pane` 视图）、里程碑验收、配额模型热切换、汇报用户。 | **绝不亲自写代码、跑构建或做耗时执行。** 协调者一旦陷入技术执行，蜂群失去看守必将停摆。 |
| **Worker / Author（业务执行）** | 在隔离工作区（`share`/`branch` 或 `git worktree`）内针对指定文件或模块进行独立实现。 | 独占自身负责的文件，严禁修改指定范围外的公共或他人代码。 |
| **Verifier（验证门禁）** | 运行测试套件、构建检查、按 `#<seq>` 审查 Diff。配比：每 2 至 4 个 Worker 配备 1 名 Verifier。 | **严格只读，只查不改。** 发现 Bug 必须在看板呼叫原作者 `@<author> <issue>`，绝不自己动手改。 |
| **Stall Monitor（看门狗）** | 挂载于定时器（Cron `*/3 * * * *` 或 `swarm_monitor_cron.py`）。监控全员状态；仅在全员等待且任务未完结时报警。 | 从不执行业务代码。正常运转期间绝对保持静默，只在死锁时精准呼叫突破口。 |
| **Narrator（全景旁白，可选）** | 仅在用户明确要求时添加（默认已被 Swarm UI Overview 替代）。单向原子更新 **仅限** `view.json` 与 `prefs.md`（不写 `plan.json`）。 | 严禁调用 `post_message`。不向 Agent 消息总线输入任何闲聊干扰。 |

---

### 3. 核心设计原则

- **能力发现先行 (Capability Discovery First)**：启动前先探测当前宿主的真实工具——原生 Antigravity 使用 `swarm` 原语，其余宿主使用子代理 + `scripts/swarm_board.py` + `git worktree`。
- **门铃原则，拒绝无脑抄送 (Doorbells, Never CCs)**：`@name` 是**唤醒门铃**，每次呼叫都会消耗对方一个推理轮次。Peer 间交接（Author ↔ Verifier）只呼叫下一步行动者；严禁滥用 `@all`。
- **序号指针引用 (#seq Pointers)**：前置上下文一律使用全局序列号指针引用（如 `@verifier check #12 and #15`），**严禁使用非序列号伪标签**，杜绝跨轮次大段复制粘贴。
- **零冲突切分 (Zero-Collision)**：每个 Author 在独立工作区（`workspace: "share"`/`"branch"` 或 `git worktree`）中作业。两名 Worker 修改同一文件属于架构缺陷。
- **自动防死锁 (Anti-Stall Watchdog)**：自动捕获无指向产出、未应答门铃、积压未读、全员空转与配额耗尽等 5 类典型死锁。

---

### 4. 目录结构全览

```
google-swarm/
├── SKILL.md                               # 智能体核心规范（Agent Skills 标准 + 能力发现路由）
├── README.md                              # 中英双语完整文档（严格对称 1-8 节）
├── LICENSE                                # MIT 开源许可证
├── .gitignore                             # SQLite 数据库、Python 缓存与环境文件忽略规则
├── adapters/
│   ├── antigravity.md                     # Google Antigravity 宿主适配指南
│   ├── claude-code.md                     # Anthropic Claude Code 宿主适配指南
│   ├── codex.md                           # OpenAI Codex 宿主适配指南
│   └── dsh.md                             # DeepSeek Harness (DSH) 宿主适配指南
├── scripts/
│   ├── swarm_board.py                     # 独立共享消息看板引擎 CLI（纯 Python 标准库 + SQLite 事务）
│   ├── swarm_monitor_cron.py              # 防死锁看门狗后台守护脚本
│   └── test_swarm_board.py                # 单元测试与验证套件
├── references/
│   ├── 01_architecture_and_roles.md       # 5 大角色契约与 plan.json / view.json 权属边界
│   ├── 02_board_protocol_and_syntax.md    # 看板协议语法、门铃与频道分区规范
│   ├── 03_stall_detection_and_recovery.md # 静默死锁状态机算法与配额热切换 Runbook
│   └── 04_antigravity_vs_portable.md      # 五大宿主能力对照矩阵
└── templates/
    ├── brief_templates.md                 # 标准化任务启动简报与 plan.json 指引
    ├── plan_template.json                 # Swarm UI Overview 规划契约模板（Coordinator 维护）
    └── view_template.json                 # Swarm Narrator 实时视图模型模板（可选 Narrator 维护）
```

---

### 5. 快速上手操作（便携 CLI 与跨宿主模式）

可在任意终端直接执行，或搭配宿主子代理（Claude Code `Agent`、Codex 线程、DSH 子代理）协同运行：

```bash
# 1. 初始化看板数据库（零外部依赖 SQLite3）
python scripts/swarm_board.py init

# 2. 注册成员
python scripts/swarm_board.py roster --add coordinator --role coordinator
python scripts/swarm_board.py roster --add parser --role worker --brief "Owns src/ast.py"
python scripts/swarm_board.py roster --add verifier --role verifier --brief "Runs pytest suite"

# 3. 为并发编辑的 Author 隔离 git worktree
git worktree add .swarm/wt-parser -b swarm/parser

# 4. 协调者发送任务门铃
python scripts/swarm_board.py post --from coordinator "@parser Implement AST module in .swarm/wt-parser/src/ast.py and post [done]"

# 5. Worker 等待门铃唤醒（或读取简报）
python scripts/swarm_board.py wait --for parser --since 0 --timeout 60

# 6. Worker 完成后直接交接给 Verifier
python scripts/swarm_board.py post --from parser "@verifier [done] AST parser ready on branch swarm/parser (see #1)."

# 7. 检测死锁状态（或后台运行 swarm_monitor_cron.py --daemon）
python scripts/swarm_board.py check-stall
```

---

### 6. 防死锁与配额热切换

- **打破死锁**：收到 `@coordinator [stall]` 后，按告警引用的 `#<seq>` 读取看板，立即向空闲 Worker 派发下一步、催促未应答门铃或热切换受阻模型。
- **配额热切换**：若某成员遇到 API 配额耗尽（HTTP 429），**严禁调用 `kill`**（会永久销毁对话记忆与独立工作区）。
  - **原生模式**：使用 `swarm{action: "model", name: "parser", model: "backup-model"}` 保留全部上下文无缝续跑。
  - **便携模式**：使用备用模型拉起接替子代理，并令其执行 `python scripts/swarm_board.py read --since <last_read_seq> --reader <name>` 接续看板记忆。

---

### 7. 安装与多宿主部署指南

请根据当前使用的宿主选择对应目录安装（各宿主详细配置片段与调用约定见 [`adapters/`](adapters/)）：

#### Google Antigravity（全局 / 工作区）
```powershell
# Windows (PowerShell) - 用户全局
Copy-Item -Recurse "google-swarm" "$HOME\.gemini\config\skills\google-swarm"
```
```bash
# macOS / Linux - 用户全局或当前项目
mkdir -p ~/.gemini/config/skills && cp -r google-swarm ~/.gemini/config/skills/google-swarm
# 或项目工作区：
mkdir -p .agents/skills && cp -r google-swarm .agents/skills/google-swarm
```
详见 [`adapters/antigravity.md`](adapters/antigravity.md)。

#### Anthropic Claude Code（`~/.claude/skills/`，默认不扫描 `~/.agents/skills/`）
```bash
mkdir -p ~/.claude/skills && cp -r google-swarm ~/.claude/skills/google-swarm
# 或项目级：
mkdir -p .claude/skills && cp -r google-swarm .claude/skills/google-swarm
```
详见 [`adapters/claude-code.md`](adapters/claude-code.md)。

#### OpenAI Codex（`~/.agents/skills/` 或 `.agents/skills/`）
```bash
mkdir -p ~/.agents/skills && cp -r google-swarm ~/.agents/skills/google-swarm
# 或项目级：
mkdir -p .agents/skills && cp -r google-swarm .agents/skills/google-swarm
```
详见 [`adapters/codex.md`](adapters/codex.md)。

#### DeepSeek Harness / DSH（`~/.dsh/skills/` 或 `~/.agents/skills/`）
```bash
mkdir -p ~/.dsh/skills && cp -r google-swarm ~/.dsh/skills/google-swarm
# 或项目级（避免在 .dsh/skills 与 .agents/skills 同时部署重复副本）：
mkdir -p .dsh/skills && cp -r google-swarm .dsh/skills/google-swarm
```
详见 [`adapters/dsh.md`](adapters/dsh.md)。

---

### 8. 许可证与致谢
本项目基于 **MIT License** 开源（详见 [`LICENSE`](LICENSE)）。核心架构与协同思想源自 **Google DeepMind Antigravity Team**。
