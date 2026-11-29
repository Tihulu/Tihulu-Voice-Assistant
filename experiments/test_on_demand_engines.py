# SPDX-License-Identifier: AGPL-3.0-only
import unittest
from dataclasses import replace

from gateway import Refused
from on_demand_engines import Component, Release, discover, plan_install
from science_research import SCIENCE_TOOLS
from science_workflows import WORKFLOWS, propose_workflow


class OnDemandEngineTests(unittest.TestCase):
    def setUp(self):
        self.release = Release("planet_interior_retrieval",
                               "https://github.com/joannegger/plaNETic",
                               "fixture-v1", "a" * 64, "stable", "linux-x64",
                               "b" * 64, (
                                   Component("engine", "engine", "c" * 64, 10, 20),
                                   Component("deps", "dependency", "d" * 64, 20, 40),
                                   Component("model", "weights", "e" * 64, 1000, 2000),
                               ))

    def plan(self, release=None, **overrides):
        values = dict(project="p1", storage_id="external1",
                      storage_identity_digest="f" * 64, compute_profile="local1",
                      selected=("engine", "deps"), max_transfer_bytes=100,
                      free_bytes=100)
        values.update(overrides)
        return plan_install(release or self.release, **values)

    def test_all_intents_discoverable_without_installation(self):
        for intent in SCIENCE_TOOLS:
            self.assertEqual(discover(intent)[-2:], ("catalog_only", "activation_hold"))
        with self.assertRaises(Refused):
            discover("execute_shell")

    def test_heavy_weights_are_opt_in_and_budgeted(self):
        plan = self.plan()
        self.assertEqual((plan.transfer_bytes, plan.peak_staging_bytes), (30, 90))
        with self.assertRaises(Refused):
            self.plan(selected=("engine", "deps", "model"))
        with self.assertRaises(Refused):
            self.plan(free_bytes=89)
        big = self.plan(selected=("engine", "deps", "model"),
                        max_transfer_bytes=1030, free_bytes=3090)
        self.assertEqual((big.transfer_bytes, big.peak_staging_bytes), (1030, 3090))
        self.assertNotEqual(big.target(), plan.target())

    def test_exact_source_and_release_manifest(self):
        for bad in (replace(self.release, source="https://untrusted.example/"),
                    replace(self.release, license_review_digest="unknown"),
                    replace(self.release, components=self.release.components * 2),
                    replace(self.release, components=(
                        replace(self.release.components[0], download_bytes=True),
                        *self.release.components[1:]))):
            with self.assertRaises(Refused):
                self.plan(bad)

    def test_no_implicit_preview_or_missing_required_dependencies(self):
        preview = replace(self.release, channel="preview")
        with self.assertRaises(Refused):
            self.plan(preview)
        self.assertNotEqual(self.plan(preview, allow_preview=True).target(), self.plan().target())
        for selected in (("engine",), ("engine", "deps", "deps"), ("engine", "unknown")):
            with self.assertRaises(Refused):
                self.plan(selected=selected)

    def test_update_destination_version_and_storage_identity_change_target(self):
        original = self.plan()
        for changed in (
            self.plan(replace(self.release, version="fixture-v2")),
            self.plan(previous_release_digest="a" * 64),
            self.plan(storage_identity_digest="1" * 64),
            self.plan(compute_profile="hpc1"),
        ):
            self.assertNotEqual(original.target(), changed.target())
        with self.assertRaises(Refused):
            replace(original, transfer_bytes=1).target()

    def test_workflows_recommend_missing_engines_without_running_or_installing(self):
        for name, stages in WORKFLOWS.items():
            plan = propose_workflow(name, {})
            self.assertEqual(len(plan), len(stages))
            self.assertTrue(all(p[2] == "catalog_only_needs_resolution" for p in plan))
        plan = propose_workflow("planet_interior", {"planet_interior_retrieval": "a" * 64})
        self.assertEqual(plan[1][2], "reviewed_release_present")
        self.assertEqual(plan[1][3], "separate_input_and_execution_review")
        with self.assertRaises(Refused):
            propose_workflow("planet_interior", {"unknown": "a" * 64})

    def test_public_archive_not_installable_and_pluto_variants_distinct(self):
        public = replace(self.release, intent="gaia_catalogue",
                         source="https://gea.esac.esa.int/archive/")
        with self.assertRaises(Refused):
            self.plan(public)
        cpu = discover("plasma_mhd")
        gpu = discover("plasma_mhd_gpu")
        analysis = discover("plasma_output_analysis")
        self.assertEqual({cpu[1], gpu[1], analysis[1]}, {"pluto", "gpluto", "pypluto"})
        for name, intent in (("plasma_cpu", "plasma_mhd"),
                             ("plasma_gpu", "plasma_mhd_gpu")):
            plan = propose_workflow(name, {})
            self.assertEqual([p[0].intent for p in plan], [intent, "plasma_output_analysis"])
            self.assertTrue(all(p[2] == "catalog_only_needs_resolution" for p in plan))
