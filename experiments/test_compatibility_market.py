# SPDX-License-Identifier: AGPL-3.0-only
from dataclasses import replace
import unittest
from gateway import Refused
from compatibility_market import Compatibility, RUNNERS, review, runner_refresh_target


class CompatibilityTests(unittest.TestCase):
    def setUp(self):
        self.r = Compatibility("p", "host", "linux-x64", "app", "a"*64,
                               "windows", "wine", "b"*64, "prefix", "c"*64,
                               "g1", "d"*64, "e"*64, "launch")

    def check(self, request=None, observed=None, **changes):
        r = request or self.r
        flags = dict(license_ok=True, smoke_passed=True, isolation_verified=True,
                     adapter_verified=True, scientific_validation=True, host_entitled=True)
        flags.update(changes)
        return review(r, observed or r, **flags)

    def test_runner_families_are_distinct(self):
        self.assertEqual(RUNNERS["proton"][2], "steam")
        self.assertEqual(RUNNERS["darling"][2], "experimental")
        self.assertIsNone(RUNNERS["remote_mac"][1])
        with self.assertRaises(Refused):
            self.check(replace(self.r, runner="darling"))

    def test_exact_application_environment_and_runner_revision(self):
        for change in (dict(application_revision="f"*64), dict(runner_revision="f"*64),
                       dict(environment_digest="f"*64), dict(host="other"),
                       dict(policy="g2"), dict(project="other"), dict(operation="control")):
            with self.assertRaises(Refused):
                self.check(observed=replace(self.r, **change))

    def test_launch_is_not_control_or_science_validation(self):
        self.assertEqual(self.check(adapter_verified=False), "REVIEW_ONLY")
        self.assertEqual(self.check(replace(self.r, operation="control"),
                                    adapter_verified=False), "ADAPTER_HOLD")
        self.assertEqual(self.check(replace(self.r, operation="compute"),
                                    scientific_validation=False), "SCIENTIFIC_VALIDATION_HOLD")

    def test_no_entitlement_or_isolation_is_hold(self):
        self.assertEqual(self.check(host_entitled=False), "ENTITLEMENT_HOLD")
        self.assertEqual(self.check(license_ok=False), "ENTITLEMENT_HOLD")
        self.assertEqual(self.check(isolation_verified=False), "COMPATIBILITY_HOLD")
        self.assertEqual(self.check(smoke_passed=False), "COMPATIBILITY_HOLD")

    def test_unknown_or_unpinned_never_proposed(self):
        for bad in (replace(self.r, runner="shell"), replace(self.r, runner_revision="0"*64),
                    replace(self.r, operation="install"), replace(self.r, platform="mac-arm64")):
            with self.assertRaises(Refused):
                self.check(bad)

    def test_runner_refresh_is_separate_from_application_and_external_host(self):
        target = runner_refresh_target(self.r)
        self.assertEqual((target.source, target.package, target.installed_revision),
                         ("official", "wine", self.r.runner_revision))
        self.assertEqual(runner_refresh_target(replace(self.r, application_revision="f"*64)), target)
        self.assertNotEqual(runner_refresh_target(replace(self.r, runner_revision="f"*64)), target)
        mac = replace(self.r, guest="macos", runner="remote_mac")
        with self.assertRaises(Refused):
            runner_refresh_target(mac)
        with self.assertRaises(Refused):
            self.check(replace(mac, runner="darling", platform="linux-arm64"))
