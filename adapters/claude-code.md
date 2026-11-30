# Anthropic Claude Code Adapter

## 1. Discovery & Installation Paths

> **Important**: Claude Code scans `~/.claude/skills/` and `.claude/skills/`. It does **not** scan `~/.agents/skills/` by default.

| Scope | Path |
|---|---|
| User global | `~/.claude/skills/google-swarm` |
| Project local | `.claude/skills/google-swarm` |

Install on macOS / Linux / Git Bash:

```bash
mkdir -p ~/.claude/skills
cp -r google-swarm ~/.claude/skills/google-swarm
```

Install on Windows (PowerShell):

```powershell
New-Item -ItemType Directory -Force "$HOME\.claude\skills" | Out-Null
Copy-Item -Recurse "google-swarm" "$HOME\.claude\skills\google-swarm"
```

---

## 2. Optional `CLAUDE.md` Snippet

```markdown
## Multi-Agent Swarm Protocol (google-swarm)
For tasks that split cleanly across independent files or require independent QA verification, load `google-swarm` (`SKILL.md`).
- Coordinator decomposes work with zero file overlap and never writes production code directly.
- Spawn authors via the `Agent` tool with `isolation: "worktree"` (or explicit `git worktree`).
- Track shared state, `#seq` pointers, and `[done]` handoffs via `python scripts/swarm_board.py`.
- Always spawn a read-only verifier `Agent` before merging worktrees and reporting completion.
```

---

## 3. Execution Pattern in Claude Code

1. **Initialize Board & Roster** (via `Bash`):
   ```bash
   python scripts/swarm_board.py init
   python scripts/swarm_board.py roster --add coordinator --role coordinator
   python scripts/swarm_board.py roster --add parser --role worker --brief "Owns src/parser.py"
   python scripts/swarm_board.py roster --add verifier --role verifier --brief "Read-only QA"
   python scripts/swarm_board.py post --from coordinator "@parser Implement src/parser.py and post [done]"
   ```
2. **Spawn Authors in Parallel** (`Agent` tool):
   - Use `isolation: "worktree"` (or create separate `git worktree` directories) so concurrent authors never touch the same working tree.
   - Instruct each `Agent` to read its brief from `swarm_board.py read`, edit only its owned files, commit in its worktree, and run `python scripts/swarm_board.py post --from <name> "@verifier [done] <summary>"` before returning.
3. **Verify & Merge**:
   - Dispatch a read-only verifier `Agent` to inspect `#seq` posts, run the test suite across the worktree branches, and post `@coordinator [done] ...` (or `@<author> <bug>`).
   - Coordinator merges/cherry-picks verified worktree branches back, runs `python scripts/swarm_board.py post --from coordinator "[done] <summary>"`, and cleans up worktrees.
4. **Watchdog**:
   - For long-running or background multi-process workers, run `python scripts/swarm_monitor_cron.py --daemon` in a background `Bash` task, or run `python scripts/swarm_board.py check-stall` between `Agent` waves.
