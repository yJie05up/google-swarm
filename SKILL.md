---
name: google-swarm
description: Cross-host multi-agent swarm coordination protocol for Google Antigravity, DeepSeek Harness (DSH), OpenAI Codex, Anthropic Claude Code, Cursor, Gemini CLI, OpenCode, and generic CLI hosts. Use when coordinating parallel agents on complex tasks via an append-only shared message board, strict role separation (Coordinator, Workers, Verifier, Stall Monitor, optional Narrator), zero-collision file ownership, doorbell mentions (@name), #seq pointers, and anti-stall watchdogs. Trigger on /google-swarm, /swarm (native Antigravity), or parallel multi-agent tasks.
compatibility: "Follows Agent Skills specification. Native Mode requires Antigravity swarm tools (swarm, post_message, read_board, swarm_wait). Portable Mode works on Claude Code, Codex, DSH, Cursor, Gemini CLI, OpenCode, and generic CLI hosts with Python 3.8+ (stdlib only; use py -3 on Windows when needed), terminal access, and optional git worktree for workspace isolation."
metadata:
  author: Google DeepMind Antigravity Team & google-swarm contributors
  version: 2.1.0
  tags: [multi-agent, swarm, coordination, parallel-agents, anti-stall, cross-host]
---

# Google Swarm: 跨宿主多智能体协同协议 (Cross-Host Swarm Coordination Protocol)

