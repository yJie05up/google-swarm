#!/usr/bin/env python3
"""
Google Swarm Stall Monitor Daemon / Scheduled Script
Acts as the independent stall watchdog (Role: 'monitor'):
- Periodically checks the shared board
- Runs detect_stall logic
- Posts anti-stall alert (@coordinator [stall] or @member [stall]) when a deadlock occurs
- Suppresses repetitive alerts
"""

import sys
import os
import time
import json
from swarm_board import get_db_path, init_db, detect_stall, post_message, read_board

def run_monitor_check(db_dir=None, auto_post=True):
    db_path = get_db_path(db_dir)
    conn = init_db(db_path)
    stall_result = detect_stall(conn)

    if stall_result.get("stalled"):
        alert_text = stall_result.get("alert")
        print(f"[Swarm Monitor] STALL DETECTED! Target: {stall_result.get('target')}")
        print(f"Alert: {alert_text}")
        if auto_post and alert_text:
            msg = post_message(conn, sender="monitor", content=alert_text, channel="main")
            print(f"[Swarm Monitor] Alert posted as #{msg['seq']}")
            return msg
    else:
        print(f"[Swarm Monitor] Swarm healthy. Reason: {stall_result.get('reason')}")
        return None

def monitor_loop(db_dir=None, interval_sec=60):
    print(f"[Swarm Monitor] Starting watchdog loop (interval: {interval_sec}s)...")
    while True:
        try:
            run_monitor_check(db_dir=db_dir, auto_post=True)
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
