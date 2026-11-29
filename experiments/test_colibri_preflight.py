# SPDX-License-Identifier: AGPL-3.0-only
from dataclasses import replace
import unittest

from gateway import Refused
from colibri_preflight import Scope, Resources, Plan, Observation, preflight, market_target


class ColibriPreflightTests(unittest.TestCase):
    def setUp(self):
        self.scope = Scope("p1", "s1", "host1", "linux-x64", "disk1", "g1",
                           "a"*64, "b"*64, "c"*64)
        self.plan = Plan(self.scope, "cuda", "chat", "resident", 4096,
                         Resources(2000, 1000, 4000, 4), "d"*64, "e"*64)
        self.obs = Observation(self.scope, self.plan.target(), "cap1", 100,
                               Resources(3000, 2000, 5000, 8),
                               True, True, True, True, True)

    def check(self, plan=None, obs=None, **kwargs):
        p = plan or self.plan
        o = obs or replace(self.obs, plan_target=p.target())
        args = dict(current_scope=self.scope, current_generation="cap1",
                    now=100, opted_in=True)
        args.update(kwargs)
        return preflight(p, o, **args)

    def test_opt_in_is_required_and_no_authority(self):
        self.assertEqual(self.check(opted_in=False), "DISABLED")
        self.assertEqual(self.check(), "REVIEW_ONLY")
        self.assertEqual(market_target(self.scope, installed=False).installed_revision, None)
        self.assertEqual(market_target(self.scope, installed=True).installed_revision,
                         self.scope.engine_digest)

    def test_all_scope_and_plan_changes_refused(self):
        for field, value in (("project", "p2"), ("session", "s2"), ("host", "h2"),
                             ("platform", "other"), ("storage", "other"),
                             ("policy", "g2"), ("model_digest", "f"*64),
                             ("engine_digest", "f"*64), ("config_digest", "f"*64)):
            with self.subTest(field=field), self.assertRaises(Refused):
                self.check(obs=replace(self.obs, scope=replace(self.scope, **{field: value})))
        for plan in (replace(self.plan, context=8192), replace(self.plan, workload="batch"),
                     replace(self.plan, peak=Resources(2000, 1000, 4001, 4))):
            with self.assertRaises(Refused):
                self.check(plan, self.obs)

    def test_stale_future_and_generation_drift(self):
        self.assertEqual(self.check(now=161), "REFRESH_REQUIRED")
        with self.assertRaises(Refused):
            self.check(now=99)
        with self.assertRaises(Refused):
            self.check(current_generation="cap2")

    def test_each_resource_bound_independently(self):
        for field, value in (("ram", 1999), ("vram", 999), ("disk", 3999),
                             ("threads", 3)):
            self.assertEqual(self.check(obs=replace(self.obs, available=replace(
                self.obs.available, **{field: value}))), "RESOURCE_HOLD")
        self.assertEqual(self.check(obs=replace(self.obs, available=self.plan.peak)),
                         "REVIEW_ONLY")

    def test_independent_compatibility_license_and_isolation(self):
        for field, expected in (("backend_supported", "COMPATIBILITY_HOLD"),
                                ("model_supported", "COMPATIBILITY_HOLD"),
                                ("license_reviewed", "LICENSE_HOLD"),
                                ("isolation_reviewed", "ISOLATION_HOLD")):
            self.assertEqual(self.check(obs=replace(self.obs, **{field: False})), expected)

    def test_streaming_requires_explicit_interactive_review_and_healthy_storage(self):
        plan = replace(self.plan, placement="streamed")
        self.assertEqual(self.check(plan), "INTERACTIVE_LATENCY_REVIEW")
        self.assertEqual(self.check(plan, allow_streamed_chat=True), "REVIEW_ONLY")
        obs = replace(self.obs, plan_target=plan.target(), storage_healthy=False)
        self.assertEqual(self.check(plan, obs, allow_streamed_chat=True), "STORAGE_HOLD")
        self.assertEqual(self.check(replace(plan, workload="batch")), "REVIEW_ONLY")

    def test_invalid_budget_and_backend_are_not_coerced(self):
        for plan in (replace(self.plan, context=True),
                     replace(self.plan, backend="cpu"),
                     replace(self.plan, peak=Resources(0, 1000, 4000, 4)),
                     replace(self.plan, peak=Resources(2000, 1000, -1, 4)),
                     replace(self.plan, placement="streamed", peak=Resources(2000,1000,0,4))):
            with self.assertRaises(Refused):
                plan.target()
        with self.assertRaises(Refused):
            self.check(opted_in=1)
