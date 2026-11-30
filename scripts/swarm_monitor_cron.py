#!/usr/bin/env python3
"""
Google Swarm Stall Monitor Daemon / Scheduled Script
Acts as the independent stall watchdog (Role: 'monitor'):
- Periodically checks the shared board
- Runs detect_stall logic
- Posts anti-stall alert (@coordinator [stall] or @member [stall]) when a deadlock occurs
- Persists alert state in SQLite metadata for deduplication, 3-alert cap, and dormancy
"""

import sys
import os
import time
import json

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from swarm_board import get_db_path, init_db, detect_stall, post_message, get_roster

MAX_ALERTS_PER_STALL = 3
REPOST_AFTER_TICKS = 3
MAX_IDLE_TICKS = 5


def get_meta(conn, key, default=None):
    cursor = conn.cursor()
    cursor.execute("SELECT value FROM metadata WHERE key = ?", (key,))
    row = cursor.fetchone()
    return row[0] if row else default


def set_meta(conn, key, value):
    with conn:
        conn.execute(
            """
            INSERT INTO metadata (key, value) VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """,
            (key, str(value)),
        )


def _get_board_state_sig(conn):
    cursor = conn.cursor()
    cursor.execute("SELECT MAX(seq) FROM messages")
    row = cursor.fetchone()
    head_seq = row[0] if row and row[0] else 0
    roster = get_roster(conn)
    states = [[m["name"], m["state"]] for m in roster]
    return f"{head_seq}|{json.dumps(states, sort_keys=True)}"


def _has_global_coordinator_done(conn):
    cursor = conn.cursor()
    cursor.execute(
        "SELECT seq, mentions, content FROM messages WHERE sender = 'coordinator' ORDER BY seq DESC"
    )
    global_done_seq = None
    for seq, mentions_raw, content in cursor.fetchall():
        mentions = json.loads(mentions_raw) if mentions_raw else []
        if "[done]" in content and len(mentions) == 0:
            global_done_seq = seq
            break
    if global_done_seq is None:
        return False
    cursor.execute(
        "SELECT COUNT(*) FROM messages WHERE seq > ? AND sender NOT IN ('monitor', 'narrator')",
        (global_done_seq,),
    )
    return cursor.fetchone()[0] == 0


def should_go_dormant(conn):
    """
    Determine whether the monitor watchdog should enter dormancy and stop cleanly:
    1. Global coordinator [done] (no @mentions) exists
    2. No active non-monitor/non-narrator members remain
    3. 5 consecutive idle ticks with no board change
    """
    if _has_global_coordinator_done(conn):
        return True, "Global coordinator [done] posted"

    roster = get_roster(conn)
    active_members = [
        m
        for m in roster
        if m["name"] not in ("monitor", "narrator") and m["state"] != "killed"
    ]
    if not active_members:
        return True, "No active non-monitor/non-narrator members remain"

    idle_ticks = int(get_meta(conn, "monitor_idle_ticks", "0"))
    if idle_ticks >= MAX_IDLE_TICKS:
        return True, f"{idle_ticks} consecutive idle ticks with no board change"

    return False, ""


