# SPDX-License-Identifier: AGPL-3.0-only
# Distributed without warranty; see LICENSE for the full terms.
"""Market engine cards: the Foundry pins rendered as truthful plain data."""
import json
import unittest
from dataclasses import replace

from tihulu_jarvis.engine_contract import EngineRecord, registry
from tihulu_jarvis.market import engine_cards


class EngineCardTests(unittest.TestCase):
    def test_every_pinned_engine_has_one_card_with_its_pin(self):
        cards = engine_cards()
        self.assertEqual(len(cards), len(registry()))
        for card in cards:
            with self.subTest(engine=card["engine_id"]):
                self.assertEqual(card["pinned_digest"], registry()[card["engine_id"]].pinned_digest)

    def test_cards_are_sorted_bounded_plain_data(self):
        text = json.dumps(engine_cards(), sort_keys=True)
        back = json.loads(text)
        self.assertEqual(back, list(engine_cards()))
        self.assertEqual([c["engine_id"] for c in back], sorted(c["engine_id"] for c in back))

    def test_a_card_claims_no_test_or_lifecycle_status(self):
        forbidden_values = {"tested", "verified", "active", "installed", "working",
                            "downloadable", "approved"}
        for card in engine_cards():
            for key, value in card.items():
                if isinstance(value, str):
                    self.assertNotIn(value.lower(), forbidden_values,
                                     "%s must not claim %s" % (key, value))

    def test_a_new_registered_engine_appears_on_its_own(self):
        pinned = registry()["orbit-test-particles"]
        extra_descriptor = replace(pinned.descriptor, engine_id="candidate-engine")
        records = dict(registry())
        records["candidate-engine"] = EngineRecord(extra_descriptor, extra_descriptor.digest())
        cards = {c["engine_id"]: c for c in engine_cards(records)}
        self.assertIn("candidate-engine", cards)
        self.assertEqual(cards["candidate-engine"]["pinned_digest"], extra_descriptor.digest())

    def test_a_moved_pin_moves_the_card(self):
        pinned = registry()["temperature-series"]
        moved = replace(pinned.descriptor, version="temperature_engine@revision")
        cards = {c["engine_id"]: c for c in engine_cards({"temperature-series":
                                                          EngineRecord(moved, moved.digest())})}
        self.assertNotEqual(cards["temperature-series"]["pinned_digest"], pinned.pinned_digest)
        self.assertEqual(cards["temperature-series"]["version"], "temperature_engine@revision")