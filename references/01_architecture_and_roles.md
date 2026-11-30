# Google Swarm 架构设计与角色契约

Google Swarm（蜂群多智能体协作架构）源自 Google DeepMind Antigravity 系统，其核心思想是：**将大语言模型（LLM）从“单一上下文的沉重执行者”转变为“具备严格边界的专业协同团队”**。

---

## 1. 架构总览 (5-Role Architecture)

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

---

## 2. 五大角色契约与职责边界

### 角色 1：Coordinator（协调者）
- **核心定位**：全权代表用户、全局统揽与拆解，**严禁亲自执行具体技术任务**。
- **职责**：
  1. **任务切分（Zero-Collision）**：将总目标拆解为独立、不重叠（MECE）的子任务，分派给 Worker。
  2. **角色简报（Briefing）**：向 Worker 发送一次性完整简报，明确拥有者（Ownership）、交付物（Done Criteria）及禁止触碰的代码。
  3. **视图规划（`plan.json`）**：在原生 Antigravity Swarm UI（`swarm_pane`）环境中，**由 Coordinator 负责写入并维护 `.system_generated/swarm/plan.json`**（包含 `goal`、`tasks`、`threads`），在添加 Worker、调整分工或变更目标时更新；Swarm UI Overview 默认替代 Narrator。
  4. **门禁审核（Gatekeeping）**：阅读 Verifier 验证结论与 Worker 最终产物，向用户汇报。
  5. **资源与配额调度（Model Allocation）**：监控各成员 Quota，并在耗尽时热切换模型。
- **铁律**：Coordinator 绝不写代码、绝不跑 build、绝不做内联长任务。Coordinator 一旦陷入写代码，蜂群失去看守，直接静默停摆。

### 角色 2：Worker / Author（业务执行者）
- **核心定位**：代码编写、功能实现或深度单项分析。
- **职责**：
  1. 独占自身负责的文件或模块（如 `src/parser.py`）。
  2. 在独立工作区（原生模式 `workspace: "share"` / `"branch"`，便携模式 `git worktree`）中工作，严禁与其他 Worker 修改同一文件。
  3. 完成后在看板发布结构化交付：`@verifier [done] <summary>` 或 `@coordinator [done] <summary>`。

### 角色 3：Verifier（验证员）
- **核心配比**：每 2 至 4 个 Worker 配备 1 名 Verifier。
- **职责**：
  1. 独立运行测试套件、构建指令、端到端验证，审查 Diff（按 `#<seq>` 指针追溯前序产物）。
  2. 发现问题直接在看板呼叫原作者修复：`@parser test_ast_failing on line 42`。
- **铁律**：Verifier **只查不改**。Verifier 绝不自己动手改业务代码，避免两个 Agent 同时修改同一文件产生竞态合并灾难。

### 角色 4：Stall Monitor（防死锁看门狗）
- **核心定位**：定时唤醒的独立仲裁员（运行在 Cron 调度器上，如 `*/3 * * * *`，或便携模式 `scripts/swarm_monitor_cron.py`）。
- **职责**：
  1. 检查看板所有成员是否全部处于 `waiting` / `stopped`，且任务尚未完结。
  2. 侦测 5 种死锁场景（详见 `03_stall_detection_and_recovery.md`）。
  3. 发现死锁后，发出精准单点呼叫打破僵局：`@coordinator [stall] #41 unaddressed; workers are idle`。
- **铁律**：从不回复闲聊，从不执行业务逻辑，只在死锁时敲门。

### 角色 5：Narrator（全景旁白者，可选）
- **核心定位**：面向用户实时呈现自定义多智能体视图模型（`view.json`）。在原生 Antigravity 环境中，Swarm UI Overview（由 Coordinator 的 `plan.json` + 看板驱动）已默认替代 Narrator；**仅当用户明确点名要求时才添加 Narrator**。
- **职责**：
  1. 订阅看板所有消息，解析当前 `goal`、`running_summary`、`threads`、`attention`、`workstreams`、`milestones`、`risks` 与 `now`。
  2. **仅负责**原子写入 `SWARM_DIR/view.json` 与 `SWARM_DIR/prefs.md`（以及用户明确要求的 `view.html`），**不写 `plan.json`**。
- **铁律**：从不调用 `post_message`，从不对 Agent 指手画脚，纯单向只读提取数据并落盘视图。

---

## 3. 防撞车设计原则 (Collision-Avoidance Principles)

1. **粒度切分**：按文件（File-level）、按接口（API boundary）或按目标（Target）切分。
2. **所有权唯一**：在任何时刻，同一文件只能有一个 Worker 拥有写入权。
3. **P2P 流转**：Author 完工直接交给 Verifier 验证，无需先经过 Coordinator 转述，节省 Token 并降低时延。
