# SPDX-License-Identifier: AGPL-3.0-only
# Distributed without warranty; see LICENSE for the full terms.
"""Blender bridge tests: the production vocabulary and the envelope, no render."""
import json
import unittest

from tihulu_jarvis.blender_bridge import describe, presence, request
from tihulu_jarvis.voice.m1 import Hold


class DescribeTests(unittest.TestCase):
    def test_the_family_is_described_with_its_pin_and_license(self):
        card = describe()
        self.assertEqual(len(card["roles"]), 10)
        self.assertEqual(card["entry"], ["pilot"])
        self.assertEqual(card["license"], "MIT")
        self.assertEqual(len(card["pin"]), 40)
        self.assertEqual(card["gates"], ["admission", "criteria", "fidelity",
                                         "evidence", "client-judgement"])
        self.assertEqual(card["tiers"], ["high", "stylized"])

    def test_the_card_is_bounded_plain_data(self):
        text = json.dumps(describe(), sort_keys=True)
        self.assertEqual(json.loads(text), describe())


class PresenceTests(unittest.TestCase):
    def test_presence_is_measured_without_launching_anything(self):
        found = presence()
        self.assertIsInstance(found, dict)
        self.assertTrue(set(found) <= {"blender", "blender-4.2", "blender-5.0"})
        for name, path in found.items():
            with self.subTest(binary=name):
                self.assertIsInstance(path, str)


class RequestTests(unittest.TestCase):
    def test_a_production_envelope_carries_the_skill_pin_and_owner_gate(self):
        built = request("pilot", "A red paper boat crossing a bowl.", "high",
                        ("admission", "criteria", "fidelity", "client-judgement"))
        body = json.loads(built.envelope()["body"])
        self.assertEqual(body["role"], "pilot")
        self.assertEqual(body["tier"], "high")
        self.assertEqual(body["pin"], describe()["pin"])
        self.assertEqual(body["client_judgement"], "owner")
        self.assertEqual(body["gates"][-1], "client-judgement")
        self.assertEqual(len(built.envelope()["sha256"]), 64)

    def test_every_production_enters_through_the_pilot(self):
        for role in ("modeling", "rigging", "body-animation", "hands-contacts",
                     "lookdev", "mise-en-scene", "staging", "finishing",
                     "quality-review"):
            with self.subTest(role=role):
                with self.assertRaisesRegex(Hold, "blender_role_not_an_entry"):
                    request(role, "a brief", "high")

    def test_an_unknown_role_gate_or_tier_is_refused(self):
        with self.assertRaisesRegex(Hold, "blender_unknown_role"):
            request("director", "a brief", "high")
        for gate in ("vibes", "", None, 7):
            with self.subTest(gate=gate):
                with self.assertRaisesRegex(Hold, "blender_unknown_gate"):
                    request("pilot", "a brief", "high", (gate,))
        for tier in ("cinematic", "", None, "AAA"):
            with self.subTest(tier=tier):
                with self.assertRaisesRegex(Hold, "blender_unknown_tier"):
                    request("pilot", "a brief", tier)
        # The skill's own linter rejects adjective tiers; this bridge refuses
        # them by name before any envelope exists.
        self.assertNotIn("cinematic", describe()["tiers"])

    def test_an_unstated_or_oversized_brief_is_refused(self):
        for brief in ("", "   ", None, 7):
            with self.subTest(brief=brief):
                with self.assertRaisesRegex(Hold, "blender_brief_required"):
                    request("pilot", brief, "high")
        with self.assertRaisesRegex(Hold, "blender_brief_too_large"):
            request("pilot", "x" * (16 * 1024 + 2), "high")

    def test_a_gate_list_is_required_and_bounded(self):
        for gates in ((), None, "admission", 7):
            with self.subTest(gates=gates):
                with self.assertRaisesRegex(Hold, "blender_gates_required"):
                    request("pilot", "a brief", "high", gates)
        with self.assertRaisesRegex(Hold, "blender_too_many_gates"):
            request("pilot", "a brief", "high",
                    tuple("admission" for _ in range(25)))


class BoundaryTests(unittest.TestCase):
    def test_the_bridge_renders_and_starts_nothing(self):
        from tihulu_jarvis import blender_bridge
        import inspect
        text = inspect.getsource(blender_bridge)
        for marker in ("subprocess", "os.system", "popen", "exec(", "bpy", "socket"):
            self.assertNotIn(marker, text,
                             "no render may live in this module: %s" % marker)
        public = {name.lower() for name in dir(blender_bridge) if not name.startswith("_")}
        for forbidden in ("render", "run", "start", "exec", "compile", "call"):
            self.assertNotIn(forbidden, public,
                             "the bridge must not render: %s" % forbidden)