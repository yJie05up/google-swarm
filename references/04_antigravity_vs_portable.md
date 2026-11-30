# Google Swarm 五大宿主环境对照矩阵 (Cross-Host Matrix)

Google Swarm 遵循 [Agent Skills Specification](https://agentskills.io/specification)，将协调协议与底层执行原语解耦：
- 在具备原生 Swarm 工具的 **Google Antigravity**（`/swarm` 会话）中，直接使用内置工具；
- 在 **Claude Code**、**OpenAI Codex**、**DeepSeek Harness (DSH)** 以及**通用 CLI 宿主**中，通过宿主原生子代理/会话能力 + `scripts/swarm_board.py`（SQLite3）+ `git worktree` 对等落地。

各宿主详细部署与片段请见 [`adapters/`](../adapters/) 目录。

---

## 1. 五宿主能力与原语对照矩阵

| 能力维度 | Google Antigravity（原生 `/swarm`） | Anthropic Claude Code | OpenAI Codex | DeepSeek Harness (DSH) | Generic CLI / 通用宿主 |
|---|---|---|---|---|---|
| **Skill 发现路径（用户级）** | `~/.gemini/config/skills/google-swarm`（或 `~/.agents/skills/`） | `~/.claude/skills/google-swarm`（不默认扫 `.agents`） | `~/.agents/skills/google-swarm` | `~/.dsh/skills/google-swarm` 或 `~/.agents/skills/google-swarm` | 视宿主扫描路径或显式读取 `SKILL.md` |
| **Skill 发现路径（项目级）** | `.agents/skills/google-swarm` | `.claude/skills/google-swarm` | `.agents/skills/google-swarm` | `.dsh/skills/google-swarm` 或 `.agents/skills/google-swarm` | 项目内任意约定目录 |
| **成员拉起（Spawning）** | `swarm{action:"add"}`（支持 `fork`、`tasks`/`n` 分片） | `Agent` 工具（支持并行调用与 `isolation:"worktree"`） | Codex Subagent / 多线程或并行 CLI 会话 | DSH Subagent / 多会话委派 | 多终端进程 / Shell 后台任务 / 自定义脚本 |
| **共享看板与门铃** | 内置 `post_message` / `read_board` / `swarm_wait`（首轮 `add` 后下一轮出现） | `Bash` 调用 `python scripts/swarm_board.py`（`init`/`post`/`read`/`wait`） | 终端调用 `python scripts/swarm_board.py` | 终端调用 `python scripts/swarm_board.py` | 终端调用 `python scripts/swarm_board.py` |
| **工作区隔离** | `workspace:"share"` / `"branch"`（默认 `inherit`） | `Agent` `isolation:"worktree"` 或 `git worktree` | `git worktree add` | `git worktree add` | `git worktree add` 或独立克隆目录 |
| **分区频道** | `swarm{action:"channel"}`（`create`/`subscribe`/`unsubscribe`/`list`/`archive`）与 `@#channel` | `swarm_board.py post --channel` / `read --channel` / `@#channel` | 同左 | 同左 | 同左 |
| **防死锁看门狗** | 内置 `swarm_monitor` + `schedule` / `manage_task` | `swarm_monitor_cron.py --daemon` 或轮次间 `check-stall` | `swarm_monitor_cron.py --daemon` 或定期 `check-stall` | `swarm_monitor_cron.py --daemon` 或定期 `check-stall` | `python scripts/swarm_monitor_cron.py --daemon` |
| **全景视图 / 进度** | Coordinator 写 `plan.json`（`swarm_pane`）；可选 Narrator 写 `view.json` | Coordinator 汇总看板状态，可选落盘 `plan.json` / `view.json` | 同左 | 同左 | 同左 |
| **配额热切换** | `swarm{action:"model", name, model}` 保留上下文切换 | 换用备用模型重新派发 `Agent` 并令其 `read --since` 接续 | 切换线程/会话模型并从 `#seq` 续跑 | 切换子代理模型并从 `#seq` 续跑 | 修改启动参数后从 `last_read_seq` 续跑 |
| **外部依赖** | Antigravity IDE / CLI 运行时 | Claude Code + Python 3.8+（零第三方包）+ Git | Codex + Python 3.8+（零第三方包）+ Git | DSH + Python 3.8+（零第三方包）+ Git | Python 3.8+（纯标准库） |

---

## 2. 便携模式通用 CLI 速查表

在所有非原生环境（以及普通 Antigravity 非 `/swarm` 会话）中，统一使用零依赖 `scripts/swarm_board.py`：

```bash
# 1. 初始化看板（支持 --dir 或环境变量 SWARM_BOARD_DIR 指定目录）
python scripts/swarm_board.py init

# 2. 注册成员
python scripts/swarm_board.py roster --add coordinator --role coordinator
python scripts/swarm_board.py roster --add parser --role worker --channels main --brief "Owns src/ast.py"
python scripts/swarm_board.py roster --add verifier --role verifier --channels main --brief "Read-only QA"

# 3. 发送任务门铃
python scripts/swarm_board.py post --from coordinator "@parser Implement AST parsing in src/ast.py and post [done]."

# 4. 等待门铃唤醒（阻塞直到有人 @parser 或超时）
python scripts/swarm_board.py wait --for parser --since 0 --timeout 60

# 5. 读取最新消息（自动推进 reader 的 last_read_seq）
python scripts/swarm_board.py read --since 0 --reader parser

# 6. 提交成果给 Verifier
python scripts/swarm_board.py post --from parser "@verifier [done] AST parser ready in src/ast.py (see #1)."

# 7. 检测死锁（或启动守护进程 scripts/swarm_monitor_cron.py --daemon）
python scripts/swarm_board.py check-stall
```
