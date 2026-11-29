# SPDX-License-Identifier: AGPL-3.0-only
import unittest
from gateway import Refused
from observation_methods import METHODS, method_plan
from science_research import SCIENCE_TOOLS


class ObservationMethodTests(unittest.TestCase):
    def test_all_methods_have_inputs_limits_and_known_intents(self):
        for method in METHODS:
            inputs, limits, intents, state = method_plan(method)
            self.assertTrue(inputs and limits and intents)
            self.assertTrue(all(i in SCIENCE_TOOLS for i in intents))
            self.assertEqual(state, "PROPOSED_ACTIVATION_HOLD")

    def test_unknown_methods_do_not_fall_back(self):
        for method in ("execute", "claim_discovery", None):
            with self.assertRaises(Refused):
                method_plan(method)
