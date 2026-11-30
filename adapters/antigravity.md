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

## 4. Non-`/swarm` Fallback

In regular Antigravity chats where `/swarm` tools (`swarm`, `post_message`, `read_board`, `swarm_wait`) are not injected, fall back to **Portable Mode**:

1. Initialize the SQLite board: `python scripts/swarm_board.py init`
2. Spawn subagents via `invoke_subagent` with isolated file ownership (or `git worktree` for parallel code edits).
3. Have workers post `[done]` and read `#seq` references via `scripts/swarm_board.py`.
