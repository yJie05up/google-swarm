#!/usr/bin/env python3
"""
Test suite for Google Swarm Board and Stall Monitor
Covers:
- PRAGMA WAL & busy_timeout (T1)
- extract_mentions, post_message, read_board
- wait_for_messages: @name, @all, @#channel cross-channel wake, private channel isolation (B2)
- update_member & CLI roster partial updates (B3)
- detect_stall regressions: coordinator dispatch, peer handoffs, unaddressed posts, unanswered mentions, global [done] (B1, B4)
- swarm_monitor_cron: metadata persistence, deduplication, 3-alert cap, dormancy, Windows temp cleanup (B5)
"""

import os
import sys
import json
import shutil
import tempfile
import unittest
import subprocess

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from swarm_board import (
    DB_FILENAME,
    init_db,
    post_message,
    read_board,
    update_member,
    get_roster,
    detect_stall,
    wait_for_messages,
    extract_mentions,
)
from swarm_monitor_cron import (
    get_meta,
    run_monitor_check,
    monitor_loop,
    should_go_dormant,
)


class TestSwarmBoard(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.test_dir, DB_FILENAME)
        self.conn = init_db(self.db_path)

    def tearDown(self):
        self.conn.close()
        shutil.rmtree(self.test_dir)

    def test_wal_and_busy_timeout_pragmas(self):
        """[T1] init_db enables WAL mode and 30000ms busy_timeout."""
        mode = self.conn.execute("PRAGMA journal_mode;").fetchone()[0]
        timeout = self.conn.execute("PRAGMA busy_timeout;").fetchone()[0]
        self.assertEqual(mode.lower(), "wal")
        self.assertEqual(timeout, 30000)

    def test_extract_mentions(self):
        text = "@Parser please check #12 and contact @verifier, @parser, and @#backend"
        mentions = extract_mentions(text)
        self.assertEqual(mentions, ["parser", "verifier", "#backend"])

    def test_post_and_read(self):
        update_member(self.conn, "coordinator", role="coordinator")
        update_member(self.conn, "parser", role="worker")

        msg1 = post_message(self.conn, "coordinator", "@parser implement src/ast.py and post [done]")
        self.assertEqual(msg1["seq"], 1)
        self.assertIn("parser", msg1["mentions"])

        read_msgs = read_board(self.conn, since=0, reader="parser")
        self.assertEqual(len(read_msgs), 1)
        self.assertEqual(read_msgs[0]["content"], "@parser implement src/ast.py and post [done]")

        msg2 = post_message(self.conn, "parser", "@coordinator [done] AST parser implemented.")
        self.assertEqual(msg2["seq"], 2)

        new_msgs = read_board(self.conn, since=1, reader="coordinator")
        self.assertEqual(len(new_msgs), 1)
        self.assertEqual(new_msgs[0]["seq"], 2)

        roster = {m["name"]: m for m in get_roster(self.conn)}
        self.assertEqual(roster["parser"]["last_read_seq"], 1)
        self.assertEqual(roster["parser"]["last_post_seq"], 2)
        self.assertEqual(roster["coordinator"]["last_read_seq"], 2)

    def test_wait_for_messages_wake_modes(self):
        """[B2] wait_for_messages wakes on @name, @all, and @#subscribed_channel cross-channel mentions."""
        update_member(self.conn, "coordinator", role="coordinator")
        update_member(self.conn, "backend_dev", role="worker", channels=["main", "backend"])
        update_member(self.conn, "frontend_dev", role="worker", channels=["main", "frontend"])

        # 1. Direct @name mention (case-insensitive)
        post_message(self.conn, "coordinator", "@Backend_Dev start task", channel="main")
        msgs = wait_for_messages(self.conn, "backend_dev", since=0, timeout_sec=0.2, poll_interval=0.05)
        self.assertEqual(len(msgs), 1)
        self.assertEqual(msgs[0]["seq"], 1)

        # frontend_dev should NOT wake on @Backend_Dev
        msgs_fe = wait_for_messages(self.conn, "frontend_dev", since=0, timeout_sec=0.15, poll_interval=0.05)
        self.assertEqual(msgs_fe, [])

        # 2. Cross-channel @#backend mention posted in main
        post_message(self.conn, "coordinator", "@#backend API contract updated", channel="main")
        msgs_be = wait_for_messages(self.conn, "backend_dev", since=1, timeout_sec=0.2, poll_interval=0.05)
        self.assertEqual(len(msgs_be), 1)
        self.assertEqual(msgs_be[0]["seq"], 2)

        # frontend_dev still should NOT wake on @#backend
        msgs_fe2 = wait_for_messages(self.conn, "frontend_dev", since=1, timeout_sec=0.15, poll_interval=0.05)
        self.assertEqual(msgs_fe2, [])

        # 3. @all broadcast wakes both
        post_message(self.conn, "coordinator", "@all freeze merges", channel="main")
        msgs_fe3 = wait_for_messages(self.conn, "frontend_dev", since=2, timeout_sec=0.2, poll_interval=0.05)
        self.assertEqual(len(msgs_fe3), 1)
        self.assertEqual(msgs_fe3[0]["seq"], 3)

    def test_wait_for_messages_private_channel_isolation(self):
        """[B2] Non-privileged members do not wake on or receive messages from unsubscribed private channels."""
        update_member(self.conn, "coordinator", role="coordinator", channels=["main"])
        update_member(self.conn, "worker1", role="worker", channels=["main", "backend"])
        update_member(self.conn, "worker2", role="worker", channels=["main", "secret"])

        # Secret message containing @all and @worker1 in channel 'secret'
        post_message(self.conn, "worker2", "@all @worker1 private secret update", channel="secret")

        # worker1 is NOT subscribed to 'secret': must neither wake nor receive it
        w1_msgs = wait_for_messages(self.conn, "worker1", since=0, timeout_sec=0.15, poll_interval=0.05)
        self.assertEqual(w1_msgs, [])

        # Even if a main message wakes worker1, the 'secret' message must be filtered out
        post_message(self.conn, "coordinator", "@worker1 check main", channel="main")
        w1_msgs2 = wait_for_messages(self.conn, "worker1", since=0, timeout_sec=0.2, poll_interval=0.05)
        self.assertEqual([m["channel"] for m in w1_msgs2], ["main"])
        self.assertEqual(len(w1_msgs2), 1)

        # worker2 IS subscribed to 'secret' and 'main', so sees both
        w2_msgs = wait_for_messages(self.conn, "worker2", since=0, timeout_sec=0.2, poll_interval=0.05)
        self.assertEqual([m["channel"] for m in w2_msgs], ["secret", "main"])

        # coordinator is privileged and sees all channels when waking
        coord_msgs = wait_for_messages(
            self.conn, "coordinator", since=0, timeout_sec=0.2, poll_interval=0.05, mentions_only=False
        )
        self.assertEqual([m["channel"] for m in coord_msgs], ["secret", "main"])

    def test_update_member_partial_updates_and_cli(self):
        """[B3] Partial updates preserve existing role/model/channels/brief in library and CLI."""
        update_member(
            self.conn,
            "qa",
            role="verifier",
            model="gemini-2.5-pro",
            channels=["main", "qa-chan"],
            brief="Verify test suite",
        )
        # Update only state via library
        update_member(self.conn, "qa", state="working")
        roster = {m["name"]: m for m in get_roster(self.conn)}
        self.assertEqual(roster["qa"]["role"], "verifier")
        self.assertEqual(roster["qa"]["model"], "gemini-2.5-pro")
        self.assertEqual(roster["qa"]["channels"], ["main", "qa-chan"])
        self.assertEqual(roster["qa"]["brief"], "Verify test suite")
        self.assertEqual(roster["qa"]["state"], "working")

        # Update only state via CLI subprocess
        script_path = os.path.join(_SCRIPT_DIR, "swarm_board.py")
        res = subprocess.run(
            [sys.executable, script_path, "--dir", self.test_dir, "roster", "--add", "qa", "--state", "stopped"],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("updated", res.stdout)

        roster_after = {m["name"]: m for m in get_roster(self.conn)}
        self.assertEqual(roster_after["qa"]["role"], "verifier")
        self.assertEqual(roster_after["qa"]["model"], "gemini-2.5-pro")
        self.assertEqual(roster_after["qa"]["channels"], ["main", "qa-chan"])
        self.assertEqual(roster_after["qa"]["brief"], "Verify test suite")
        self.assertEqual(roster_after["qa"]["state"], "stopped")

        # New member added via CLI without optional flags gets defaults
        subprocess.run(
            [sys.executable, script_path, "--dir", self.test_dir, "roster", "--add", "new_worker"],
            capture_output=True,
            text=True,
            check=True,
        )
        roster_new = {m["name"]: m for m in get_roster(self.conn)}
        self.assertEqual(roster_new["new_worker"]["role"], "worker")
        self.assertEqual(roster_new["new_worker"]["model"], "default")
        self.assertEqual(roster_new["new_worker"]["channels"], ["main"])
        self.assertEqual(roster_new["new_worker"]["brief"], "")

    def test_detect_stall_b1_coordinator_dispatch_and_peer_handoff(self):
        """[B1] Coordinator dispatch to @worker and peer @verifier handoff do not falsely blame coordinator."""
        update_member(self.conn, "coordinator", role="coordinator")
        update_member(self.conn, "worker1", role="worker")
        update_member(self.conn, "verifier", role="verifier")

        # Coordinator dispatches @worker1 (coordinator hasn't called read_board on own post)
        post_message(self.conn, "coordinator", "@worker1 implement module A")
        stall1 = detect_stall(self.conn)
        self.assertTrue(stall1["stalled"])
        self.assertEqual(stall1["target"], "worker1")

        # Worker1 hands off to @verifier (peer-to-peer; coordinator hasn't read yet)
        post_message(self.conn, "worker1", "@verifier [done] module A ready")
        stall2 = detect_stall(self.conn)
        self.assertTrue(stall2["stalled"])
        self.assertEqual(stall2["target"], "verifier")

        # Verifier reports back to @coordinator
        post_message(self.conn, "verifier", "@coordinator [done] all tests pass")
        stall3 = detect_stall(self.conn)
        self.assertTrue(stall3["stalled"])
        self.assertEqual(stall3["target"], "coordinator")

    def test_detect_stall_unaddressed_and_b4_global_done(self):
        """[B1, B4] Unaddressed post flags coordinator; worker [done] does not mask stall; global coordinator [done] clears stall."""
        update_member(self.conn, "coordinator", role="coordinator")
        update_member(self.conn, "worker1", role="worker")
        update_member(self.conn, "verifier", role="verifier")

        # Unaddressed post without @mentions
        post_message(self.conn, "worker1", "I finished my task, awaiting next steps")
        stall_unaddr = detect_stall(self.conn)
        self.assertTrue(stall_unaddr["stalled"])
        self.assertEqual(stall_unaddr["target"], "coordinator")

        # Coordinator reads it, then worker1 posts @verifier [done], verifier reads & posts @coordinator [done],
        # coordinator reads it but forgets to post global [done]
        read_board(self.conn, since=0, reader="coordinator")
        post_message(self.conn, "worker1", "@verifier [done] ready")
        post_message(self.conn, "verifier", "@coordinator [done] verified")
        read_board(self.conn, since=0, reader="coordinator")

        # [B4] Worker/verifier [done] with @mention must NOT mask the stall!
        stall_not_done = detect_stall(self.conn)
        self.assertTrue(stall_not_done["stalled"])
        self.assertEqual(stall_not_done["target"], "coordinator")

        # [B4] Coordinator posts global [done] with no @mentions -> no stall
        post_message(self.conn, "coordinator", "[done] All deliverables verified and merged.")
        stall_done = detect_stall(self.conn)
        self.assertFalse(stall_done["stalled"])

    def test_detect_stall_private_channel_and_done_precedence(self):
        """[B1/B2/B4] Private channel mentions do not stall unsubscribed workers; global [done] overrides earlier unread."""
        update_member(self.conn, "coordinator", role="coordinator", channels=["main"])
        update_member(self.conn, "worker_be", role="worker", channels=["main", "backend"])
        update_member(self.conn, "worker_fe", role="worker", channels=["main", "frontend"])

        # Private channel 'backend' mentions @worker_fe (not subscribed to 'backend')
        post_message(self.conn, "worker_be", "@worker_fe check backend secret", channel="backend")
        read_board(self.conn, since=0, reader="coordinator")
        # worker_fe cannot see 'backend', so step 4 must NOT flag worker_fe; falls through to step 5 (not done)
        stall = detect_stall(self.conn)
        self.assertTrue(stall["stalled"])
        self.assertEqual(stall["target"], "coordinator")

        # Now an unaddressed post exists AND coordinator posts global [done] without reading earlier message
        post_message(self.conn, "worker_be", "extra note without mention", channel="main")
        post_message(self.conn, "coordinator", "[done] Closing swarm now.")
        stall_after_done = detect_stall(self.conn)
        self.assertFalse(stall_after_done["stalled"])

    def test_detect_stall_working_member_healthy(self):
        update_member(self.conn, "coordinator", role="coordinator")
        update_member(self.conn, "worker1", role="worker", state="working")
        post_message(self.conn, "coordinator", "@worker1 run long build")
        stall = detect_stall(self.conn)
        self.assertFalse(stall["stalled"])

    def test_monitor_cron_dedup_and_cap(self):
        """[B5] Monitor deduplicates consecutive identical alerts, re-posts after 3 ticks or board change, and caps at 3."""
        update_member(self.conn, "coordinator", role="coordinator")
        update_member(self.conn, "worker1", role="worker")
        post_message(self.conn, "coordinator", "@worker1 implement feature")

        # Tick 1: first alert posted
        m1 = run_monitor_check(db_dir=self.test_dir, auto_post=True)
        self.assertIsNotNone(m1)
        self.assertEqual(get_meta(self.conn, "monitor_repeat_count"), "1")
        self.assertEqual(get_meta(self.conn, "monitor_ticks_since_alert"), "0")

        # Tick 2 & 3: deduplicated
        self.assertIsNone(run_monitor_check(db_dir=self.test_dir, auto_post=True))
        self.assertEqual(get_meta(self.conn, "monitor_ticks_since_alert"), "1")
        self.assertIsNone(run_monitor_check(db_dir=self.test_dir, auto_post=True))
        self.assertEqual(get_meta(self.conn, "monitor_ticks_since_alert"), "2")

        # Tick 4: 3 ticks elapsed -> re-post #2
        m2 = run_monitor_check(db_dir=self.test_dir, auto_post=True)
        self.assertIsNotNone(m2)
        self.assertEqual(get_meta(self.conn, "monitor_repeat_count"), "2")
        self.assertEqual(get_meta(self.conn, "monitor_ticks_since_alert"), "0")

        # Tick 5: board head_seq changes (unrelated post) -> re-post #3 immediately
        update_member(self.conn, "worker2", role="worker")
        post_message(self.conn, "worker2", "@worker2 self note")
        m3 = run_monitor_check(db_dir=self.test_dir, auto_post=True)
        self.assertIsNotNone(m3)
        self.assertEqual(get_meta(self.conn, "monitor_repeat_count"), "3")

        # Ticks 6..10: capped at 3 alerts per stall even after 3+ ticks
        for _ in range(5):
            self.assertIsNone(run_monitor_check(db_dir=self.test_dir, auto_post=True))
        self.assertEqual(get_meta(self.conn, "monitor_repeat_count"), "3")

    def test_monitor_cron_coordinator_target_dedup_and_cap(self):
        """[B1/B5] Monitor deduplicates and caps at 3 even when stall target is coordinator (ignores own monitor alerts)."""
        update_member(self.conn, "coordinator", role="coordinator")
        update_member(self.conn, "worker1", role="worker")
        post_message(self.conn, "coordinator", "All workers waiting, task still in progress")
        read_board(self.conn, since=0, reader="coordinator")

        # Tick 1: posts alert #1 to @coordinator
        m1 = run_monitor_check(db_dir=self.test_dir, auto_post=True)
        self.assertIsNotNone(m1)
        self.assertIn("@coordinator [stall]", m1["content"])
        self.assertEqual(get_meta(self.conn, "monitor_repeat_count"), "1")

        # Ticks 2 & 3: must suppress (monitor's own @coordinator alert must NOT re-trigger step 3)
        self.assertIsNone(run_monitor_check(db_dir=self.test_dir, auto_post=True))
        self.assertIsNone(run_monitor_check(db_dir=self.test_dir, auto_post=True))

        # Tick 4: 3 ticks elapsed -> posts alert #2
        m2 = run_monitor_check(db_dir=self.test_dir, auto_post=True)
        self.assertIsNotNone(m2)
        self.assertEqual(get_meta(self.conn, "monitor_repeat_count"), "2")

        # Ticks 5 & 6: suppressed; Tick 7: posts alert #3
        self.assertIsNone(run_monitor_check(db_dir=self.test_dir, auto_post=True))
        self.assertIsNone(run_monitor_check(db_dir=self.test_dir, auto_post=True))
        m3 = run_monitor_check(db_dir=self.test_dir, auto_post=True)
        self.assertIsNotNone(m3)
        self.assertEqual(get_meta(self.conn, "monitor_repeat_count"), "3")

        # Ticks 8..11: capped at 3
        for _ in range(4):
            self.assertIsNone(run_monitor_check(db_dir=self.test_dir, auto_post=True))
        self.assertEqual(get_meta(self.conn, "monitor_repeat_count"), "3")

    def test_monitor_dormancy_and_windows_temp_cleanup(self):
        """[B5] Monitor loop stops cleanly on global [done], no active members, or 5 idle ticks, with zero leaked conns."""
        # 1. Global coordinator [done] dormancy (even with earlier unanswered mention, monitor_loop must NOT post bogus alert)
        with tempfile.TemporaryDirectory() as tmp1:
            c1 = init_db(os.path.join(tmp1, DB_FILENAME))
            try:
                update_member(c1, "coordinator", role="coordinator")
                update_member(c1, "worker1", role="worker")
                post_message(c1, "coordinator", "@worker1 unfinished mention")
                post_message(c1, "coordinator", "[done] Finished.")
            finally:
                c1.close()
            monitor_loop(db_dir=tmp1, interval_sec=0.01, max_iterations=10)
            c1_check = init_db(os.path.join(tmp1, DB_FILENAME))
            try:
                dormant, _ = should_go_dormant(c1_check)
                self.assertTrue(dormant)
                msgs = read_board(c1_check, since=0)
                self.assertEqual([m["sender"] for m in msgs], ["coordinator", "coordinator"])
            finally:
                c1_check.close()

        # 2. No active non-monitor/non-narrator members remain
        with tempfile.TemporaryDirectory() as tmp2:
            c2 = init_db(os.path.join(tmp2, DB_FILENAME))
            try:
                update_member(c2, "monitor", role="monitor")
                update_member(c2, "worker1", role="worker", state="killed")
            finally:
                c2.close()
            monitor_loop(db_dir=tmp2, interval_sec=0.01, max_iterations=10)
            c2_check = init_db(os.path.join(tmp2, DB_FILENAME))
            try:
                dormant, _ = should_go_dormant(c2_check)
                self.assertTrue(dormant)
            finally:
                c2_check.close()

        # 3. 5 consecutive idle ticks with no board change (also verifies CLI + monitor temp cleanup)
        with tempfile.TemporaryDirectory() as tmp3:
            script_path = os.path.join(_SCRIPT_DIR, "swarm_board.py")
            subprocess.run(
                [sys.executable, script_path, "--dir", tmp3, "init"],
                capture_output=True,
                text=True,
                check=True,
            )
            subprocess.run(
                [sys.executable, script_path, "--dir", tmp3, "roster", "--add", "coordinator", "--role", "coordinator"],
                capture_output=True,
                text=True,
                check=True,
            )
            subprocess.run(
                [sys.executable, script_path, "--dir", tmp3, "roster", "--add", "worker1", "--role", "worker"],
                capture_output=True,
                text=True,
                check=True,
            )
            # Board has head_seq == 0 and all members waiting -> 1 baseline tick + 5 idle ticks = 6 iterations
            monitor_loop(db_dir=tmp3, interval_sec=0.01, max_iterations=10)
            c3_check = init_db(os.path.join(tmp3, DB_FILENAME))
            try:
                idle_ticks = int(get_meta(c3_check, "monitor_idle_ticks", "0"))
                self.assertGreaterEqual(idle_ticks, 5)
                dormant, _ = should_go_dormant(c3_check)
                self.assertTrue(dormant)
            finally:
                c3_check.close()


if __name__ == "__main__":
    unittest.main()