def run_monitor_check(db_dir=None, auto_post=True):
    db_path = get_db_path(db_dir)
    conn = init_db(db_path)
    try:
        current_board_sig = _get_board_state_sig(conn)
        last_board_sig = get_meta(conn, "monitor_last_board_sig", "")
        idle_ticks = int(get_meta(conn, "monitor_idle_ticks", "0"))
        stall_result = detect_stall(conn)

        if stall_result.get("stalled"):
            target = stall_result.get("target", "")
            alert_text = stall_result.get("alert", "")
            stall_sig = f"{target}|{alert_text}"

            last_alert_sig = get_meta(conn, "monitor_last_alert_sig", "")
            repeat_count = int(get_meta(conn, "monitor_repeat_count", "0"))
            ticks_since_alert = int(get_meta(conn, "monitor_ticks_since_alert", "0"))
            last_alert_board_sig = get_meta(conn, "monitor_last_alert_board_sig", "")

            if stall_sig != last_alert_sig:
                repeat_count = 0
                ticks_since_alert = 0
                should_post = True
            else:
                ticks_since_alert += 1
                if repeat_count >= MAX_ALERTS_PER_STALL:
                    should_post = False
                elif (
                    current_board_sig != last_alert_board_sig
                    or ticks_since_alert >= REPOST_AFTER_TICKS
                ):
                    should_post = True
                else:
                    should_post = False

            print(f"[Swarm Monitor] STALL DETECTED! Target: {target}")
            print(f"Alert: {alert_text}")

            if should_post and auto_post and alert_text:
                msg = post_message(conn, sender="monitor", content=alert_text, channel="main")
                post_board_sig = _get_board_state_sig(conn)
                set_meta(conn, "monitor_last_alert_sig", stall_sig)
                set_meta(conn, "monitor_repeat_count", str(repeat_count + 1))
                set_meta(conn, "monitor_ticks_since_alert", "0")
                set_meta(conn, "monitor_last_alert_board_sig", post_board_sig)
                set_meta(conn, "monitor_last_board_sig", post_board_sig)
                set_meta(conn, "monitor_idle_ticks", "0")
                print(f"[Swarm Monitor] Alert posted as #{msg['seq']}")
                return msg

            # Suppressed (deduplicated, capped, or --no-post)
            if last_board_sig and current_board_sig == last_board_sig:
                idle_ticks += 1
            else:
                idle_ticks = 0

            if auto_post:
                set_meta(conn, "monitor_ticks_since_alert", str(ticks_since_alert))
                set_meta(conn, "monitor_idle_ticks", str(idle_ticks))
                set_meta(conn, "monitor_last_board_sig", current_board_sig)

            if not should_post:
                print(
                    f"[Swarm Monitor] Alert suppressed (repeat={repeat_count}/{MAX_ALERTS_PER_STALL}, ticks_since_alert={ticks_since_alert})."
                )
            return None
        else:
            roster = get_roster(conn)
            working_members = [
                m
                for m in roster
                if m["name"] not in ("monitor", "narrator") and m["state"] == "working"
            ]
            if working_members:
                idle_ticks = 0
            elif last_board_sig and current_board_sig == last_board_sig:
                idle_ticks += 1
            else:
                idle_ticks = 0

            if auto_post:
                set_meta(conn, "monitor_last_alert_sig", "")
                set_meta(conn, "monitor_repeat_count", "0")
                set_meta(conn, "monitor_ticks_since_alert", "0")
                set_meta(conn, "monitor_last_alert_board_sig", "")
                set_meta(conn, "monitor_idle_ticks", str(idle_ticks))
                set_meta(conn, "monitor_last_board_sig", current_board_sig)

            print(f"[Swarm Monitor] Swarm healthy. Reason: {stall_result.get('reason')}")
            return None
    finally:
        conn.close()


def monitor_loop(db_dir=None, interval_sec=60, max_iterations=None):
    print(f"[Swarm Monitor] Starting watchdog loop (interval: {interval_sec}s)...")
    iterations = 0
    while True:
        if max_iterations is not None and iterations >= max_iterations:
            print("[Swarm Monitor] Reached max iterations; stopping cleanly.")
            break
        iterations += 1
        try:
            db_path = get_db_path(db_dir)
            conn = init_db(db_path)
            try:
                dormant, reason = should_go_dormant(conn)
            finally:
                conn.close()
            if dormant:
                print(f"[Swarm Monitor] Entering dormancy: {reason}")
                break

            run_monitor_check(db_dir=db_dir, auto_post=True)

            conn = init_db(db_path)
            try:
                dormant, reason = should_go_dormant(conn)
            finally:
                conn.close()
            if dormant:
                print(f"[Swarm Monitor] Entering dormancy: {reason}")
                break
        except Exception as e:
            print(f"[Swarm Monitor] Error during check: {e}", file=sys.stderr)
        time.sleep(interval_sec)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Google Swarm Stall Monitor Watchdog")
    parser.add_argument("--dir", default=None, help="Directory of swarm_board.db")
    parser.add_argument("--daemon", action="store_true", help="Run in continuous background loop")
    parser.add_argument("--interval", type=int, default=60, help="Interval in seconds for daemon mode")
    parser.add_argument("--no-post", action="store_true", help="Only check, do not auto-post alert")

    args = parser.parse_args()
    if args.daemon:
        monitor_loop(db_dir=args.dir, interval_sec=args.interval)
    else:
        run_monitor_check(db_dir=args.dir, auto_post=not args.no_post)
