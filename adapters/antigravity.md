# Google Antigravity Adapter

## 1. Discovery & Installation Paths

| Scope | Path |
|---|---|
| User (Antigravity config) | `~/.gemini/config/skills/google-swarm` |
| User (shared Agent Skills) | `~/.agents/skills/google-swarm` |
| Project / Workspace | `.agents/skills/google-swarm` |

Install on Windows (PowerShell):

```powershell
Copy-Item -Recurse "google-swarm" "$HOME\.gemini\config\skills\google-swarm"
```

Install on macOS / Linux:

```bash
mkdir -p ~/.gemini/config/skills
cp -r google-swarm ~/.gemini/config/skills/google-swarm
```

> Avoid keeping two differing copies in both `~/.gemini/config/skills/google-swarm` and `.agents/skills/google-swarm`; keep one canonical version.

---

## 2. Optional `GEMINI.md` Snippet

Add to `~/.gemini/GEMINI.md` if you want Antigravity to evaluate `google-swarm` proactively on parallelizable tasks:

```markdown
## Parallel Swarm Coordination
When a task splits into 2+ independent files, modules, or review streams, evaluate `google-swarm` before executing sequentially.
- If native `swarm` tools (`swarm`, `post_message`, `read_board`, `swarm_wait`) are loaded, run Native Mode.
- Otherwise use `invoke_subagent` (or terminal workers) backed by `scripts/swarm_board.py`.
```

---

## 3. Native Tool Mapping

| Swarm Concept | Native Antigravity Primitive | Notes |
|---|---|---|
| Spawn / Manage | `swarm` (`title`, `add`, `status`, `models`, `model`, `kill`, `channel`) | Supports `workspace: "share"` / `"branch"`, `fork`, `tasks`, `n` |
| Message Board | `post_message`, `read_board`, `swarm_wait` | Arrives one turn after the first `swarm{action:"add"}` |
| UI Link | `open_board` field from `add` / `status` | Output verbatim on its own line at end of creation turn |
| Overview (`plan.json`) | Coordinator (`swarm_pane`) | Written to `<appData>/brain/<coord_conv_id>/.system_generated/swarm/plan.json` |
| View Model (`view.json`) | Optional Narrator (`swarm_narrator`) | Only add if explicitly requested; owns `view.json` and `prefs.md` only |
| Watchdog | `swarm_monitor` (`schedule` + `manage_task`) | Daemon cron `*/3 * * * *`; silenced by un-addressed `[done]` |

---

## 4. Worker Tool/MCP Capability Probe & Hook Guard (Critical)

Native `/swarm` workers in Antigravity can start with a narrower toolset than the parent conversation—for example, lacking host MCP servers (such as `fastsh`)—or may hit workspace pre-tool hooks that deny direct PowerShell/Bash calls in favor of MCP routing.

1. **Worker Turn-1 Probe**: Before starting long edits or commands, every worker must check whether required tools/MCPs are present and permitted in its own session.
2. **Report Blockers Immediately — Never Stall or Bypass Hooks**: If an essential MCP/tool is missing or a pre-tool hook blocks execution, the worker must **NOT** sit idle, spin blind retries, or try to bypass hooks/sandbox rules. Post immediately on the board and yield:
   ```text
   @coordinator [blocked] missing MCP/tool (<name>) or pre-tool hook block on <subtask>; need reassignment.
   ```
3. **Coordinator Clean Fallback**: When a task requires host MCP tools that native `/swarm` workers lack (or hits worker hook restrictions), reassign that task slice to an MCP-capable host subagent via `invoke_subagent` (paired with **Portable Mode** `scripts/swarm_board.py` if board coordination is still required), or have an MCP-capable agent execute that specific step rather than letting native workers stall.

---

## 5. Non-`/swarm` Fallback

In regular Antigravity chats where `/swarm` tools (`swarm`, `post_message`, `read_board`, `swarm_wait`) are not injected, fall back to **Portable Mode** (on Windows, prefer `py -3` if bare `python` hits the Store alias or is missing):

1. Initialize the SQLite board: `py -3 scripts/swarm_board.py init` (or `python3` on POSIX)
2. Spawn subagents via `invoke_subagent` with isolated file ownership (`Workspace: "branch"` / `"share"`, or `git worktree` for parallel code edits). Note: verify whether spawned subagents inherit required MCPs before delegating MCP-bound tasks.
3. Have workers post `[done]` (or `[blocked]`) and read `#seq` references via `scripts/swarm_board.py`.
