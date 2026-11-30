#!/usr/bin/env python3
"""
Test suite for Google Swarm Board and Stall Detection
"""

import os
import shutil
import tempfile
import unittest
import json

from swarm_board import (
    init_db,
    post_message,
    read_board,
    update_member,
    get_roster,
    detect_stall,
    wait_for_messages,
    extract_mentions
)

class TestSwarmBoard(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.test_dir, "test_swarm.db")
        self.conn = init_db(self.db_path)

    def tearDown(self):
        self.conn.close()
        shutil.rmtree(self.test_dir)

    def test_extract_mentions(self):
        text = "@parser please check #12 and contact @verifier and @#backend"
        mentions = extract_mentions(text)
        self.assertIn("parser", mentions)
        self.assertIn("verifier", mentions)
        self.assertIn("#backend", mentions)

    def test_post_and_read(self):
        # Register members
        update_member(self.conn, "coordinator", role="coordinator")
        update_member(self.conn, "parser", role="worker")

        # Coordinator posts initial brief
        msg1 = post_message(self.conn, "coordinator", "@parser implement src/ast.py and post [done]")
        self.assertEqual(msg1["seq"], 1)
        self.assertIn("parser", msg1["mentions"])

        # Parser reads
        read_msgs = read_board(self.conn, since=0, reader="parser")
        self.assertEqual(len(read_msgs), 1)
        self.assertEqual(read_msgs[0]["content"], "@parser implement src/ast.py and post [done]")

        # Parser posts completion
        msg2 = post_message(self.conn, "parser", "@coordinator [done] AST parser implemented with 10 unit tests.")
        self.assertEqual(msg2["seq"], 2)

        # Read only new messages
        new_msgs = read_board(self.conn, since=1, reader="coordinator")
        self.assertEqual(len(new_msgs), 1)
        self.assertEqual(new_msgs[0]["seq"], 2)

    def test_stall_detection_unaddressed(self):
        update_member(self.conn, "coordinator", role="coordinator")
        update_member(self.conn, "worker1", role="worker")

        # Worker posts result without @mention
        post_message(self.conn, "worker1", "I finished my task, awaiting next steps")

        # Check stall
        stall = detect_stall(self.conn)
        self.assertTrue(stall["stalled"])
        self.assertEqual(stall["target"], "coordinator")
        self.assertIn("@coordinator [stall]", stall["alert"])

    def test_stall_detection_all_waiting_without_done(self):
        update_member(self.conn, "coordinator", role="coordinator")
        update_member(self.conn, "worker1", role="worker")

        post_message(self.conn, "coordinator", "Let's wait for discussion")
        read_board(self.conn, since=0, reader="coordinator")
        read_board(self.conn, since=0, reader="worker1")

        stall = detect_stall(self.conn)
        self.assertTrue(stall["stalled"])
        self.assertEqual(stall["target"], "coordinator")

if __name__ == "__main__":
    unittest.main()
