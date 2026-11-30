#!/usr/bin/env python3
"""
Google Swarm Shared Message Board Engine (Portable CLI & Library)
Implements the Google DeepMind Antigravity multi-agent swarm message board protocol:
- Append-only monotonic sequence numbering (#seq)
- Doorbell mentions (@agent, @all, @#channel)
- Roster lifecycle tracking (waiting, working, stopped, killed)
- Channel partitioning (main, feature channels)
- Anti-stall detection algorithms

Zero external dependencies: uses Python standard library (sqlite3 + json).
"""

import sys
import os
import time
import json
import sqlite3
import argparse
import re
from datetime import datetime, timezone

DB_FILENAME = "swarm_board.db"

def get_db_path(custom_dir=None):
    if custom_dir:
        os.makedirs(custom_dir, exist_ok=True)
        return os.path.join(custom_dir, DB_FILENAME)
    # Check environment variable
    env_dir = os.environ.get("SWARM_BOARD_DIR")
    if env_dir:
        os.makedirs(env_dir, exist_ok=True)
        return os.path.join(env_dir, DB_FILENAME)
    # Default to current directory
    return os.path.abspath(DB_FILENAME)

def init_db(db_path):
    conn = sqlite3.connect(db_path, timeout=30.0)
    with conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                seq INTEGER PRIMARY KEY AUTOINCREMENT,
                sender TEXT NOT NULL,
                channel TEXT NOT NULL DEFAULT 'main',
                mentions TEXT NOT NULL DEFAULT '[]', -- JSON array of strings
                content TEXT NOT NULL,
                timestamp TEXT NOT NULL
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS roster (
                name TEXT PRIMARY KEY,
                role TEXT NOT NULL DEFAULT 'worker',
                model TEXT NOT NULL DEFAULT 'default',
                state TEXT NOT NULL DEFAULT 'waiting', -- waiting, working, stopped, killed
                channels TEXT NOT NULL DEFAULT '["main"]', -- JSON array
                last_read_seq INTEGER NOT NULL DEFAULT 0,
                last_post_seq INTEGER NOT NULL DEFAULT 0,
                last_active_time TEXT NOT NULL,
                brief TEXT NOT NULL DEFAULT ''
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS metadata (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
        """)
    return conn

def extract_mentions(text):
    """
    Extract @mentions and channel mentions (@#channel) from text.
    """
    mentions = []
    # Match @#channel or @username
    matches = re.findall(r'@([#a-zA-Z0-9_\-]+)', text)
    for m in matches:
        if m.startswith('#'):
            mentions.append(m) # e.g. '#parser'
        else:
            mentions.append(m.lower()) # e.g. 'coordinator', 'parser'
    return list(dict.fromkeys(mentions)) # deduplicate preserving order

def post_message(conn, sender, content, channel='main'):
    now_iso = datetime.now(timezone.utc).isoformat()
    mentions = extract_mentions(content)
    mentions_json = json.dumps(mentions)

    with conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO messages (sender, channel, mentions, content, timestamp)
            VALUES (?, ?, ?, ?, ?)
        """, (sender, channel, mentions_json, content, now_iso))
        seq = cursor.lastrowid

        # Update sender stats in roster
        cursor.execute("""
            UPDATE roster
            SET last_post_seq = ?, last_active_time = ?, state = 'waiting'
            WHERE name = ?
        """, (seq, now_iso, sender))

    return {
        "seq": seq,
        "sender": sender,
        "channel": channel,
        "mentions": mentions,
        "content": content,
        "timestamp": now_iso
    }

def read_board(conn, since=0, channel=None, limit=100, reader=None):
    cursor = conn.cursor()
    query = "SELECT seq, sender, channel, mentions, content, timestamp FROM messages WHERE seq > ?"
    params = [since]

    if channel and channel != '*':
        query += " AND channel = ?"
        params.append(channel)

    query += " ORDER BY seq ASC LIMIT ?"
    params.append(limit)

    cursor.execute(query, params)
    rows = cursor.fetchall()
    results = []
    highest_seq = since
    for r in rows:
        seq, sender, ch, mentions_raw, content, ts = r
        mentions = json.loads(mentions_raw) if mentions_raw else []
        results.append({
            "seq": seq,
            "sender": sender,
            "channel": ch,
            "mentions": mentions,
            "content": content,
            "timestamp": ts
        })
        if seq > highest_seq:
            highest_seq = seq

    if reader:
        now_iso = datetime.now(timezone.utc).isoformat()
        with conn:
            conn.execute("""
                UPDATE roster
                SET last_read_seq = MAX(last_read_seq, ?), last_active_time = ?
                WHERE name = ?
            """, (highest_seq, now_iso, reader))

    return results

def get_roster(conn):
    cursor = conn.cursor()
    cursor.execute("""
        SELECT name, role, model, state, channels, last_read_seq, last_post_seq, last_active_time, brief
        FROM roster ORDER BY name ASC
    """)
    rows = cursor.fetchall()
    roster = []
    for r in rows:
        name, role, model, state, channels_json, last_read, last_post, last_active, brief = r
        roster.append({
            "name": name,
            "role": role,
            "model": model,
            "state": state,
            "channels": json.loads(channels_json) if channels_json else ["main"],
            "last_read_seq": last_read,
            "last_post_seq": last_post,
            "last_active_time": last_active,
            "brief": brief
        })
    return roster

def update_member(conn, name, role=None, model=None, state=None, channels=None, brief=None):
    now_iso = datetime.now(timezone.utc).isoformat()
    cursor = conn.cursor()
    cursor.execute("SELECT name FROM roster WHERE name = ?", (name,))
    exists = cursor.fetchone()

    with conn:
        if not exists:
            conn.execute("""
                INSERT INTO roster (name, role, model, state, channels, last_read_seq, last_post_seq, last_active_time, brief)
                VALUES (?, ?, ?, ?, ?, 0, 0, ?, ?)
            """, (
                name,
                role or 'worker',
                model or 'default',
                state or 'waiting',
                json.dumps(channels or ["main"]),
                now_iso,
                brief or ''
            ))
        else:
            updates = ["last_active_time = ?"]
            params = [now_iso]
            if role:
                updates.append("role = ?")
                params.append(role)
            if model:
                updates.append("model = ?")
                params.append(model)
            if state:
                updates.append("state = ?")
                params.append(state)
            if channels:
                updates.append("channels = ?")
                params.append(json.dumps(channels))
            if brief:
                updates.append("brief = ?")
                params.append(brief)
            params.append(name)
            conn.execute(f"UPDATE roster SET {', '.join(updates)} WHERE name = ?", params)

def wait_for_messages(conn, target_name, since=0, timeout_sec=30, poll_interval=1.0, mentions_only=True):
    """
    Polls the board until a message arrives.
    If mentions_only is True, wakes only if @target_name or @all or a subscribed channel is mentioned.
    """
    start_time = time.time()
    cursor = conn.cursor()

    # Get target's subscribed channels
    cursor.execute("SELECT channels FROM roster WHERE name = ?", (target_name,))
    row = cursor.fetchone()
    subscribed = set(json.loads(row[0])) if row and row[0] else {"main"}

    while time.time() - start_time < timeout_sec:
        cursor.execute("SELECT seq, sender, channel, mentions, content, timestamp FROM messages WHERE seq > ? ORDER BY seq ASC", (since,))
        msgs = cursor.fetchall()
        for m in msgs:
            seq, sender, ch, mentions_raw, content, ts = m
            mentions = json.loads(mentions_raw) if mentions_raw else []
            if not mentions_only:
                # Wakes on any message in subscribed channels
                if ch in subscribed or ch == 'main':
                    return read_board(conn, since=since, reader=target_name)
            else:
                # Doorbell wake-up conditions:
                # 1. Directly mentioned (@target_name)
                # 2. Broadcast mention (@all)
                # 3. Channel mention (@#channel) where target is subscribed
                if target_name.lower() in mentions or 'all' in mentions or f"#{ch}" in mentions:
                    return read_board(conn, since=since, reader=target_name)
        time.sleep(poll_interval)

    return []

def detect_stall(conn):
    """
    Google Swarm Stall Detection Algorithm:
    A swarm is stalled when all active members (excluding narrator/monitor) are waiting or stopped,
    and work is pending or an unanswered mention/result is blocked.
    """
    roster = get_roster(conn)
    cursor = conn.cursor()
    cursor.execute("SELECT MAX(seq) FROM messages")
    max_seq_row = cursor.fetchone()
    head_seq = max_seq_row[0] if max_seq_row and max_seq_row[0] else 0

    active_members = [m for m in roster if m['name'] not in ('narrator', 'monitor') and m['state'] != 'killed']
    if not active_members:
        return {"stalled": False, "reason": "No active members registered"}

    # 1. If anyone is 'working', it's NOT a stall (e.g. running builds or deep analysis)
    working_members = [m for m in active_members if m['state'] == 'working']
    if working_members:
        return {"stalled": False, "reason": f"Members currently working: {[m['name'] for m in working_members]}"}

    # 2. Check coordinator status
    coordinator = next((m for m in active_members if m['name'] == 'coordinator'), None)

    # 3. Check for unaddressed posts (posts with no @mentions after coordinator's last_read_seq)
    if coordinator and head_seq > coordinator['last_read_seq']:
        cursor.execute("SELECT seq, sender, mentions, content FROM messages WHERE seq > ? ORDER BY seq ASC", (coordinator['last_read_seq'],))
        unread = cursor.fetchall()
        unaddressed = []
        for u in unread:
            seq, sender, mentions_raw, content = u
            mentions = json.loads(mentions_raw) if mentions_raw else []
            if not mentions or 'coordinator' not in mentions:
                unaddressed.append((seq, sender))
        if unaddressed:
            seqs_str = ", ".join([f"#{seq} ({snd})" for seq, snd in unaddressed])
            return {
                "stalled": True,
                "target": "coordinator",
                "alert": f"@coordinator [stall] Unaddressed/unread posts since #{coordinator['last_read_seq']}: {seqs_str}. Everyone is parked waiting on your dispatch."
            }

    # 4. Check for unanswered mentions
    for m in active_members:
        m_name = m['name']
        m_last_post = m['last_post_seq']
        # Check messages mentioning this member after their last post
        cursor.execute("SELECT seq, sender, content FROM messages WHERE seq > ? ORDER BY seq ASC", (m_last_post,))
        recent_msgs = cursor.fetchall()
        for r_seq, r_sender, r_content in recent_msgs:
            mentions = extract_mentions(r_content)
            if m_name in mentions and r_sender != m_name:
                return {
                    "stalled": True,
                    "target": m_name,
                    "alert": f"@{m_name} [stall] #{r_seq} from {r_sender} is waiting for your response."
                }

    # 5. Check if all workers are parked and no one has posted [done]
    cursor.execute("SELECT seq, content FROM messages ORDER BY seq DESC LIMIT 5")
    latest_msgs = cursor.fetchall()
    done_found = any("[done]" in content for _, content in latest_msgs)

    if not done_found and head_seq > 0:
        return {
            "stalled": True,
            "target": "coordinator",
            "alert": "@coordinator [stall] All workers are waiting, no pending work is assigned, and task is not [done]."
        }

    return {"stalled": False, "reason": "Swarm is in normal idle or completion state"}

def main():
    parser = argparse.ArgumentParser(description="Google Swarm Shared Message Board CLI")
    parser.add_argument("--dir", default=None, help="Directory for swarm_board.db")
    subparsers = parser.add_subparsers(dest="command", required=True)

    # init
    p_init = subparsers.add_parser("init", help="Initialize the swarm board database")

    # post
    p_post = subparsers.add_parser("post", help="Post a message to the board")
    p_post.add_argument("--from", dest="sender", required=True, help="Sender name (e.g. coordinator, parser, verifier)")
    p_post.add_argument("--channel", default="main", help="Channel name (default: main)")
    p_post.add_argument("content", help="Message text including any @mentions or sequence #refs")

    # read
    p_read = subparsers.add_parser("read", help="Read messages from the board")
    p_read.add_argument("--since", type=int, default=0, help="Highest sequence number already seen")
    p_read.add_argument("--channel", default=None, help="Channel to filter (or '*' for all)")
    p_read.add_argument("--limit", type=int, default=50, help="Maximum messages to return")
    p_read.add_argument("--reader", default=None, help="Name of reading member (updates last_read_seq)")

    # wait
    p_wait = subparsers.add_parser("wait", help="Sleep until a relevant post arrives")
    p_wait.add_argument("--for", dest="target_name", required=True, help="Name of waiting member")
    p_wait.add_argument("--since", type=int, default=0, help="Last seen sequence number")
    p_wait.add_argument("--timeout", type=int, default=30, help="Max wait seconds (default: 30)")
    p_wait.add_argument("--all-messages", action="store_true", help="Wake on any post, not just mentions")

    # roster
    p_roster = subparsers.add_parser("roster", help="View or manage swarm members")
    p_roster.add_argument("--add", help="Add or update member by name")
    p_roster.add_argument("--role", default="worker", help="Role (worker, verifier, monitor, narrator, coordinator)")
    p_roster.add_argument("--model", default="default", help="Model assigned to member")
    p_roster.add_argument("--state", choices=["waiting", "working", "stopped", "killed"], help="Set state")
    p_roster.add_argument("--channels", default="main", help="Comma-separated channels")
    p_roster.add_argument("--brief", default="", help="Member initial task brief")

    # stall
    p_stall = subparsers.add_parser("check-stall", help="Run stall detection logic")

    args = parser.parse_args()
    db_path = get_db_path(args.dir)
    conn = init_db(db_path)

    if args.command == "init":
        print(f"[Swarm Board] Initialized database at {db_path}")

    elif args.command == "post":
        msg = post_message(conn, args.sender, args.content, args.channel)
        print(f"Posted #{msg['seq']} [{msg['channel']}] by {msg['sender']}: {msg['content']}")
        print(json.dumps(msg, ensure_ascii=False))

    elif args.command == "read":
        msgs = read_board(conn, since=args.since, channel=args.channel, limit=args.limit, reader=args.reader)
        print(f"[Swarm Board] Found {len(msgs)} message(s) since #{args.since}:")
        for m in msgs:
            print(f"#{m['seq']} [{m['channel']}] {m['sender']}: {m['content']}")

    elif args.command == "wait":
        msgs = wait_for_messages(
            conn,
            args.target_name,
            since=args.since,
            timeout_sec=args.timeout,
            mentions_only=not args.all_messages
        )
        if msgs:
            print(f"[Swarm Board] Woken! {len(msgs)} new message(s):")
            for m in msgs:
                print(f"#{m['seq']} [{m['channel']}] {m['sender']}: {m['content']}")
        else:
            print(f"[Swarm Board] Timeout ({args.timeout}s): No new waking messages.")

    elif args.command == "roster":
        if args.add:
            chs = [c.strip() for c in args.channels.split(",")]
            update_member(conn, args.add, role=args.role, model=args.model, state=args.state, channels=chs, brief=args.brief)
            print(f"[Swarm Board] Roster member '{args.add}' updated.")
        else:
            roster = get_roster(conn)
            print(f"[Swarm Board] Current Roster ({len(roster)} members):")
            for m in roster:
                print(f"- {m['name']} ({m['role']}) | State: {m['state']} | Model: {m['model']} | Channels: {m['channels']} | Read:#{m['last_read_seq']} Post:#{m['last_post_seq']}")

    elif args.command == "check-stall":
        stall_info = detect_stall(conn)
        print(json.dumps(stall_info, indent=2, ensure_ascii=False))

if __name__ == "__main__":
    main()
