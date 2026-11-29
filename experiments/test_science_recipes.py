# SPDX-License-Identifier: AGPL-3.0-only
import unittest
from dataclasses import replace
from hashlib import sha256
from gateway import Refused
from science_recipes import DemRecipe, ManimRecipe, recipe_proposal


class ScienceRecipeTests(unittest.TestCase):
    def setUp(self):
        self.scene = ManimRecipe("orbit_xy", 10, 128, "preview")
        self.dem = DemRecipe(100, 0.01, 2500, 1.62, 0.5, 1000, 42)

    def test_recipe_digest_binds_template_and_all_parameters(self):
        for recipe, changed, adapter in (
            (self.scene, replace(self.scene, samples=129), "manim"),
            (self.dem, replace(self.dem, gravity_m_s2=9.81), "yade_mcp"),
        ):
            call, data = recipe_proposal(recipe, "fixture-v1", "recipe1", "output1")
            other, other_data = recipe_proposal(changed, "fixture-v1", "recipe1", "output1")
            self.assertEqual(call.adapter, adapter)
            self.assertEqual(dict(call.args)["digest"], sha256(data).hexdigest())
            self.assertNotEqual(data, other_data)
            self.assertNotEqual(call, other)
            self.assertEqual(data, recipe.canonical())

    def test_scene_rejects_code_and_unbounded_parameters(self):
        for changed in (replace(self.scene, template="import os"),
                        replace(self.scene, quality="4k"),
                        replace(self.scene, duration_seconds=61),
                        replace(self.scene, duration_seconds=True),
                        replace(self.scene, samples=4097)):
            with self.assertRaises(Refused):
                changed.canonical()

    def test_dem_rejects_nonfinite_negative_and_oversized_inputs(self):
        for changed in (replace(self.dem, gravity_m_s2=float("nan")),
                        replace(self.dem, radius_m=float("inf")),
                        replace(self.dem, radius_m=0),
                        replace(self.dem, particles=2001),
                        replace(self.dem, density_kg_m3=-1),
                        replace(self.dem, friction_coefficient=True),
                        replace(self.dem, max_steps=100001),
                        replace(self.dem, seed=-1)):
            with self.assertRaises(Refused):
                changed.canonical()

    def test_recipe_cannot_escape_artifact_handle_or_overwrite(self):
        for recipe in (self.scene, self.dem):
            with self.assertRaises(Refused):
                recipe_proposal(recipe, "fixture-v1", "/tmp/script", "output1")
            with self.assertRaises(Refused):
                recipe_proposal(recipe, "fixture-v1", "recipe1", "recipe1")
        with self.assertRaises(Refused):
            recipe_proposal({"script": "print(1)"}, "fixture-v1", "recipe1", "output1")


if __name__ == "__main__":
    unittest.main()
