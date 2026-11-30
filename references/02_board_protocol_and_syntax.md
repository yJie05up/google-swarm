# Google Swarm 看板协议与消息规范 (Board Protocol & Syntax)

Google Swarm 采用单向递增序列号（#seq）的只追加（Append-Only）消息看板进行通信。所有成员遵循严格的句法契约。

---

## 1. 核心消息原语与通信原则

### A. 门铃原则 (Doorbells, Never CCs)
- 在 Swarm 中，`@name` **是唤醒门铃，不是抄送通知**。
- 每次 `@name` 会唤醒对应的 Agent 并消耗一个独立推理轮次（Turn）。
- **原则**：只在需要对方采取行动时使用 `@name`；严禁为了“让对方知道”而无脑 `@` 全员。
- 只有关乎全局生死存亡的规则变更或接口锁定时，才使用 `@all`。

### B. 序号引用 (Pointer References, Never Copy-Paste)
- 严禁将前一个 Worker 的几千字输出复制粘贴给下一个 Worker。
- 一律使用序列号指针：`@verifier verify diff against #14 and #18`。
- Agent 通过 `read_board{since: 13, limit: 1}` 按需调阅历史记录，极大节省全局上下文与 Token。

---

## 2. 标准协议语法速查

| 语法格式 | 发送方 | 接收方 | 含义与行为 |
|---|---|---|---|
| `@worker-name <instruction>` | Coordinator / Peer | 单个 Worker | 派发或流转具体子任务，唤醒指定目标 |
| `@peer [done] <summary>` | Worker / Verifier | 下游 Peer / Coordinator | 标志阶段或最终任务完成，携带简要差异总结 |
| `@coordinator [stall] <reason>` | Monitor | Coordinator | 看门狗告警：蜂群全体静默死锁，呼叫协调者出面打破 |
| `@#channel <message>` | 任意成员 | 频道所有订阅者 | 分区呼叫，唤醒该频道全部在线成员，不干扰主频道 |
| `Screenshot: <abs_path> \| <desc>` | Worker (UI) | Narrator / UI | 视觉成果上报，自动加入前端时间线 |

---

## 3. 分区频道设计 (Channel Partitioning)

当 Swarm 成员超过 6-8 人或存在互不相干的业务域时，开启 Channel 机制：

- `main`：全员默认存在，只承载跨区域协同、Coordinator 重大决策与最终成果交付。
- `#feature-x`：业务域私有频道，内部迭代（如 Author 与 Verifier 对账）在私有频道展开，外部成员睡眠不受干扰。
- 引用跨频道信息：直接在任何频道呼叫 `@#feature-x <query>`。

---

## 4. 典型端到端时序图 (Sequence Flow)

```
Coordinator          Worker (parser)       Verifier (qa)          Stall Monitor
    |                      |                    |                       |
    |-- 1. @parser brief ->|                    |                       |
    |   (owns parser.py)   |                    |                       |
    |                      |-- 2. Run coding    |                       |
    |                      |   and local tests  |                       |
    |                      |                    |                       |
    |                      |-- 3. @qa [done] -->|                       |
    |                      |   code ready #2    |                       |
    |                      |                    |-- 4. Run full suite   |
    |                      |                    |   and edge-case tests |
    |                      |                    |                       |
    |<------------------------------------------|-- 5. @coordinator     |
    |                                                  [done] all pass! |
    |                                                                   |
    |-- 6. [done] Deliver to user ------------------------------------->|
                                                                   (stops watchdog)
```
