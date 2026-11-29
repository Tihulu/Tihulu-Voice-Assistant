# SPDX-License-Identifier: AGPL-3.0-only
from dataclasses import replace
import os
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from gateway import Refused
from colibri_preflight import Scope, Plan, Observation, Resources
from colibri_local_probe import Sample, parse_meminfo, sample_local, review_local_cpu


class LocalProbeTests(unittest.TestCase):
    def setUp(self):
        self.scope = Scope("p", "s", "host", "linux-x64", "store", "g",
                           "a"*64, "b"*64, "c"*64)
        self.plan = Plan(self.scope, "cpu", "chat", "resident", 4096,
                         Resources(200, 0, 400, 2), "d"*64, "e"*64)
        self.obs = Observation(self.scope, self.plan.target(), "cap", 100,
                               Resources(300, 100, 500, 4),
                               True, True, True, True, True)
        self.sample = Sample(self.scope, 100, 1000, 300, 500, 4)

    def review(self, sample=None, obs=None, plan=None, **kwargs):
        args = dict(current_scope=self.scope, current_generation="cap",
                    now=100, opted_in=True)
        args.update(kwargs)
        return review_local_cpu(plan or self.plan, obs or self.obs,
                                sample or self.sample, **args)

    def test_parse_meminfo_exact_and_bounds(self):
        self.assertEqual(parse_meminfo(b"MemTotal: 1024 kB\nMemAvailable: 512 kB\n"),
                         (1048576, 524288))
        for data in (b"", b"MemTotal: 5 kB\n", b"MemTotal: 5 MB\nMemAvailable: 1 kB\n",
                     b"MemTotal: 5 kB\nMemAvailable: 6 kB\n",
                     b"MemTotal: 5 kB\nMemTotal: 5 kB\nMemAvailable: 1 kB\n",
                     b"MemTotal: 5 kB\nMemAvailable: -1 kB\n", b"x"*65537):
            with self.subTest(data=data[:50]), self.assertRaises(Refused):
                parse_meminfo(data)

    def test_disabled_does_not_read_or_inspect_fd(self):
        with patch("colibri_local_probe.os.fstat", side_effect=AssertionError("unexpected IO")):
            self.assertIsNone(sample_local(None, -1))
        self.assertEqual(self.review(opted_in=False), "DISABLED")
        with self.assertRaises(Refused):
            sample_local(self.scope, 0, opted_in=1)

    def test_probe_and_residual_intersect_without_increasing_owner_capacity(self):
        self.assertEqual(self.review(), "REVIEW_ONLY")
        for field, value in (("ram_available", 199), ("disk_available", 399),
                             ("affinity_threads", 1)):
            self.assertEqual(self.review(sample=replace(self.sample, **{field: value})),
                             "RESOURCE_HOLD")
        lower = replace(self.obs, available=Resources(199, 100, 500, 4))
        self.assertEqual(self.review(obs=lower), "RESOURCE_HOLD")

    def test_scope_age_generation_and_gpu_unknown(self):
        self.assertEqual(self.review(now=161), "REFRESH_REQUIRED")
        with self.assertRaises(Refused):
            self.review(now=99)
        with self.assertRaises(Refused):
            self.review(sample=replace(self.sample, scope=replace(self.scope, storage="other")))
        with self.assertRaises(Refused):
            self.review(current_generation="other")
        gpu = replace(self.plan, backend="cuda", peak=Resources(200, 100, 400, 2))
        self.assertEqual(self.review(plan=gpu, obs=replace(self.obs, plan_target=gpu.target())),
                         "GPU_TELEMETRY_REQUIRED")
        with self.assertRaises(Refused):
            self.review(plan=gpu, obs=self.obs)
        self.assertEqual(self.review(plan=gpu, obs=replace(
            self.obs, plan_target=gpu.target(), license_reviewed=False)), "LICENSE_HOLD")

    @unittest.skipUnless(sys.platform == "linux", "Linux telemetry only")
    def test_real_local_readonly_probe_and_regular_file_refusal(self):
        with tempfile.TemporaryDirectory() as directory:
            fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
            try:
                result = sample_local(self.scope, fd, opted_in=True)
                self.assertEqual(result.scope, self.scope)
                self.assertGreater(result.ram_total, 0)
                self.assertGreaterEqual(result.ram_available, 0)
                self.assertGreater(result.affinity_threads, 0)
                self.assertLessEqual(result.checked_at, int(time.monotonic()))
                self.assertEqual(os.listdir(directory), [])
            finally:
                os.close(fd)
            with self.assertRaises(Refused):
                sample_local(self.scope, fd, opted_in=True)
            with tempfile.TemporaryFile(dir=directory) as stream:
                with self.assertRaises(Refused):
                    sample_local(self.scope, stream.fileno(), opted_in=True)
