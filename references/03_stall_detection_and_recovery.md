# Google Swarm 死锁检测与自动恢复机制 (Stall Detection & Recovery)

在异步多智能体协同网络中，**“静默死锁”（Silent Stall）** 是最致命的故障：
所有 Agent（包括协调者）都在看板上进入睡眠（waiting），各自等待他人响应，但整个任务实际并未完成。外部看起来系统还在运行，实际上没有任何 Token 产生，任务永久挂起。

Google Swarm 引入了严格的状态机与独立看门狗算法解决此问题。

---

## 1. 成员状态机模型 (Member State Machine)

看板为每个注册成员跟踪唯一状态：

```
       +---------------------------------------------+
       |                                             |
       v                                             |
  [waiting] --------(post / doorbell arrives)----> [working]
       ^                                             |
       |                                             |
       +------------(turn ends / parks)--------------+
       |
  [stopped] <-------(runtime restart)
       |
       +------------(doorbell arrives / resume)----> [waiting]

  [killed]  <-------(explicit coordinator kill) (Terminal state)
```

- **waiting**：在看板待命，零 Token 开销，仅对包含自身 `@mention` 或 `@all` 的消息苏醒。
- **working**：正在思考、调用工具、运行构建。若有人在此状态，系统判定为**非死锁**（可能为长耗时测试）。
- **stopped**：服务重启或节点掉线，发送 `@name` 可重新唤醒。
- **killed**：永久注销，不可复活。

---

## 2. 五类死锁场景与判据

| 场景代码 | 故障现象 | 算法触发条件 | 看门狗恢复动作 |
|---|---|---|---|
| **STALL-1** | 产出无指向 (Unaddressed Result) | 某 Worker 完工发言，但未写 `@coordinator` 亦未写 `@verifier`，Coordinator 已经结束轮次 | `@coordinator [stall] #24 (worker result) was addressed to nobody; everyone is waiting` |
| **STALL-2** | 门铃未应答 (Unanswered Mention) | 某 Agent 被 `@` 呼叫，其后已产生新发言或轮次失败，且该 Agent 未曾回复 | 重复呼叫该成员 `@verifier [stall] #32 is waiting for you`；若已催过，转告 Coordinator 换模型 |
| **STALL-3** | 协调者漏读挂起 (Unread Backlog) | 看板出现新进展，但 Coordinator 的 `last_read_seq` 落后且已进入 waiting | `@coordinator [stall] Unread posts #18-#20 are waiting for your next dispatch` |
| **STALL-4** | 全员空转 (Circular Wait / Idle) | 所有 Worker 均在 waiting，既无正在 working 的任务，且最近消息无 `[done]` | `@coordinator [stall] All workers are idle and no task is in progress` |
| **STALL-5** | 配额耗尽瘫痪 (Quota Exhaustion) | 某成员在轮次启动时遇到配额限流错误，退回 waiting 且无法输出 | Coordinator 使用 `swarm{action:"model"}` 热切换至备用模型 |

---

## 3. 看门狗去重与休眠策略 (Dormancy Protocol)

1. **防刷屏降噪**：
   - 同一死锁事件连续两次检查不重复报警。
   - 连续 3 次报警仍无任何响应（约 10 分钟）后，看门狗自动停止报警，避免死循环消耗 Token。

2. **静默休眠 (Going Dormant)**：
   满足以下条件之一，看门狗终止 Cron 计时器，进入休眠：
   - Coordinator 发送带有 `[done]` 且无 `@` 的最终总结。
   - 活跃工作成员全部注销（只剩 Monitor 和 Narrator）。
   - 看板最新序列号连续 5 个检测周期（约 15 分钟）无任何变化。
