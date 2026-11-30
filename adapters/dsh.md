# DeepSeek Harness (DSH) Adapter

## 1. Discovery & Installation Paths

| Scope | Path |
|---|---|
| User global | `~/.dsh/skills/google-swarm` or `~/.agents/skills/google-swarm` |
| Project local | `.dsh/skills/google-swarm` or `.agents/skills/google-swarm` |

Install on macOS / Linux:

```bash
mkdir -p ~/.dsh/skills
cp -r google-swarm ~/.dsh/skills/google-swarm
```

Install on Windows (PowerShell):

```powershell
New-Item -ItemType Directory -Force "$HOME\.dsh\skills" | Out-Null
Copy-Item -Recurse "google-swarm" "$HOME\.dsh\skills\google-swarm"
```

> **Avoid duplicate installs**: Deploying `google-swarm` into both `.dsh/skills/` and `.agents/skills/` (or user + project) can cause override priority ambiguity. Keep one canonical copy per environment.

---

## 2. Optional DSH Instruction Snippet

```markdown
## Multi-Agent Swarm Protocol (google-swarm)
For parallelizable implementation, research, or audit tasks, evaluate `google-swarm`:
- Keep the coordinator focused on decomposition, briefing, verification gating, and integration.
- Isolate parallel code authors with `git worktree` and non-overlapping file ownership.
- Coordinate via `python scripts/swarm_board.py` (`post`, `read`, `wait`, `check-stall`) using `#seq` references and `@name` doorbells.
```

---

## 3. Execution Pattern in DSH

1. **Discover Host Capabilities**:
   - Verify whether the active DSH preset provides subagent delegation tools and shell access (`python3 --version` / `python --version`, `git --version`).
2. **Initialize Shared Board**:
   ```bash
   export SWARM_BOARD_DIR="$(pwd)/.swarm"
   python scripts/swarm_board.py init
   python scripts/swarm_board.py roster --add coordinator --role coordinator
   python scripts/swarm_board.py roster --add author_1 --role worker --brief "Owns src/feature_a/"
   python scripts/swarm_board.py roster --add verifier --role verifier --brief "Runs tests & audits diffs"
   ```
3. **Run Subagents with Isolated Worktrees**:
   - Create one `git worktree` per editing author (`git worktree add .swarm/wt-author-1 -b swarm/author-1`).
   - Brief each DSH subagent with its `SWARM_BOARD_DIR`, worktree path, file ownership, and completion post format (`@verifier [done] ...`).
4. **Verify, Stall-Check & Land**:
   - Run `python scripts/swarm_board.py check-stall` (or `swarm_monitor_cron.py --daemon` for persistent worker pools).
   - Dispatch the read-only Verifier subagent to test the worktree changes and report to `@coordinator`.
   - Merge verified branches, post `[done] <summary>` (no `@`), and clean up `.swarm` temporary worktrees.
