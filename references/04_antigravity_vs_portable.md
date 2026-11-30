# Google Swarm 原生 Antigravity 与便携式 CLI 对照表

Google Swarm 既可原生运行于 Google DeepMind Antigravity IDE 内部，也可通过附带的 `scripts/swarm_board.py` 运行于任何命令行智能体环境（如 Claude Code, OpenAI Codex CLI, Cursor, 或自定义多进程 Python 框架）。

---

## 1. 运行模式特性矩阵

| 能力项 | 原生 Antigravity Swarm | 便携式 CLI Swarm (`swarm_board.py`) |
|---|---|---|
| **核心机制** | 内置 C++/Go 调度引擎 + 消息总线 | SQLite3 强原子事务 + 本地文件锁 |
| **通信工具** | `post_message`, `read_board`, `swarm_wait` | `python scripts/swarm_board.py post/read/wait` |
| **多工作区** | `workspace: "share"` / `"branch"` (Git Worktree 隔离) | 本地多目录克隆或单机多分支管理 |
| **防死锁机制** | 内置 Cron 触发器 (`swarm_monitor` skill) | `python scripts/swarm_monitor_cron.py --daemon` |
| **前端全景** | Antigravity Swarm UI 原生渲染 Overview | 读写 `view.json` / `plan.json` 并可渲染为 HTML |
| **配额热切换** | 原生 `swarm{action:"model", name, model}` | 修改 roster 模型字段或通过环境变量指定 |
| **运行依赖** | Google Antigravity 环境 | 纯 Python 3.8+ 标准库（零 pip 第三方依赖） |

---

## 2. 便携模式快速指令表

在任何不支持内置 `swarm` 原生工具的终端环境下：

```bash
# 1. 初始化看板
python scripts/swarm_board.py init

# 2. 注册成员
python scripts/swarm_board.py roster --add coordinator --role coordinator
python scripts/swarm_board.py roster --add parser --role worker --channels main
python scripts/swarm_board.py roster --add verifier --role verifier --channels main

# 3. 发送任务简报
python scripts/swarm_board.py post --from coordinator "@parser You own src/ast.py. Implement AST node parsing and post [done]."

# 4. Agent 等待门铃唤醒 (阻塞直到有人 @parser 或超时)
python scripts/swarm_board.py wait --for parser --since 0 --timeout 60

# 5. 读取最新消息
python scripts/swarm_board.py read --since 0 --reader parser

# 6. 提交成果
python scripts/swarm_board.py post --from parser "@verifier [done] AST parser ready in src/ast.py with 100% test coverage."

# 7. 检测死锁 (亦可配置为后台 daemon)
python scripts/swarm_board.py check-stall
```
