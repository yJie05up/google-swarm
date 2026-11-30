# OpenAI Codex Adapter

## 1. Discovery & Installation Paths

| Scope | Path |
|---|---|
| User global | `~/.agents/skills/google-swarm` |
| Project local | `.agents/skills/google-swarm` |

Install on macOS / Linux:

```bash
mkdir -p ~/.agents/skills
cp -r google-swarm ~/.agents/skills/google-swarm
```

Install on Windows (PowerShell):

```powershell
New-Item -ItemType Directory -Force "$HOME\.agents\skills" | Out-Null
Copy-Item -Recurse "google-swarm" "$HOME\.agents\skills\google-swarm"
```

---

## 2. Optional `AGENTS.md` Snippet

```markdown
## Multi-Agent Swarm Protocol (google-swarm)
When a task splits into 2+ independent modules or benefits from separated author/verifier passes, evaluate `google-swarm`.
- Enforce strict zero-collision file ownership per worker (use `git worktree` for parallel code edits).
- Use `python scripts/swarm_board.py` as the shared append-only board (`init`, `roster`, `post`, `read`, `wait`, `check-stall`).
- Never let the verifier edit production code; route defects back to `@<author>` by `#seq`.
```

---

## 3. Execution Pattern in Codex

1. **Capability Check**:
   - Check whether the current Codex session exposes native subagent/thread tools and whether terminal/git worktree commands are permitted.
   - Confirm Python 3.8+ is available: `python --version` (or `python3 --version`).
2. **Board & Worktree Setup**:
   ```bash
   python scripts/swarm_board.py init
   python scripts/swarm_board.py roster --add coordinator --role coordinator
   python scripts/swarm_board.py roster --add worker_a --role worker --brief "Owns module_a/"
   python scripts/swarm_board.py roster --add verifier --role verifier --brief "Read-only QA"
   git worktree add ../wt-worker-a -b swarm/worker-a
   ```
3. **Dispatch & Synchronize**:
   - Pass each worker's scoped brief (owned files, forbidden files, target worktree path, board DB path via `--dir` or `SWARM_BOARD_DIR`, and handoff target).
   - If Codex threads run asynchronously, workers can block on `python scripts/swarm_board.py wait --for <name> --since <seq> --timeout 60` or post `[done]` directly before thread completion.
4. **Watchdog & Completion**:
   - Run `python scripts/swarm_board.py check-stall` (or `python scripts/swarm_monitor_cron.py --daemon` for long runs).
   - After Verifier posts `@coordinator [done]`, merge verified worktree branches, post un-addressed `[done] <summary>`, and remove temporary worktrees (`git worktree remove`).
