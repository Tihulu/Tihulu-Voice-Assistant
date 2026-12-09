# SPDX-License-Identifier: AGPL-3.0-only
# Distributed without warranty; see LICENSE for the full terms.
"""Release-record tests: the hand-off answer is measured, stated, checkable."""
import json
import os
import unittest
from pathlib import Path

from tools.release_record import module_digests, record

ROOT = Path(__file__).resolve().parents[1]


class ModuleDigestTests(unittest.TestCase):
    def test_every_shipped_module_is_listed_with_a_digest(self):
        digests = module_digests(ROOT)
        self.assertIn("src/tihulu_jarvis/usage.py", digests)
        for path, digest in digests.items():
            with self.subTest(path=path):
                self.assertEqual(len(digest), 64)
                self.assertEqual(digest, digest.lower())

    def test_the_digest_moves_when_a_module_changes(self):
        from tools.release_record import PACKAGE
        target = ROOT / PACKAGE / "usage.py"
        original = target.read_bytes()
        try:
            target.write_bytes(original.replace(b"resident_mib", b"resident_mib2"))
            moved = module_digests(ROOT)
        finally:
            target.write_bytes(original)
        self.assertNotEqual(moved["src/tihulu_jarvis/usage.py"],
                            module_digests(ROOT)["src/tihulu_jarvis/usage.py"])

    def test_the_record_is_bounded_plain_data(self):
        body = record(ROOT)
        text = json.dumps(body, sort_keys=True)
        self.assertEqual(json.loads(text)["module_count"], body["module_count"])
        self.assertGreater(body["module_count"], 40)
        self.assertEqual(body["evidence"]["note"][:13], "tests are run")

    def test_the_tree_digest_is_stable_and_hex(self):
        first = record(ROOT)["tree_digest"]
        self.assertEqual(len(first), 64)
        self.assertEqual(first, first.lower())
        self.assertEqual(record(ROOT)["tree_digest"], first)

    def test_a_stateful_evidence_field_is_carried(self):
        body = record(ROOT, {"suite": "703 tests OK (6 skipped)"})
        self.assertEqual(body["evidence"]["suite"], "703 tests OK (6 skipped)")

    def test_a_missing_tree_is_refused(self):
        with self.assertRaises(SystemExit):
            record(ROOT / "docs")