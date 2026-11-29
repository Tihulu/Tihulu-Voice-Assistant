# SPDX-License-Identifier: AGPL-3.0-only
import unittest
from dataclasses import replace

from gateway import Refused
from on_demand_engines import Component, ModelCheckpoint, Release, plan_install
from timesfm_forecast import Forecast, ForecastReport, review_report


class TimesFMTests(unittest.TestCase):
    def setUp(self):
        self.model = ModelCheckpoint(
            "https://huggingface.co/google/timesfm-2.5-200m-pytorch",
            "a" * 40, "Apache-2.0", "e" * 64)
        self.release = Release("time_series_forecast",
            "https://github.com/google-research/timesfm",
            "fixture-v1", "a" * 64, "stable", "linux-x64", "b" * 64, (
                Component("engine", "engine", "c" * 64, 10, 20),
                Component("deps", "dependency", "d" * 64, 20, 40),
                Component("model.safetensors", "weights", "e" * 64, 1000, 2000),
            ), self.model)
        self.request = Forecast("input", "a" * 64, "e" * 64, "c" * 64,
                                "fixture-v1", (0, 5, 10), (1.0, 2.0, 3.0),
                                5, 10, 2, "K", "TAI seconds", "staged")
        self.report = ForecastReport(self.request.target(), "attempt1", True, True,
                                     (15, 20), (4., 5.), ((1.,)*9, (2.,)*9))

    def plan(self, release=None, **overrides):
        opts = dict(project="p1", storage_id="local1", storage_identity_digest="f"*64,
                    compute_profile="local1", selected=("engine", "deps", "model.safetensors"),
                    max_transfer_bytes=1030, free_bytes=3090)
        opts.update(overrides)
        return plan_install(release or self.release, **opts)

    def test_checkpoint_and_optional_download_budget(self):
        plan = self.plan()
        self.assertEqual((plan.transfer_bytes, plan.peak_staging_bytes), (1030, 3090))
        small = self.plan(selected=("engine", "deps"), max_transfer_bytes=30, free_bytes=90)
        self.assertNotEqual(small.target(), plan.target())
        with self.assertRaises(Refused):
            self.plan(free_bytes=3089)

    def test_restricted_model_and_unpinned_source_refused(self):
        for model in (None, replace(self.model, revision="main"),
                      replace(self.model, revision="0"*40),
                      replace(self.model, license="timesfm-non-commercial-license-v1.0"),
                      replace(self.model, source="https://huggingface.co/google/timesfm-3.0-pytorch"),
                      replace(self.model, weights_sha256="f"*64)):
            with self.subTest(model=model), self.assertRaises(Refused):
                self.plan(replace(self.release, model=model))

    def test_model_revision_binds_install_proposal(self):
        changed = replace(self.release, model=replace(self.model, revision="b"*40))
        self.assertNotEqual(self.plan(changed).target(), self.plan().target())

    def test_forecast_input_is_regular_finite_and_cutoff_bound(self):
        for bad in (replace(self.request, ticks=(0, 4, 10)),
                    replace(self.request, cutoff=5),
                    replace(self.request, values=(1., float("nan"), 2.)),
                    replace(self.request, values=(1., True, 2.)),
                    replace(self.request, values=(1., 10**1000, 2.)),
                    replace(self.request, horizon=1001),
                    replace(self.request, units=""),
                    replace(self.request, output="input")):
            with self.assertRaises(Refused):
                bad.target()

    def test_capability_binds_data_and_model_without_network(self):
        call = self.request.capability()
        self.assertEqual(call.adapter, "timesfm")
        self.assertEqual(dict(call.args)["digest"], self.request.target())
        for bad in (replace(self.request, model_digest="f"*64),
                    replace(self.request, values=(1., 2., 4.)),
                    replace(self.request, horizon=3)):
            self.assertNotEqual(bad.capability().args, call.args)

    def test_report_shape_and_stale_attempt_refused(self):
        self.assertEqual(review_report(self.request, self.report, "attempt1"),
                         "SHAPE_CHECKED_CALIBRATION_UNVERIFIED")
        for bad in (replace(self.report, target="b"*64),
                    replace(self.report, attempt="old"),
                    replace(self.report, drained=False),
                    replace(self.report, ticks=(15, 21)),
                    replace(self.report, point=(float("inf"), 2.)),
                    replace(self.report, quantiles=((2., 1.) + (2.,)*7, (2.,)*9)),
                    replace(self.report, quantiles=((2.,)*8, (2.,)*9))):
            with self.assertRaises(Refused):
                review_report(self.request, bad, "attempt1")
