# SPDX-License-Identifier: AGPL-3.0-only
import unittest
from dataclasses import replace
from hashlib import sha256
from gateway import Refused
from observatory_reduction import REDUCTION_ROUTES, ReductionRecipe, reduction_proposal
from science_research import SCIENCE_TOOLS


class ObservatoryReductionTests(unittest.TestCase):
    def recipe(self, mission):
        cal, _, instruments = REDUCTION_ROUTES[mission]
        return ReductionRecipe(mission, instruments[0], "obs1", "a" * 64,
                               cal, "context-v1", "b" * 64, "fixture-v1")

    def test_each_mission_selects_its_own_calibration_and_engine(self):
        for mission, (_, intent, _) in REDUCTION_ROUTES.items():
            recipe = self.recipe(mission)
            call, data = reduction_proposal(recipe, "bundle1", "staged1")
            self.assertEqual(call.adapter, SCIENCE_TOOLS[intent].adapter)
            self.assertEqual(dict(call.args)["digest"], sha256(data).hexdigest())

    def test_wrong_calibration_instrument_and_paths_refused(self):
        r = self.recipe("chandra")
        for bad in (replace(r, calibration_system="jwst_crds"),
                    replace(r, instrument="miri"),
                    replace(r, calibration_context="/tmp/caldb"),
                    replace(r, calibration_digest="unknown"),
                    replace(r, mission="unsupported")):
            with self.assertRaises(Refused):
                reduction_proposal(bad, "bundle1", "staged1")
        with self.assertRaises(Refused):
            reduction_proposal(r, "bundle1", "bundle1")

    def test_changes_to_context_bytes_and_pipeline_version_change_proposal(self):
        r = self.recipe("jwst")
        call, data = reduction_proposal(r, "bundle1", "staged1")
        for changed in (replace(r, calibration_context="context-v2"),
                        replace(r, calibration_digest="c" * 64),
                        replace(r, input_digest="d" * 64),
                        replace(r, pipeline_version="fixture-v2")):
            other, other_data = reduction_proposal(changed, "bundle1", "staged1")
            self.assertNotEqual(data, other_data)
            self.assertNotEqual(call, other)