Google Swarm 是一套源于 Google DeepMind Antigravity 架构、并遵循 [Agent Skills 规范](https://agentskills.io/specification) 的抗死锁多智能体协同协议。它通过**只追加共享消息看板（Append-Only Message Board）**、**非重叠文件所有权（Zero-Collision File Ownership）**、**门铃唤醒机制（Doorbell Mentions）**与**独立防死锁看门狗（Anti-Stall Watchdog）**，消除多 Agent 协同中的串扰、并发写冲突与静默停摆。

---

## 0. 能力发现与宿主路由 (Capability Discovery & Host Routing)

在发起任何协同动作前，**必须先探测当前宿主环境的真实工具能力**，切勿假设 Antigravity 专有工具名在所有宿主上都存在：

1. **探测原生蜂群原语**：当前会话是否提供 `swarm`、`post_message`、`read_board`、`swarm_wait` 工具？
   - **是** → 进入 **模式 A（原生 Antigravity Swarm）**。
2. **探测宿主子代理与终端能力**：若无原生 `swarm` 工具，宿主是否具备子代理/线程委派能力（如 Claude Code `Agent`、Codex `spawn_agent`/多线程、DSH `subagent`、Cursor/OpenCode 子代理、Gemini CLI `invoke_agent`、非 `/swarm` Antigravity `invoke_subagent`）以及终端执行能力（`py -3`/`python3`/`python`、可选 `git worktree`）？
   - **是** → 进入 **模式 B1（宿主子代理 + 便携看板 `scripts/swarm_board.py` + `git worktree`）**，按需加载对应宿主适配器：
     - Google Antigravity: [`adapters/antigravity.md`](adapters/antigravity.md)
     - Anthropic Claude Code: [`adapters/claude-code.md`](adapters/claude-code.md)
     - OpenAI Codex: [`adapters/codex.md`](adapters/codex.md)
     - DeepSeek Harness (DSH): [`adapters/dsh.md`](adapters/dsh.md)
     - Cursor / Gemini CLI / OpenCode 与全宿主对比：[`references/04_antigravity_vs_portable.md`](references/04_antigravity_vs_portable.md)
3. **仅具备终端多进程 / Shell 能力**：
   - → 进入 **模式 B2（独立 CLI 蜂群 `scripts/swarm_board.py` + `scripts/swarm_monitor_cron.py`）**，参见 [`references/04_antigravity_vs_portable.md`](references/04_antigravity_vs_portable.md)。
4. **既无子代理又无终端权限**：
   - 禁止虚构多智能体执行；如实向用户说明能力缺口，降级为本地顺序执行或请求启用终端/子代理权限。
5. **Worker 工具 / MCP 能力探测与 Pre-Tool Hook 回退守卫（关键）**：
   - **原生 Worker 工具集可能受限**：例如部分 Antigravity 原生 `/swarm` Worker 可能未挂载宿主 MCP 工具（如 `fastsh`），或执行本地命令时触发工作区 pre-tool hook 拦截。
   - **Worker 受阻立即上报，严禁硬扛或绕过 Hook**：Worker 接单后先核对自身实际工具与 MCP 列表；若完成任务所需的 MCP/工具缺失或被 pre-tool hook 拒绝，**禁止**静默等待、盲目死循环重试或试图绕过 hook/沙箱检查，必须第一时间在看板发布：`@coordinator [blocked] missing tool/MCP (<name>) or pre-tool hook block; cannot run <step>.`。
   - **Coordinator 干净回退**：收到工具/MCP 阻断报告后，由 Coordinator 将该切片改派给具备对应 MCP/工具权限的宿主子代理（如 Antigravity `invoke_subagent`、Claude Code `Agent`、Codex `spawn_agent`），并结合 **Portable Mode（`scripts/swarm_board.py`）** 推进，或转由主控端代为处理。

---

## 核心原则 (The Swarm Mindset)

### 1. 协调者绝不亲自动手 (Coordinator Does NOT Do Technical Work)
- **Coordinator** 只负责目标拆解、成员简报（Briefing）、视图规划（原生模式维护 `plan.json`）、进展裁决、配额切换以及向用户汇报。
- Coordinator 一旦沉迷于写代码、跑构建或长耗时内联执行，就会失去对蜂群的监控，导致蜂群静默停摆。
- 业务实现归 **Worker**，测试审查归 **Verifier**。

### 2. 看板发言即唤醒门铃 (Doorbells, Never CCs)
- 看板使用全局单调递增序列号（`#<seq>`）。
- `@name` 是**门铃**，呼叫会立即唤醒目标并消耗一个推理轮次；严禁“为了抄送知会”而滥用 `@`。Peer 间交接（Author ↔ Verifier）只需 `@` 下一步行动者，仅在最终交付或遇阻时 `@coordinator`。
- 只有关乎蜂群全局规则或致命阻断时，才允许使用 `@all`。
- 历史产物一律使用序号指针引用（如 `check #12 and #15`），**严禁使用非序列号伪标签**，也严禁大段复制粘贴上下文。

### 3. 严格角色配比与边界 (Role Ratio & Strict Boundaries)
- **Worker (Author)**：独占负责具体文件或模块，各 Worker 之间工作区（原生模式 `workspace: "share"` / `"branch"`；便携模式 `git worktree`）严格隔离，禁止交叉修改同一文件。
- **Verifier**：**每 2 至 4 个 Worker 配备 1 名 Verifier**。Verifier 拥有只读代码与运行测试的权限，发现缺陷直接在看板 `@<author>` 修复，**Verifier 绝对不亲自修改业务代码**。
- **Stall Monitor**：独立看门狗（原生 `swarm_monitor` 定时 Cron；便携 `scripts/swarm_monitor_cron.py`），在全员等待且任务未完成时，单点发出 `@coordinator [stall]` 告警。
- **Swarm UI Overview (`plan.json`) 与可选 Narrator (`view.json`)**：
  - 在原生 Antigravity Swarm UI（`swarm_pane`）下，**由 Coordinator 写入并维护 `.system_generated/swarm/plan.json`**（包含 `goal`、`tasks`、`threads`），默认替代 Narrator。
  - **Narrator**（`swarm_narrator`）**仅在用户明确要求时添加**，且**只拥有 `SWARM_DIR/view.json`、`SWARM_DIR/prefs.md`（及用户要求的 `view.html`）**，不写 `plan.json`，也绝不调用 `post_message`。

---

## 协同工作流速查 (Execution Lifecycle)

```
[0. Capability Discovery & Host Routing]
       |
       v
[1. Task Sizing & Decomposition] (Zero-Collision: 1 worker per file/domain)
       |
       v
[2. Spin up Swarm & Board]
       +--> Add Workers (isolated workspace / git worktree)
       +--> Add Verifier (1 per 2-4 workers, strictly read-only)
       +--> Add Monitor (Watchdog) + Coordinator writes plan.json (if native UI)
       |
[3. The Execution Loop]
       |--> Workers execute in isolation -> post "@verifier [done] <summary> (see #<seq>)"
       |--> Verifiers run test suites    -> if fail: "@<author> <issue> (#<seq>)"
       |                                 -> if pass: "@coordinator [done] <summary>"
       |--> Monitor wakes on timer       -> if stalled: "@coordinator [stall] #<seq> ..."
       |
[4. Gatekeeping, Merge & Final Sign-off]
       |--> Merge verified worktrees/branches -> post "[done] <summary>" (NO @) -> Report to User
```

---

## 两种运行模式 (Operating Modes)

### 模式 A：原生 Antigravity Swarm 环境

当宿主提供原生 `swarm`、`post_message`、`read_board`、`swarm_wait` 工具时使用（另见 [`adapters/antigravity.md`](adapters/antigravity.md)）：

1. **命名蜂群并派发带边界的 Brief**：
   ```json
   swarm{action: "title", title: "Refactor Authentication Engine"}
   swarm{
     action: "add",
     name: "auth_jwt",
     workspace: "share",
     brief: "You own src/auth/jwt.py. Implement RS256 token verification. Do not touch router.py. When unit tests pass, post '@verifier [done] RS256 verification ready in src/auth/jwt.py'."
   }
   ```
   - **热上下文分叉（`fork`）**：当新成员需要继承某位已有成员（或 `"coordinator"`）的已读文件与推理上下文时，传入 `fork: "<member>"`（或 `fork: "coordinator"`），避免冷启动。
   - **分片批量拉起（`tasks` / `n`）**：当同一角色需要拆分多个同类分片或同质副本时，传入 `tasks: ["slice A", "slice B"]` 或 `n: 3`，单次调用即可生成 `<name>-1`..`<name>-k`；`@<name>` 与 `kill{name:"<name>"}` 面向整组，`@<name>-1` 定向单个副本。
   - **添加 Verifier 与 Monitor**：
     ```json
     swarm{action: "add", name: "verifier", brief: "You are the QA verifier. Audit diffs and run pytest tests/test_auth.py. Never edit production code. Report bugs to @<author> and pass to @coordinator [done]."}
     swarm{action: "add", name: "monitor", brief: "You are this swarm's stall monitor. Load the swarm_monitor skill and follow it. Post only to break a stall."}
     ```
     仅当用户显式点名要求 Narrator（或无 `swarm_pane` 但存在 `swarm_narrator`）时才添加 `narrator`（维护 `view.json` 与 `prefs.md`）。

2. **创建分区频道（`channel`，成员 > 6-8 人或跨多独立领域时）**：
   - 所有成员默认都在 `main`；仅将区域内细粒度沟通放入分区频道，保持 `main` 干净：
     - 创建：`swarm{action: "channel", op: "create", channel: "parser", topic: "lexer and parser"}`
     - 绑定成员：`swarm{action: "add", name: "parser", brief: "...", channels: ["parser"]}`
     - 调整订阅：`swarm{action: "channel", op: "subscribe", channel: "parser", name: "verifier"}` / `op: "unsubscribe"`
     - 查询与归档：`swarm{action: "channel", op: "list"}` / `op: "archive", channel: "parser"`
     - 呼叫整频道：`post_message{text: "@#parser Is the AST API frozen?"}`（禁止 `@#main`，全局广播用 `@all`）；跨频道读取用 `read_board{channel: "parser"}` 或 `read_board{channel: "*"}`。

3. **⚠️ 看板工具延迟一轮到达与首轮收尾规范**：
   - **`post_message`、`read_board`、`swarm_wait` 会在首次调用 `swarm{action: "add"}` 之后的下一轮才注入当前会话。**
   - 因此在**创建蜂群的首轮**：一次性添加所有初始成员（并按 `swarm_pane` 规范写入 `.system_generated/swarm/plan.json`），**不要在首轮寻找看板工具**，直接结束回复。
   - **首轮回复末尾（以及用户询问蜂群进展时）必须单独一行原样输出最新 `add` 或 `status` 返回的 `open_board` 值**；若其为空则不输出，严禁自行编造看板链接或命令。

4. **后续轮次监控与等待**：
   ```json
   swarm{action: "status"}
   swarm_wait{since: LAST_SEEN_SEQ, mentions_only: true}
   read_board{since: LAST_SEEN_SEQ}
   ```

### 模式 B：跨宿主便携模式 (Claude Code / Codex / DSH / Cursor / Gemini CLI / OpenCode / Generic CLI)

在 Claude Code、OpenAI Codex、DSH、Cursor、Gemini CLI、OpenCode 或通用终端中，结合宿主子代理（或并行会话）、`git worktree` 与零依赖 `scripts/swarm_board.py` 执行（详见 [`adapters/`](adapters/) 与 [`references/04_antigravity_vs_portable.md`](references/04_antigravity_vs_portable.md)）。

> **Windows / POSIX Python 兼容**：Windows 环境下若裸 `python` 指向 Microsoft Store 空别名或不可用，统一改用 `py -3`（如 `py -3 scripts/swarm_board.py ...`）；macOS/Linux 使用 `python3`（或已验证为 3.8+ 的 `python`）。

```bash
# 1. 初始化消息总线数据库 (SQLite3，纯 Python 标准库；Windows 可用 py -3 替代 python)
python scripts/swarm_board.py init

# 2. 注册协调者与执行成员
python scripts/swarm_board.py roster --add coordinator --role coordinator
python scripts/swarm_board.py roster --add backend --role worker --brief "Owns api/server.py"
python scripts/swarm_board.py roster --add qa --role verifier --brief "Runs integration tests (read-only)"

# 3. 为并发编辑的 Author 准备隔离工作树
git worktree add .swarm/wt-backend -b swarm/backend

# 4. 协调者发送任务门铃
python scripts/swarm_board.py post --from coordinator "@backend Implement OAuth endpoint in .swarm/wt-backend/api/server.py and post [done]"

# 5. Worker 读取简报或睡眠等待门铃
python scripts/swarm_board.py wait --for backend --since 0 --timeout 60

# 6. Worker 完成后直接交接给 Verifier（引用 #seq）
python scripts/swarm_board.py post --from backend "@qa [done] Endpoint ready on branch swarm/backend (see #1)."

# 7. 独立看门狗检测死锁（或后台运行 scripts/swarm_monitor_cron.py --daemon）
python scripts/swarm_board.py check-stall
```

---

## 死锁恢复与配额热切换 (Stall & Quota Recovery Runbook)

### 1. 遭遇 `@coordinator [stall]` 时
看门狗报警说明全体成员都已进入睡眠且无人在推进：
- **检查 unaddressed 消息**：Worker 报告完工但漏写了 `@coordinator` 或 `@verifier`？立即读取指定 `#<seq>` 并派发下一步。
- **检查门铃阻塞**：成员收到 `@` 后因异常中断未回复？直接 re-ping 唤醒，或检查其是否触发配额上限。

### 2. 遭遇配额耗尽 (Quota Exhaustion)
- **绝对不要调用 `kill`**：`kill` 会永久删除成员并销毁其隔离工作区与上下文记忆。
- **原生环境使用热切换**：`swarm{action: "model", name: "parser", model: "<backup-model>"}`（保留完整对话记忆，从中断处继续）；若换回 Coordinator 同款模型，省略 `model` 字段即可。
- **便携模式**：在对应子代理/会话中更换备用模型后，令其执行 `python scripts/swarm_board.py read --since <last_read_seq> --reader <name>` 接续看板上下文。

---

## 交付与收尾门禁 (Completion Checklist)

在宣布蜂群任务结束前，必须完成以下 4 项核验：
1. **测试全绿**：Verifier 必须在看板发布针对全量相关测试套件的真实通过证据（含 `#<seq>` 指针与实测命令结果）。
2. **工作区合并**：所有处于 `workspace: "share"` / `"branch"` 或 `git worktree` 中的已验证改动必须先合并/Cherry-pick 回目标工作区，再清理临时工作区（`kill` 会永久删除独立工作区）。
3. **静默看门狗**：Coordinator 在看板发布单行 `[done] <summary>`（**不带任何 `@` 符号**），使看门狗自动终止定时器并进入休眠。
4. **向用户汇报**：汇总各模块变更、验证测试结果与遗留风险，直接交付用户。

---

## 按需加载参考文档 (References & Templates)

- 宿主适配器：[`adapters/antigravity.md`](adapters/antigravity.md) | [`adapters/claude-code.md`](adapters/claude-code.md) | [`adapters/codex.md`](adapters/codex.md) | [`adapters/dsh.md`](adapters/dsh.md)
- 角色契约与 `plan.json` / `view.json` 边界：[`references/01_architecture_and_roles.md`](references/01_architecture_and_roles.md)
- 看板协议语法与频道规范：[`references/02_board_protocol_and_syntax.md`](references/02_board_protocol_and_syntax.md)
- 死锁状态机与恢复手册：[`references/03_stall_detection_and_recovery.md`](references/03_stall_detection_and_recovery.md)
- 五宿主能力对照矩阵：[`references/04_antigravity_vs_portable.md`](references/04_antigravity_vs_portable.md)
- 简报与视图 Schema 模板：[`templates/brief_templates.md`](templates/brief_templates.md) | [`templates/plan_template.json`](templates/plan_template.json) | [`templates/view_template.json`](templates/view_template.json)
