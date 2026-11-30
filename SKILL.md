---
name: google-swarm
description: Google DeepMind Antigravity multi-agent swarm coordination protocol. Use when coordinating multiple parallel agents on a complex task via a shared message board, strict role separation (Coordinator, Workers, Verifier, Stall Monitor, Narrator), zero-collision file ownership, doorbell mentions (@name), and anti-stall watchdog mechanisms. Supports both native Antigravity runtime tools and standalone portable CLI mode.
metadata:
  author: Google DeepMind Antigravity Team
  version: 2.0.0
  tags: [multi-agent, swarm, coordination, parallel-agents, anti-stall, google-deepmind]
---

# Google Swarm: 企业级多智能体协同协议 (Google Swarm Coordination Protocol)

Google Swarm 是一套由 Google DeepMind Antigravity 团队设计的高性能、抗死锁多智能体（Multi-Agent）并行协同架构。它通过**只追加共享消息看板（Shared Message Board）**、**非重叠文件所有权（Zero-Collision File Ownership）**、**门铃唤醒机制（Doorbell Mentions）**和**独立看门狗算法（Anti-Stall Watchdog）**，彻底消除多 Agent 协同中的串扰、冲突与静默停摆。

---

## 核心原则 (The Swarm Mindset)

### 1. 协调者绝不亲自动手 (Coordinator Does NOT Do Technical Work)
- **Coordinator** 只负责目标拆解、成员简报（Briefing）、进展裁决、配额热切换以及与用户沟通。
- Coordinator 一旦沉迷于写代码、跑构建或长耗时内联执行，就会失去对蜂群的全局监控，导致整个蜂群静默停滞。
- 业务实现归 **Worker**，测试审查归 **Verifier**。

### 2. 看板发言即唤醒门铃 (Doorbells, Never CCs)
- 看板使用全局单调递增序列号（`#seq`）。
- `@name` 是**门铃**，呼叫会立即唤醒对方并消耗一个推理轮次；严禁“为了留存记录”而泛滥 `@`。
- 只有关乎蜂群全局规则或致命阻断时，才允许使用 `@all`。
- 历史结果引用必须使用序号指针（如 `check diff in #14`），严禁大段复制粘贴上下文。

### 3. 严格角色配比与边界 (Role Ratio & Strict Boundaries)
- **Worker (Author)**：独占负责具体文件或模块，各 Worker 之间工作区（`workspace: "share"` 或 `"branch"`）严格隔离，禁止交叉修改同一文件。
- **Verifier**：**每 2 至 4 个 Worker 配备 1 名 Verifier**。Verifier 拥有只读代码与运行测试的权限，发现缺陷直接在看板 `@author` 修复，**Verifier 绝对不亲自修改业务代码**。
- **Stall Monitor**：独立看门狗，运行于定时器（如 Cron 每 3 分钟），在全员等待且任务未完成时，单点发出 `@coordinator [stall]` 告警。
- **Narrator**：全景旁白，负责将看板事实无损提取为 `view.json` / `plan.json`，供前端 UI 实时可视化，从不参与看板讨论。

---

## 协同工作流速查 (Execution Lifecycle)

```
[1. Task Sizing & Decomposition]
       |
       v  (Zero-Collision: 1 worker per file/domain)
[2. Title & Spin up Swarm]
       |
       +--> Add Workers (Authors) with explicit Ownership Briefs
       +--> Add Verifier (1 per 2-4 workers)
       +--> Add Monitor (Anti-Stall Cron Watchdog)
       |
[3. The Execution Loop]
       |
       |--> Coordinator posts briefs to board (@worker)
       |--> Workers execute in isolation -> post completion (@verifier [done])
       |--> Verifiers run test suites -> if error: (@author fix bug)
       |                              -> if pass:  (@coordinator [done])
       |--> Monitor wakes on timer -> if all idle: (@coordinator [stall] alert)
       |
[4. Gatekeeping & Delivery]
       |
       v  (Verifier passes -> Coordinator reviews)
[5. Final Sign-off: post [done] with no @ to silence monitor -> Report to User]
```

---

## 两种运行模式 (Operating Modes)

