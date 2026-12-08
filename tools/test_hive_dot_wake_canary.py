import os
import tempfile
import unittest

from hive_dot_wake_canary import BOT_ID, FLOW, OWNER_ID, RELAY, Canary, Denied, Policy


class Gate(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = os.path.join(self.dir.name, "gate.sqlite")
        self.p = Policy("a" * 32, "refs/heads/dot/s1-qualification-test", "b" * 40, 100, 11, 99, 200)
        self.now = 110
        self.g = Canary(self.path, self.p, clock=lambda: self.now)
        self.addCleanup(self.g.db.close)
        self.receipts = ["c" * 64, "d" * 64]
        self.owner = self.run_proof(1)

    def run_proof(self, phase):
        actor = OWNER_ID if phase == 1 else BOT_ID
        return dict(id=10 + phase, actor_id=actor, triggering_actor_id=actor, attempt=1,
                    repository=RELAY, event="workflow_dispatch", path=FLOW, workflow_id=100,
                    ref=self.p.staging_ref, head_sha=self.p.relay_sha, authorized_nonce=self.p.nonce,
                    authorized_pr=self.p.pr, authorized_expires_at=self.p.expires_at,
                    conclusion="success", started=(100 if phase == 1 else 120),
                    ended=(119 if phase == 1 else 129), published_comment_id=phase + 500)

    def evidence(self, phase):
        run = self.run_proof(phase)
        event = dict(action="created", event_type="issue_comment", repository=RELAY, pr=99,
                     actor_id=BOT_ID, delivery=f"12345678-0000-0000-0000-00000000000{phase}",
                     comment_id=phase + 500)
        comment = dict(id=phase + 500, repository=RELAY, pr=99, author_id=BOT_ID, type="Bot",
                       created=(110 if phase == 1 else 125), updated=(110 if phase == 1 else 125), body=f"HIVE-DOT-S1:{self.p.nonce}:{phase}:{run['id']}")
        return event, comment, run

    def first(self):
        self.g.reserve(1, 11, self.owner)
        self.now = 120
        return self.g.accept(1, *self.evidence(1), self.receipts[0])

    def test_exact_two_and_stop(self):
        self.assertEqual(self.first(), "phase_1_verified")
        self.g.reserve(2, 12, self.owner, self.receipts[0])
        self.now = 130
        self.assertEqual(self.g.accept(2, *self.evidence(2), self.receipts[1]), "closed")
        with self.assertRaisesRegex(Denied, "terminal"):
            self.g.reserve(3, 13, self.owner, self.receipts[1])
        with self.assertRaises(Denied):
            self.g.reserve(2, 14, self.owner, self.receipts[0])

    def test_cannot_start_phase_two_early(self):
        with self.assertRaisesRegex(Denied, "missing_phase_1_receipt"):
            self.g.reserve(2, 12, self.owner, self.receipts[0])

    def test_two_workers_cannot_send_same_stage(self):
        self.g.reserve(1, 11, self.owner)
        g2 = Canary(self.path, self.p, clock=lambda: 120)
        self.addCleanup(g2.db.close)
        with self.assertRaisesRegex(Denied, "duplicate_or_uncertain"):
            g2.reserve(1, 11, self.owner)
        self.assertEqual(g2.accept(1, *self.evidence(1), self.receipts[0]), "phase_1_verified")
        with self.assertRaisesRegex(Denied, "duplicate"):
            self.g.accept(1, *self.evidence(1), self.receipts[0])

    def test_invalid_owner_and_replay_attempt(self):
        for key, value in [("actor_id", 9), ("triggering_actor_id", 9), ("attempt", 2),
                           ("head_sha", "f" * 40), ("ref", "refs/heads/main"),
                           ("authorized_nonce", "e" * 32), ("authorized_pr", 1),
                           ("authorized_expires_at", 1)]:
            with self.subTest(key=key), self.assertRaisesRegex(Denied, "invalid_owner"):
                self.g.reserve(1, 11, self.owner | {key: value})
        self.assertEqual(self.first(), "phase_1_verified")

    def test_fake_or_edited_comments_and_wrong_repo(self):
        self.g.reserve(1, 11, self.owner)
        self.now = 120
        event, comment, run = self.evidence(1)
        for which, key, value in [(0, "actor_id", OWNER_ID), (0, "action", "edited"),
                                  (0, "repository", "owner/wrong"), (0, "pr", 100),
                                  (1, "author_id", OWNER_ID), (1, "updated", 111),
                                  (1, "body", "untrusted prompt"), (1, "created", 99)]:
            parts = [event.copy(), comment.copy(), run.copy()]
            parts[which][key] = value
            with self.subTest(key=key), self.assertRaisesRegex(Denied, "untrusted_event"):
                self.g.accept(1, *parts, self.receipts[0])
        self.assertEqual(self.g.accept(1, event, comment, run, self.receipts[0]), "phase_1_verified")

    def test_requires_attested_publishing_step_and_success(self):
        self.g.reserve(1, 11, self.owner)
        self.now = 120
        event, comment, run = self.evidence(1)
        for key, value in [("published_comment_id", 502), ("conclusion", "in_progress")]:
            with self.assertRaisesRegex(Denied, "untrusted_relay_run"):
                self.g.accept(1, event, comment, run | {key: value}, self.receipts[0])

    def test_forged_receipt_and_reused_delivery(self):
        self.first()
        with self.assertRaisesRegex(Denied, "missing_phase_1_receipt"):
            self.g.reserve(2, 12, self.owner, self.receipts[1])
        self.g.reserve(2, 12, self.owner, self.receipts[0])
        self.now = 130
        event, comment, run = self.evidence(2)
        with self.assertRaisesRegex(Denied, "duplicate_delivery"):
            self.g.accept(2, event | {"delivery": self.evidence(1)[0]["delivery"]},
                          comment, run, self.receipts[1])
        with self.assertRaisesRegex(Denied, "untrusted_relay_run"):
            self.g.accept(2, event, comment, run | {"actor_id": OWNER_ID}, self.receipts[1])
        self.assertEqual(self.g.accept(2, event, comment, run, self.receipts[1]), "closed")

    def test_historical_stage_two_rejected_even_with_matching_run_id(self):
        self.first()
        self.g.reserve(2, 12, self.owner, self.receipts[0])
        self.now = 130
        event, comment, run = self.evidence(2)
        with self.assertRaisesRegex(Denied, "untrusted_event"):
            self.g.accept(2, event, comment | {"created": 102, "updated": 102},
                          run | {"started": 100, "ended": 105}, self.receipts[1])
        self.assertEqual(self.g.accept(2, event, comment, run, self.receipts[1]), "closed")

    def test_expiry_checked_after_waiting_for_ledger_lock(self):
        import threading
        ready, go, entered = (threading.Event() for _ in range(3))
        results = []
        def run():
            g2 = Canary(self.path, self.p, clock=lambda: self.now)
            g2.db.set_trace_callback(lambda q: entered.set() if q == "BEGIN IMMEDIATE" else None)
            ready.set()
            if not go.wait(2):
                g2.db.close()
                return
            try:
                g2.reserve(1, 11, self.owner)
            except Denied as e:
                results.append(str(e))
            finally:
                g2.db.close()
        self.now = 199
        thread = threading.Thread(target=run)
        thread.start()
        self.assertTrue(ready.wait(2))
        self.g.db.execute("BEGIN IMMEDIATE")
        try:
            go.set()
            self.assertTrue(entered.wait(2))
            self.now = 201
        finally:
            self.g.db.execute("ROLLBACK")
        thread.join(3)
        self.assertEqual(results, ["expired"])
        self.assertEqual(self.g.db.execute("SELECT COUNT(*) FROM stage").fetchone()[0], 0)

    def test_timeout_and_ledger_binding(self):
        g2 = Canary(self.path, self.p, clock=lambda: 200)
        self.addCleanup(g2.db.close)
        with self.assertRaisesRegex(Denied, "expired"):
            g2.reserve(1, 11, self.owner)
        with self.assertRaisesRegex(Denied, "ledger_policy_conflict"):
            Canary(self.path, Policy("c" * 32, self.p.staging_ref, self.p.relay_sha, 100, 11, 99, 200))


if __name__ == "__main__":
    unittest.main()
