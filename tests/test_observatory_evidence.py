# SPDX-License-Identifier: AGPL-3.0-only
# Distributed without warranty; see LICENSE for the full terms.
"""Evidence-stage tests: the reviewed chain, complete or refused."""
import unittest

from tihulu_jarvis.observatory_evidence import assemble
from tihulu_jarvis.observatory import STAGES
from tihulu_jarvis.voice.m1 import Hold

D = "a" * 64


def full(**overrides):
    stages = [(name, D) for name in STAGES]
    for index, (name, digest) in enumerate(stages):
        if name in overrides:
            stages[index] = (name, overrides[name])
    return stages


class AssembleTests(unittest.TestCase):
    def test_a_complete_chain_assembles_with_its_digest(self):
        record = assemble("nasa", "a stated objective", full())
        self.assertEqual([entry["stage"] for entry in record.manifest()], list(STAGES))
        self.assertEqual(len(record.digest()), 64)
        self.assertEqual(record.agency, "nasa")
        self.assertEqual(record.objective, "a stated objective")

    def test_a_changed_stage_moves_the_chain_digest(self):
        first = assemble("nasa", "objective", full())
        second = assemble("nasa", "objective", full(fetch="b" * 64))
        self.assertNotEqual(first.digest(), second.digest())
        self.assertEqual(assemble("nasa", "objective", full()).digest(), first.digest())

    def test_a_missing_or_extra_stage_is_refused(self):
        with self.assertRaisesRegex(Hold, "evidence_stage_order"):
            assemble("nasa", "objective", full()[:-1])
        with self.assertRaisesRegex(Hold, "evidence_stage_order"):
            assemble("nasa", "objective", full() + [("evidence", D)])
        with self.assertRaisesRegex(Hold, "evidence_stage_order"):
            assemble("nasa", "objective", list(reversed(full())))
        with self.assertRaisesRegex(Hold, "evidence_stage_order"):
            assemble("nasa", "objective", [("fetch", D), ("parse", D)])

    def test_a_non_digest_stage_value_is_refused(self):
        for digest in ("", "short", None, 7, D[:32]):
            with self.subTest(digest=digest):
                with self.assertRaisesRegex(Hold, "evidence_stage_digest"):
                    assemble("nasa", "objective", full(fetch=digest))

    def test_an_unstated_operation_is_refused(self):
        for agency, objective in (("", "o"), ("  ", "o"), (None, "o"),
                                  ("nasa", ""), ("nasa", "  "), ("nasa", None)):
            with self.subTest(agency=agency, objective=objective):
                with self.assertRaisesRegex(Hold, "evidence"):
                    assemble(agency, objective, full())

    def test_a_foreign_stage_set_is_refused(self):
        for stages in ("fetch", 7, None, {"fetch": D}):
            with self.subTest(stages=type(stages).__name__):
                with self.assertRaisesRegex(Hold, "evidence_stages_required"):
                    assemble("nasa", "objective", stages)