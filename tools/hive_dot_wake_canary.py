"""Bounded S1-to-Dot qualification gate. No network or production dependencies."""
from __future__ import annotations

import re
import sqlite3
import time
from contextlib import contextmanager
from dataclasses import dataclass

RELAY = "giovannifidel-collab/pfarma-ci"
TARGET = RELAY  # Only an isolated relay PR: a repo-scoped token cannot write to HIVE.
OWNER_ID = 305755860
BOT_ID = 41898282  # github-actions[bot], require trusted GitHub API observation
FLOW = ".github/workflows/queen-s1-event-ingress.yml"
HEX40 = re.compile(r"[a-f0-9]{40}")
HEX64 = re.compile(r"[a-f0-9]{64}")
UUID = re.compile(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")


class Denied(ValueError):
    """Stop without dispatching or changing the ledger."""


@dataclass(frozen=True)
class Policy:
    nonce: str
    staging_ref: str
    relay_sha: str
    workflow_id: int
    owner_run_id: int
    pr: int
    expires_at: int


class Canary:
    """One durable SQLite ledger per mission; external uncertain sends are not retried."""

    def __init__(self, path, policy, *, clock=time.time):
        if (
            not re.fullmatch(r"[a-f0-9]{32}", policy.nonce)
            or not policy.staging_ref.startswith("refs/heads/dot/s1-qualification-")
            or not HEX40.fullmatch(policy.relay_sha)
            or min(policy.pr, policy.owner_run_id, policy.workflow_id) < 1
        ):
            raise Denied("invalid_policy")
        self.p, self.clock = policy, clock
        self.db = sqlite3.connect(path, isolation_level=None, timeout=5)
        self.db.execute("""CREATE TABLE IF NOT EXISTS mission (
          singleton INTEGER PRIMARY KEY CHECK(singleton=1), binding TEXT NOT NULL)""")
        self.db.execute("""CREATE TABLE IF NOT EXISTS stage (
          phase INTEGER PRIMARY KEY CHECK(phase IN (1,2)), run INTEGER NOT NULL UNIQUE,
          event TEXT UNIQUE, comment INTEGER UNIQUE, receipt TEXT UNIQUE,
          reserved_at INTEGER NOT NULL, verified_at INTEGER)""")
        binding = repr(policy)
        with self.tx():
            self.db.execute("INSERT OR IGNORE INTO mission VALUES (1,?)", (binding,))
            if self.db.execute("SELECT binding FROM mission").fetchone()[0] != binding:
                raise Denied("ledger_policy_conflict")

    @contextmanager
    def tx(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            self.db.execute("ROLLBACK")
            raise
        self.db.execute("COMMIT")

    def fresh(self):
        now = int(self.clock())
        if now >= self.p.expires_at:
            raise Denied("expired")
        return now

    def owner(self, r):
        """r is independently fetched via authenticated GitHub Actions REST, never the comment body."""
        p = self.p
        if not (
            r.get("id") == p.owner_run_id and r.get("actor_id") == OWNER_ID
            and r.get("triggering_actor_id") == OWNER_ID and r.get("attempt") == 1
            and r.get("repository") == RELAY and r.get("event") == "workflow_dispatch"
            and r.get("path") == FLOW and r.get("workflow_id") == p.workflow_id
            and r.get("ref") == p.staging_ref and r.get("head_sha") == p.relay_sha
            and r.get("authorized_nonce") == p.nonce and r.get("authorized_pr") == p.pr
            and r.get("authorized_expires_at") == p.expires_at
        ):
            raise Denied("invalid_owner_authority")

    def reserve(self, phase, run_id, owner_proof, previous_receipt=None):
        """Reserve once before sending. Phase 2 needs the committed phase-1 receipt."""
        self.owner(owner_proof)
        with self.tx():
            now = self.fresh()
            if phase == 1:
                if run_id != self.p.owner_run_id or previous_receipt is not None:
                    raise Denied("invalid_phase_1")
            elif phase == 2:
                proof = self.db.execute("SELECT receipt FROM stage WHERE phase=1").fetchone()
                if not proof or proof[0] is None or previous_receipt != proof[0] or run_id == self.p.owner_run_id:
                    raise Denied("missing_phase_1_receipt")
            else:
                raise Denied("terminal_after_phase_2")
            if type(run_id) is not int or run_id < 1:
                raise Denied("invalid_run_id")
            try:
                self.db.execute("INSERT INTO stage(phase,run,reserved_at) VALUES (?,?,?)", (phase, run_id, now))
            except sqlite3.IntegrityError as e:
                raise Denied("duplicate_or_uncertain_send") from e
        return f"HIVE-DOT-S1:{self.p.nonce}:{phase}:{run_id}"

    def accept(self, phase, event, comment, relay_run, receipt):
        """Consume an exact GitHub event after independent run and comment readbacks."""
        p = self.p
        if phase not in (1, 2) or not HEX64.fullmatch(receipt):
            raise Denied("invalid_receipt")
        with self.tx():
            now = self.fresh()
            row = self.db.execute("SELECT run,event,reserved_at FROM stage WHERE phase=?", (phase,)).fetchone()
            if not row or row[1] is not None:
                raise Denied("not_pending_or_duplicate")
            run, _, reserved_at = row
            earliest_run = reserved_at
            if phase == 2:
                verified = self.db.execute("SELECT verified_at FROM stage WHERE phase=1").fetchone()
                if not verified or verified[0] is None:
                    raise Denied("missing_phase_1_receipt")
                earliest_run = max(earliest_run, verified[0])
            if phase == 1:
                self.owner(relay_run)
            if not (
                relay_run.get("id") == run and relay_run.get("workflow_id") == p.workflow_id
                and relay_run.get("path") == FLOW and relay_run.get("repository") == RELAY
                and relay_run.get("ref") == p.staging_ref and relay_run.get("head_sha") == p.relay_sha
                and relay_run.get("attempt") == 1
                and relay_run.get("conclusion") == "success"
                and relay_run.get("event") == "workflow_dispatch"
                and relay_run.get("actor_id") == (OWNER_ID if phase == 1 else BOT_ID)
                and relay_run.get("triggering_actor_id") == (OWNER_ID if phase == 1 else BOT_ID)
                and relay_run.get("published_comment_id") == event.get("comment_id")
            ):
                raise Denied("untrusted_relay_run")
            if not (
                event.get("action") == "created" and event.get("event_type") == "issue_comment"
                and event.get("repository") == TARGET and event.get("pr") == p.pr
                and event.get("actor_id") == BOT_ID and UUID.fullmatch(event.get("delivery", ""))
                and type(event.get("comment_id")) is int and event["comment_id"] > 0
                and comment.get("id") == event["comment_id"]
                and comment.get("repository") == TARGET and comment.get("pr") == p.pr
                and comment.get("author_id") == BOT_ID and comment.get("type") == "Bot"
                and comment.get("created") == comment.get("updated")
                and type(comment.get("created")) is int
                and type(relay_run.get("started")) is int and type(relay_run.get("ended")) is int
                and (phase == 1 or relay_run["started"] >= earliest_run)
                and max(reserved_at, relay_run["started"]) <= comment["created"] <= relay_run["ended"] <= now
                and comment.get("body") == f"HIVE-DOT-S1:{p.nonce}:{phase}:{run}"
            ):
                raise Denied("untrusted_event_or_comment")
            try:
                self.db.execute("UPDATE stage SET event=?,comment=?,receipt=?,verified_at=? WHERE phase=?",
                                (event["delivery"], comment["id"], receipt, now, phase))
            except sqlite3.IntegrityError as e:
                raise Denied("duplicate_delivery_comment_or_receipt") from e
        return "closed" if phase == 2 else "phase_1_verified"
