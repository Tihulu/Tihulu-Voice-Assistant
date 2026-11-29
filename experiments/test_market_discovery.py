# SPDX-License-Identifier: AGPL-3.0-only
from dataclasses import replace
import json
import unittest

from gateway import Refused
from market_discovery import Metadata, Target, Resolution, parse_pypi_project, recommendation


class MarketDiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.target = Target("pypi", "timesfm", "linux-x64", "p1", "g1", "a"*64)
        self.result = Resolution(self.target, "b"*64, "2.5.1", "c"*64,
                                 "d"*64, 100, "complete", "stable", "newer",
                                 "reviewed", "compatible", False, "clear")

    def check(self, **changes):
        return recommendation(self.target, replace(self.result, **changes), 100)

    def test_update_only_review_and_unknown_packages(self):
        self.assertEqual(self.check(), "UPDATE_REVIEW_ONLY")
        target = replace(self.target, package="new-tool", installed_revision=None)
        result = replace(self.result, target=target, relation="uninstalled")
        self.assertEqual(recommendation(target, result, 100), "DISCOVERY_REVIEW_ONLY")

    def test_source_project_platform_policy_or_installed_drift(self):
        for change in (dict(source="github"), dict(package="other"),
                       dict(platform="mac-arm64"), dict(project="p2"),
                       dict(policy="g2"), dict(installed_revision="e"*64)):
            with self.assertRaises(Refused):
                self.check(target=replace(self.target, **change))

    def test_stale_partial_failed_and_future_never_current(self):
        for status in ("partial", "failed", "offline"):
            self.assertEqual(self.check(coverage=status), "REFRESH_REQUIRED")
        self.assertEqual(recommendation(self.target, self.result, 86501),
                         "REFRESH_REQUIRED")
        with self.assertRaises(Refused):
            self.check(checked_at=101)

    def test_license_compatibility_channel_security_withdrawal(self):
        for field, value, expected in (
                ("license_state", "changed", "LICENSE_REVIEW_HOLD"),
                ("license_state", "restricted", "LICENSE_REVIEW_HOLD"),
                ("compatibility", "unknown", "COMPATIBILITY_HOLD"),
                ("channel", "preview", "CHANNEL_HOLD"),
                ("security", "advisory", "SECURITY_REVIEW_HOLD"),
                ("security", "unknown", "SECURITY_REVIEW_HOLD"),
                ("withdrawn", True, "WITHDRAWN_HOLD")):
            self.assertEqual(self.check(**{field: value}), expected)
        self.assertEqual(recommendation(self.target, replace(self.result, channel="preview"),
                                        100, allow_preview=True), "UPDATE_REVIEW_ONLY")

    def test_no_lexical_sort_or_silent_replacement(self):
        self.assertEqual(self.check(relation="older"), "NO_AUTOMATIC_RECOMMENDATION")
        self.assertEqual(self.check(relation="incomparable"), "NO_AUTOMATIC_RECOMMENDATION")
        self.assertEqual(self.check(relation="same"), "REVISION_CHANGED_REVIEW")
        self.assertEqual(self.check(relation="same", candidate_revision="a"*64),
                         "CURRENT_FOR_CHECKED_SOURCE")
        with self.assertRaises(Refused):
            self.check(candidate_revision="a"*64)

    def test_pypi_parser_normalization_and_yanked(self):
        body = json.dumps({"info": {"name": "New_Tool", "version": "1.10"},
                           "urls": [{"filename": "x.whl", "yanked": False,
                                     "digests": {"sha256": "a"*64}},
                                    {"filename": "old.whl", "yanked": True}]}).encode()
        meta = parse_pypi_project(body, "new-tool", 100)
        self.assertIsInstance(meta, Metadata)
        self.assertEqual((meta.version, meta.file_count, meta.available_files),
                         ("1.10", 2, 1))
        with self.assertRaises(Refused):
            parse_pypi_project(body, "other", 100)

    def test_pypi_malformed_duplicate_and_unbounded_refusal(self):
        for body in (b'{"info":{},"info":{}}', b"null", b"NaN", b"["*3000,
                     b"x"*(2*1024*1024+1),
                     b'{"info":{"name":"timesfm","version":"1"},"urls":[{"filename":"../x","yanked":false}]}',
                     b'{"info":{"name":"timesfm","version":"1"},"urls":[{"filename":"x","yanked":false}]}'):
            with self.assertRaises(Refused):
                parse_pypi_project(body, "timesfm", 100)

    def test_all_yanked_is_not_availability(self):
        body = b'{"info":{"name":"timesfm","version":"1"},"urls":[{"filename":"x","yanked":true}]}'
        self.assertEqual(parse_pypi_project(body, "timesfm", 100).available_files, 0)
