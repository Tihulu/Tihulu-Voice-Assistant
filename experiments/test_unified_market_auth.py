# SPDX-License-Identifier: AGPL-3.0-only
import unittest
from dataclasses import replace, fields
from gateway import Refused
from unified_market import (Package, Maintenance, search_inventory, KINDS,
                            CatalogEntry, search_catalog)
from native_package_auth import SystemTransaction, NativeAuthObservation, NativeAuthFixture


class UnifiedMarketTests(unittest.TestCase):
    def setUp(self):
        self.p = Package("mesa", "MESA", "engine", "fixture-v1", "a" * 64,
                         "external1", "b" * 64, "external", 1024)
        self.q = replace(self.p, package_id="qwen", name="Qwen", kind="ai_model",
                         storage_id="local1", storage_identity="c" * 64,
                         location="managed_local")

    def test_category_location_and_casefold_search(self):
        self.assertEqual(search_inventory((self.p, self.q), "mesa"), (self.p,))
        self.assertEqual(search_inventory((self.p, self.q), kind="ai_model"), (self.q,))
        self.assertEqual(search_inventory((self.p, self.q), storage_id="external1"), (self.p,))
        self.assertEqual(len(KINDS), 8)

    def test_duplicate_and_invalid_inventory_rejected_even_if_filtered(self):
        for rows in ((self.p, self.p), (self.p, replace(self.q, installed_bytes=True)),
                     (self.p, replace(self.q, kind="unknown"))):
            with self.assertRaises(Refused):
                search_inventory(rows, "mesa")

    def test_in_use_linked_or_system_relocation_refused(self):
        for p in (replace(self.p, projects=("p1",)),
                  replace(self.p, active_jobs=1),
                  replace(self.p, location="linked")):
            for operation in ("remove", "move"):
                with self.assertRaises(Refused):
                    Maintenance(p, operation, "d" * 64).target()
        with self.assertRaises(Refused):
            Maintenance(replace(self.p, location="system"), "move", "d" * 64,
                        "dest", "e" * 64).target()

    def test_exact_maintenance_destination_and_resolution(self):
        plan = Maintenance(self.p, "move", "d" * 64, "dest", "e" * 64)
        for changed in (replace(plan, destination_identity="f" * 64),
                        replace(plan, resolution_digest="1" * 64),
                        replace(plan, package=replace(self.p, version="fixture-v2"))):
            self.assertNotEqual(plan.target(), changed.target())
        for changed in (replace(plan, destination_id=self.p.storage_id),
                        replace(plan, destination_identity=self.p.storage_identity),
                        replace(plan, operation="remove")):
            with self.assertRaises(Refused):
                changed.target()


    def test_catalog_search_does_not_claim_installation_or_availability(self):
        entries = tuple(CatalogEntry("id" + str(i), "Name " + str(i), kind, "source1")
                        for i, kind in enumerate(KINDS))
        self.assertEqual(len(search_catalog(entries)), 8)
        self.assertEqual(search_catalog(entries, kind="ai_model"),
                         ((entries[0], "metadata_only"),))
        with self.assertRaises(Refused):
            search_catalog(entries + (entries[0],), "unmatched")
        with self.assertRaises(Refused):
            search_catalog((replace(entries[0], source_id="/tmp/path"),))


class NativePackageAuthTests(unittest.TestCase):
    def setUp(self):
        self.tx = SystemTransaction("tx1", "session1", 1, "install", "a" * 64, "b" * 64)
        self.obs = NativeAuthObservation(self.tx.target(), "tx1", "os_polkit", "authorized")

    def ready(self):
        auth = NativeAuthFixture(self.tx)
        auth.owner_review(self.tx.target(), accepted=True, actor="local_owner")
        return auth

    def test_no_credential_fields_and_no_model_or_untrusted_authorization(self):
        self.assertEqual({f.name for f in fields(NativeAuthObservation)},
                         {"target", "transaction_id", "provider", "decision"})
        auth = NativeAuthFixture(self.tx)
        with self.assertRaises(Refused):
            auth.owner_review(self.tx.target(), accepted=True, actor="model")
        auth.owner_review(self.tx.target(), accepted=True, actor="local_owner")
        with self.assertRaises(Refused):
            auth.observe_native(self.obs, trusted_channel=False)
        self.assertEqual(auth.state, "awaiting_native_auth")

    def test_denial_cancellation_and_missing_agent_never_allow_transaction(self):
        for state in ("denied", "cancelled", "unavailable"):
            auth = self.ready()
            self.assertEqual(auth.observe_native(replace(self.obs, decision=state),
                                                 trusted_channel=True), state)
            with self.assertRaises(Refused):
                auth.consume_fixture(self.tx, policy_current=True)
        auth = NativeAuthFixture(self.tx)
        auth.owner_review(self.tx.target(), accepted=False, actor="local_owner")
        with self.assertRaises(Refused):
            auth.observe_native(self.obs, trusted_channel=True)

    def test_exact_native_transaction_single_use_and_current_policy(self):
        auth = self.ready()
        self.assertEqual(auth.observe_native(self.obs, trusted_channel=True),
                         "fixture_authorized")
        self.assertEqual(auth.consume_fixture(self.tx, policy_current=True),
                         ("SIMULATED_ONLY", self.tx.target()))
        with self.assertRaises(Refused):
            auth.consume_fixture(self.tx, policy_current=True)
        for tx in (replace(self.tx, generation=2), replace(self.tx, operation="remove"),
                   replace(self.tx, host_identity="c" * 64),
                   replace(self.tx, package_plan_digest="d" * 64)):
            auth = self.ready()
            auth.observe_native(self.obs, trusted_channel=True)
            with self.assertRaises(Refused):
                auth.consume_fixture(tx, policy_current=True)
        auth = self.ready()
        auth.observe_native(self.obs, trusted_channel=True)
        with self.assertRaises(Refused):
            auth.consume_fixture(self.tx, policy_current=False)

    def test_wrong_os_receipt_and_revocation_refused(self):
        for obs in (replace(self.obs, provider="model"), replace(self.obs, transaction_id="tx2"),
                    replace(self.obs, target="f" * 64)):
            auth = self.ready()
            with self.assertRaises(Refused):
                auth.observe_native(obs, trusted_channel=True)
            self.assertEqual(auth.state, "held")
        auth = self.ready()
        auth.observe_native(self.obs, trusted_channel=True)
        auth.revoke()
        with self.assertRaises(Refused):
            auth.consume_fixture(self.tx, policy_current=True)

    def test_invalid_transaction_cannot_keep_authorization_available(self):
        auth = self.ready()
        auth.observe_native(self.obs, trusted_channel=True)
        with self.assertRaises(Refused):
            auth.consume_fixture(replace(self.tx, package_plan_digest="invalid"),
                                 policy_current=True)
        self.assertEqual(auth.state, "held")
        with self.assertRaises(Refused):
            auth.consume_fixture(self.tx, policy_current=True)
