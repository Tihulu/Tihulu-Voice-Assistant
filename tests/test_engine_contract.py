# SPDX-License-Identifier: AGPL-3.0-only
# Distributed without warranty; see LICENSE for the full terms.
"""Engine Foundry contract tests: a catalog that pins but never runs."""
import unittest
from dataclasses import replace

from tihulu_jarvis.engine_contract import (
    EngineDescriptor, descriptor, pinned_digest, registry,
)
from tihulu_jarvis.voice.m1 import Hold

ORBIT = "orbit-test-particles"
TEMPERATURE = "temperature-series"


class _Checked(unittest.TestCase):
    def checked(self, descriptor):
        from tihulu_jarvis import engine_contract
        return engine_contract._checked(descriptor)


class RegistryTests(unittest.TestCase):
    def test_both_packaged_engines_are_pinned_without_discovery(self):
        cards = registry()
        self.assertEqual(sorted(cards), [ORBIT, TEMPERATURE])
        for engine_id, record in cards.items():
            with self.subTest(engine=engine_id):
                self.assertEqual(record.pinned_digest, record.descriptor.digest())
                self.assertEqual(record.descriptor.engine_id, engine_id)
                self.assertFalse(record.descriptor.host_io)

    def test_the_contract_exposes_no_execution_entry_point(self):
        from tihulu_jarvis import engine_contract
        public = {name.lower() for name in dir(engine_contract) if not name.startswith("_")}
        for forbidden in ("run", "execute", "apply", "invoke", "call"):
            self.assertNotIn(forbidden, public,
                             "the contract must not become a second execution authority")

    def test_a_descriptor_change_moves_the_pin(self):
        base = descriptor(ORBIT)
        moved = replace(base, evidence=base.evidence + ("extra_evidence",))
        self.assertNotEqual(base.digest(), moved.digest())
        self.assertEqual(descriptor(ORBIT).digest(), base.digest())

    def test_an_unknown_engine_is_refused_by_name(self):
        with self.assertRaisesRegex(Hold, "engine_not_registered"):
            descriptor("no-such-engine")
        with self.assertRaisesRegex(Hold, "engine_not_registered"):
            descriptor("")

    def test_a_pinned_digest_is_stable_and_hex(self):
        for engine_id in (ORBIT, TEMPERATURE):
            with self.subTest(engine=engine_id):
                digest = pinned_digest(engine_id)
                self.assertEqual(len(digest), 64)
                self.assertEqual(digest, digest.lower())
                int(digest, 16)


class CheckedTests(_Checked):
    def test_a_host_io_engine_is_refused(self):
        with self.assertRaisesRegex(Hold, "engine_host_io_refused"):
            self.checked(replace(descriptor(ORBIT), host_io=True))

    def test_an_unstated_host_io_is_refused(self):
        with self.assertRaisesRegex(Hold, "engine_host_io_must_be_stated"):
            self.checked(replace(descriptor(ORBIT), host_io=1))

    def test_empty_identity_or_lists_are_refused(self):
        cases = (
            (replace(descriptor(ORBIT), engine_id=" "), "engine_engine_id_required"),
            (replace(descriptor(ORBIT), version=""), "engine_version_required"),
            (replace(descriptor(ORBIT), layers=()), "engine_layers_required"),
            (replace(descriptor(ORBIT), inputs=("ok", " ")), "engine_inputs_entries"),
            (replace(descriptor(ORBIT), evidence=("ok", 3)), "engine_evidence_entries"),
        )
        for candidate, reason in cases:
            with self.subTest(reason=reason):
                with self.assertRaisesRegex(Hold, reason):
                    self.checked(candidate)

    def test_a_well_formed_descriptor_passes_unchanged(self):
        original = descriptor(TEMPERATURE)
        self.assertIs(self.checked(original), original)

    def test_a_foreign_descriptor_object_is_refused(self):
        with self.assertRaisesRegex(Hold, "engine_descriptor_required"):
            self.checked(object())
        with self.assertRaisesRegex(Hold, "engine_descriptor_required"):
            self.checked({"engine_id": ORBIT})