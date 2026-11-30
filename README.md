# Google Swarm: Enterprise Multi-Agent Coordination Protocol
# Google Swarm：企业级多智能体协同协议与工具包

<div align="center">

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python: 3.8+](https://img.shields.io/badge/Python-3.8%2B-green.svg)](https://www.python.org/)
[![Platform: Cross-Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20%7C%20Linux-orange.svg)]()
[![Architecture: Google DeepMind Antigravity](https://img.shields.io/badge/Architecture-Google%20DeepMind%20Antigravity-4285F4.svg)]()

[English](#english) | [中文说明](#chinese)

</div>

---

<a name="english"></a>
## 🌐 English Documentation

### 1. Overview
**Google Swarm** is an enterprise-grade multi-agent coordination architecture originated from the Google DeepMind Antigravity system. It addresses three major failure modes in real-world multi-agent systems:
1. **Context Explosion**: Uncontrolled CC-ing of conversation turns leading to exponential token waste.
2. **Concurrent Race Collisions**: Multiple agents simultaneously editing the same files or code regions.
3. **Silent Stalls & Deadlocks**: All agents entering idle/sleep states waiting on each other with no incoming trigger.

By combining an **append-only shared message board**, **zero-collision file ownership**, **doorbell wake-up mentions**, and an **independent anti-stall watchdog**, Google Swarm provides rock-solid orchestration for parallel agent workloads.

---

### 2. Architecture & The 5-Role Model

```
                 +-------------------+
                 |       User        |
                 +---------+---------+
                           |
                           v
                 +-------------------+
                 |    Coordinator    | <--------------------+
                 +---+-----+-----+---+                      |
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
        | Narrator       |     | Stall Monitor  | ----------+
        | (View Model)   |     | (Anti-Deadlock)| (Wake on stall)
        +----------------+     +----------------+
```

| Role | Core Mandate | Strict Boundary |
|---|---|---|
| **Coordinator** | Task decomposition, initial brief dispatch, milestone evaluation, quota model switching, user reporting. | **NEVER write code or run builds directly.** Writing code blinds the coordinator and causes the swarm to stall. |
| **Worker (Author)** | Autonomous implementation of scoped modules. | Owns designated files exclusively. Never touches files outside assigned scope. |
| **Verifier (QA)** | End-to-end testing, linting, test suite execution, diff auditing. Ratio: 1 verifier per 2–4 workers. | **Strictly read-only.** If bugs are found, post immediately to author: `@[author] fix #issue`. Never fix code directly. |
| **Stall Monitor** | Scheduled watchdog (Cron `*/3 * * * *`). Inspects member states; rings the specific agent who can break deadlocks. | Never executes technical tasks. Silent during normal operation; speaks only to break a stall. |
| **Narrator** | Reads the board atomically and updates `view.json` / `plan.json` for live UI visualization. | Never calls `post_message`. Zero noise injected into agent conversation loops. |

---

### 3. Core Principles

- **Doorbells, Never CCs (`@name`)**: `@name` is an active doorbell that wakes the agent and consumes a turn. Mention only who needs to act next. Use `@all` only for catastrophic blockers or global interface locks.
- **Pointer Referencing (`#seq`)**: Reference earlier context by sequence number (`@verifier inspect #12 and #15`). Never copy-paste verbose outputs across turns.
- **Zero-Collision Partitioning**: Each author works in an isolated directory or branch (`workspace: "share"` / `"branch"`). Two agents in the same file is an architectural failure.
- **Anti-Stall Watchdog**: Automatically resolves unaddressed deliverables, unanswered mentions, unread backlogs, and quota exhaustion.

---

### 4. Directory Structure

```
google-swarm/
├── SKILL.md                          # Main skill instructions (Antigravity & Agent Skills specification)
├── README.md                         # Bilingual comprehensive documentation
├── scripts/
│   ├── swarm_board.py                # Standalone message board engine (Zero-dependency Python + SQLite)
│   ├── swarm_monitor_cron.py         # Anti-stall watchdog script & daemon runner
│   └── test_swarm_board.py           # Verification & unit test suite (100% pass)
├── references/
│   ├── 01_architecture_and_roles.md  # Detailed 5-role design contracts & responsibilities
│   ├── 02_board_protocol_and_syntax.md # Board protocol grammar, pointers, and channel routing
│   ├── 03_stall_detection_and_recovery.md # Anti-stall state machine & quota recovery runbook
│   └── 04_antigravity_vs_portable.md # Antigravity runtime vs portable standalone CLI comparison
└── templates/
    ├── brief_templates.md            # Ready-to-use brief prompts for Worker, Verifier, Monitor, Narrator
    ├── plan_template.json            # Swarm UI Overview schema
    └── view_template.json            # Swarm Narrator view model schema
```

---

### 5. Quick Start (Portable CLI Mode)

You can run Google Swarm in any terminal or integrate it into any AI harness (Claude Code, OpenAI Codex, Cursor, LangChain, AutoGen):

```bash
# 1. Initialize message board database
python scripts/swarm_board.py init

# 2. Register swarm members
python scripts/swarm_board.py roster --add coordinator --role coordinator
python scripts/swarm_board.py roster --add parser --role worker --brief "Owns src/ast.py"
python scripts/swarm_board.py roster --add verifier --role verifier --brief "Runs pytest suite"

# 3. Coordinator dispatches task to worker
python scripts/swarm_board.py post --from coordinator "@parser Implement AST module in src/ast.py and post [done]"

# 4. Worker sleeps on board waiting for mention (doorbell)
python scripts/swarm_board.py wait --for parser --since 0 --timeout 60

# 5. Worker delivers output directly to Verifier
python scripts/swarm_board.py post --from parser "@verifier [done] AST parser ready in src/ast.py with 10 unit tests."

# 6. Check swarm stall health
python scripts/swarm_board.py check-stall
```

---

### 6. Anti-Stall & Quota Hot-Swapping

- **Breaking Stalls**: When `@coordinator [stall]` arrives, read the cited `#seq` messages and immediately dispatch next steps to the idle worker or re-ping unanswered mentions.
- **Quota Hot-Swapping**: If an agent exhausts its API quota (HTTP 429), **never call `kill`** (which destroys memory). Instead, hot-swap its model (`swarm{action: "model", name: "parser", model: "backup-model"}`). The member retains full board history and resumes instantly.

---

<br><hr><br>

<a name="chinese"></a>
## 🇨🇳 中文说明文档

### 1. 概述与核心定位
**Google Swarm** 是一套源自 Google DeepMind Antigravity 的企业级多智能体（Multi-Agent）并行协同架构与工具协议。它专门解决多智能体协同中的三大顽疾：
1. **上下文爆炸（Context Explosion）**：无节制的抄送导致 Token 消耗呈指数级膨胀。
2. **并发写冲突（Race Collisions）**：多个 Agent 同时编辑同一批代码文件，造成合并灾难与代码静默覆盖。
3. **静默死锁与停摆（Silent Stalls）**：所有智能体（包括调度者）因都在等待对方而陷入睡眠，系统缺乏外部事件驱动而无限期挂起。

Google Swarm 通过 **只追加共享消息看板（Shared Board）**、**非重叠文件所有权（Zero-Collision）**、**门铃唤醒机制（Doorbells）** 与 **独立防死锁看门狗（Anti-Stall Watchdog）**，构建高可用、高并发、抗死锁的多智能体执行引擎。

---

### 2. 五大角色契约与职责分工

```
                 +-------------------+
                 |       用户        |
                 +---------+---------+
                           |
                           v
                 +-------------------+
                 |    Coordinator    | <--------------------+
                 +---+-----+-----+---+                      |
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
        | Narrator       |     | Stall Monitor  | ----------+
        | (全景旁白视图) |     | (防死锁看门狗) | (死锁唤醒)
        +----------------+     +----------------+
```

| 角色 | 核心职责 | 绝对红线 (Strict Boundaries) |
|---|---|---|
| **Coordinator（协调者）** | 任务无冲突切分、初始简报派发、里程碑验收、配额模型热切换、汇报用户。 | **绝不亲自写代码、跑构建或做耗时执行。** 协调者一旦陷入技术执行，蜂群失去看守必将停摆。 |
| **Worker / Author（业务执行）** | 针对指定文件或模块进行独立高质量开发与实现。 | 独占自身负责的文件，严禁修改指定范围外的公共或他人代码。 |
| **Verifier（验证门禁）** | 运行全量测试套件、构建检查、Diff 代码审计。配比：每 2 至 4 个 Worker 配备 1 名 Verifier。 | **严格只读，只查不改。** 发现 Bug 必须在看板呼叫原作者 `@author fix #line`，绝不自己动手改。 |
| **Stall Monitor（看门狗）** | 挂载于定时器（Cron `*/3 * * * *`）。监控全员状态；仅在全员等待且任务未完成时敲门报警。 | 从不执行业务代码。正常运转期间绝对保持静默，只在死锁时精准呼叫突破口。 |
| **Narrator（全景旁白）** | 单向原子更新 `view.json` / `plan.json`，供前端 UI 实时渲染看板与时间线。 | 严禁调用 `post_message`。不向 Agent 消息总线输入任何闲聊干扰。 |

---

### 3. 核心设计原则

- **门铃原则，拒绝无脑抄送 (Doorbells, Never CCs)**：`@name` 是**唤醒门铃**，每次呼叫都会消耗对方一个完整的推理轮次。只呼叫下一步执行人；严禁滥用 `@all`。
- **序号指针引用 (#seq Pointers)**：前置上下文一律使用全局序列号指针引用（如 `@verifier check #12 and #15`），杜绝跨轮次大段复制粘贴上下文。
- **零冲突切分 (Zero-Collision)**：每个 Author 在独立的工作区分支（`workspace: "share"` 或 `"branch"`）中作业。两名 Worker 修改同一文件属于架构设计缺陷。
- **自动防死锁 (Anti-Stall Watchdog)**：自动捕获无指向产出、未应答门铃、积压未读和配额耗尽等 5 种典型死锁场景。

---

### 4. 目录结构全览

```
google-swarm/
├── SKILL.md                          # 智能体核心规范（遵循 Antigravity & Agent Skills 标准）
├── README.md                         # 中英双语完整文档
├── scripts/
│   ├── swarm_board.py                # 独立共享消息看板引擎 CLI（纯 Python 标准库 + SQLite 事务）
│   ├── swarm_monitor_cron.py         # 防死锁看门狗后台守护脚本
│   └── test_swarm_board.py           # 单元测试与验证套件（100% 测试通过）
├── references/
│   ├── 01_architecture_and_roles.md  # 详细 5 大角色契约与职责边界
│   ├── 02_board_protocol_and_syntax.md # 看板协议语法、门铃与频道分区规范
│   ├── 03_stall_detection_and_recovery.md # 静默死锁状态机算法与配额热切换 Runbook
│   └── 04_antigravity_vs_portable.md # 原生 Antigravity 工具与便携 CLI 对照矩阵
└── templates/
    ├── brief_templates.md            # 标准化任务启动简报模板（Author / Verifier / Monitor / Narrator）
    ├── plan_template.json            # Swarm UI Overview 规划契约模板
    └── view_template.json            # Swarm Narrator 实时视图模型模板
```

---

### 5. 快速上手操作（便携 CLI 模式）

可在任何终端、脚本或智能体框架中直接执行：

```bash
# 1. 初始化看板数据库
python scripts/swarm_board.py init

# 2. 注册成员
python scripts/swarm_board.py roster --add coordinator --role coordinator
python scripts/swarm_board.py roster --add parser --role worker --brief "Owns src/ast.py"
python scripts/swarm_board.py roster --add verifier --role verifier --brief "Runs pytest suite"

# 3. 协调者发送任务门铃
python scripts/swarm_board.py post --from coordinator "@parser Implement AST module in src/ast.py and post [done]"

# 4. Worker 睡眠等待门铃（毫秒级响应）
python scripts/swarm_board.py wait --for parser --since 0 --timeout 60

# 5. Worker 完成后直接交接给 Verifier
python scripts/swarm_board.py post --from parser "@verifier [done] AST parser ready in src/ast.py with 10 unit tests."

# 6. 检测死锁状态
python scripts/swarm_board.py check-stall
```

---

### 6. 安装与部署指南

#### 安装到 Google Antigravity 全局技能库：
```powershell
Copy-Item -Recurse "google-swarm" "$HOME\.gemini\config\skills\google-swarm"
```

#### 安装到当前项目工作区：
```bash
mkdir -p .agents/skills/
cp -r google-swarm .agents/skills/google-swarm
```

---

### 7. 许可证与致谢 (License)
本项目基于 **MIT License** 开源。核心架构与思想源自 **Google DeepMind Antigravity Team**。
