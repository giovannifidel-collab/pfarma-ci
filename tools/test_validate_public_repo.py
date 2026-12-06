"""Public relay admission regression tests; no credentials, no network."""
import copy
import json
import tempfile
import unittest
from pathlib import Path, PurePosixPath
import validate_public_repo as gate


class PublicBoundary(unittest.TestCase):
    def setUp(self):
        self.original = gate.ROOT
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(setattr, gate, "ROOT", self.original)
        gate.ROOT = Path(self.tmp.name)

    def put(self, path, data):
        p = gate.ROOT / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)

    def test_exact_ref_and_bad_ref(self):
        p = "hive-source-ref.txt"
        self.put(p, b"a" * 40 + b"\n")
        self.assertTrue(gate._allowed(PurePosixPath(p)))
        self.put(p, b"not-a-sha")
        with self.assertRaises(SystemExit):
            gate._allowed(PurePosixPath(p))

    def test_static_pin_and_unknown_paths(self):
        p = "hive-field/.probe"
        self.put(p, b"probe")
        self.assertTrue(gate._allowed(PurePosixPath(p)))
        self.put(p, b"unexpected private data")
        self.assertFalse(gate._allowed(PurePosixPath(p)))
        for name in ("hive-field/private.js", "ops/queen/new-source.mjs", "giochem-new-ref.txt", "new-private.json"):
            self.put(name, b"private source")
            self.assertFalse(gate._allowed(PurePosixPath(name)))

    def test_f7_exact_historical_receipt_only(self):
        name = "f7-source-qualification.json"
        raw = (self.original / name).read_bytes()
        parsed = json.loads(raw)
        self.assertEqual(set(parsed), {"runId", "jobId", "relaySha", "sourceSha", "scopeCount"})
        self.put(name, raw)
        self.assertTrue(gate._allowed(PurePosixPath(name)))
        parsed["scopeCount"] += 1
        self.put(name, json.dumps(parsed).encode())
        self.assertFalse(gate._allowed(PurePosixPath(name)))
        self.put("other-qualification.json", raw)
        self.assertFalse(gate._allowed(PurePosixPath("other-qualification.json")))

    def test_actual_state_envelopes_and_reject_injection(self):
        for name in ("hive-world-state.json", "gio-os-state.json"):
            original = json.loads((self.original / name).read_text())
            self.put(name, json.dumps(original).encode())
            self.assertTrue(gate._allowed(PurePosixPath(name)))
            for edit in ("unknown", "credential"):
                payload = copy.deepcopy(original)
                if edit == "unknown":
                    payload["unexpected_private_data"] = "synthetic"
                else:
                    k = "privacy" if name.startswith("hive") else "source_commit_message"
                    payload[k] = "ghp_" + "x" * 36
                self.put(name, json.dumps(payload).encode())
                with self.assertRaises(SystemExit):
                    gate._allowed(PurePosixPath(name))

    def test_world_repo_and_url_injection(self):
        name = "hive-world-state.json"
        original = json.loads((self.original / name).read_text())
        for path in ("repo", "url", "progress"):
            p = copy.deepcopy(original)
            if path == "repo":
                p["projects"]["hive"]["source"]["repo"] = "someone/private"
            elif path == "url":
                p["projects"]["hive"]["runtime"][0]["url"] = "https://example.invalid"
            else:
                p["projects"]["hive"]["source"]["progress"] = {"unknown": "synthetic"}
            self.put(name, json.dumps(p).encode())
            with self.assertRaises(SystemExit):
                gate._allowed(PurePosixPath(name))


if __name__ == "__main__":
    unittest.main()