### 模式 A：原生 Antigravity Swarm 环境

当宿主提供原生 `swarm`、`post_message`、`read_board`、`swarm_wait` 工具时，直接使用内置原语：

1. **命名蜂群**：
   ```json
   swarm{action: "title", title: "Refactor Authentication Engine"}
   ```
2. **派发带边界的 Brief**：
   ```json
   swarm{
     action: "add",
     name: "auth_jwt",
     workspace: "share",
     brief: "You own src/auth/jwt.py. Implement RS256 token verification. When unit tests pass, post '@verifier [done] JWT verification ready #diff'. Do not touch router.py."
   }
   ```
3. **添加验证员与监控者**：
   ```json
   swarm{action: "add", name: "verifier", brief: "You are the QA verifier. Audit PRs and run pytest tests/test_auth.py. Never edit production code. Report bugs to author."}
   swarm{action: "add", name: "monitor", brief: "You are the stall monitor. Load swarm_monitor skill and alert only on deadlocks."}
   ```
4. **轮次监控与等待**：
   ```json
   swarm{action: "status"}
   swarm_wait{since: LAST_SEEN_SEQ, mentions_only: true}
   read_board{since: LAST_SEEN_SEQ}
   ```

### 模式 B：便携式 CLI 环境 (Portable CLI Mode)

在 Claude Code、Codex CLI、Cursor 或外部脚本中，使用内置的 `scripts/swarm_board.py`：

```bash
# 1. 初始化消息总线数据库 (SQLite3，零外部依赖)
python scripts/swarm_board.py init

# 2. 注册协调者与执行成员
python scripts/swarm_board.py roster --add coordinator --role coordinator
python scripts/swarm_board.py roster --add backend --role worker --brief "Owns api/server.py"
python scripts/swarm_board.py roster --add qa --role verifier --brief "Runs integration tests"

# 3. 协调者发送任务门铃
python scripts/swarm_board.py post --from coordinator "@backend Implement OAuth endpoint and post [done]"

# 4. Worker 睡眠等待门铃（毫秒级响应，超时退出）
python scripts/swarm_board.py wait --for backend --since 0 --timeout 60

# 5. Worker 完成后交接给 Verifier
python scripts/swarm_board.py post --from backend "@qa [done] Endpoint implemented in api/server.py"

# 6. 独立看门狗后台检测死锁
python scripts/swarm_board.py check-stall
```

---

## 死锁恢复与配额热切换 (Stall & Quota Recovery Runbook)

### 1. 遭遇 `@coordinator [stall]` 时
当看门狗发来死锁报警时，说明所有成员都已进入休眠且无人在推进：
- **检查 unaddressed 消息**：是否有 Worker 报告完工但漏掉了 `@coordinator`？立即回复该 Worker 并派发下一步。
- **检查门铃阻塞**：是否有成员收到 `@` 却因轮次异常中断而没回复？直接 re-ping 唤醒，或检查其进程是否崩溃。

### 2. 遭遇配额耗尽 (Quota Exhaustion)
在多 Agent 并行运行时，某个 Agent 可能会遇到模型额度耗尽（HTTP 429 / Quota Error）：
- **绝对不要调用 `kill`**：Kill 会彻底抹掉该 Agent 的上下文与对话记忆。
- **使用模型热切换**：
  - 原生环境：`swarm{action: "model", name: "parser", model: "gemini-2.5-pro"}`
  - 该成员会无缝保留全部已读看板记忆和上下文，直接在备用模型上恢复执行。

---

## 交付与收尾门禁 (Completion Checklist)

在宣布蜂群任务结束前，必须完成以下 4 项核验：
1. **测试全绿**：Verifier 必须明确在看板上发布针对全量测试套件的 pass 证据。
2. **工作区合并**：若 Worker 处于独立工作区（`workspace: "branch"`），其改动必须经过 Review 并 Cherry-pick / Merge 回主工作区。
3. **静默看门狗**：Coordinator 在看板发布单行 `[done] <summary>`（**不带任何 @ 符号**），看门狗接收到后会自动注销定时器并进入休眠。
4. **向用户汇报**：汇总各模块 Diff、测试输出与架构决策要点，直接交付用户。
