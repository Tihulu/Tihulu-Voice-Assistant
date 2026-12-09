# SPDX-License-Identifier: AGPL-3.0-only
# Distributed without warranty; see LICENSE for the full terms.
"""Workshop tool boundary tests: discovery grants nothing, scopes are checked."""
import unittest
from dataclasses import replace

from tihulu_jarvis.mcp_registry import (
    UPSTREAM_RECORDS, Operation, Tool, authorized, operation, registry, scopes, source,
    tool, upstream_record,
)
from tihulu_jarvis.voice.m1 import Hold


class RegistryTests(unittest.TestCase):
    def test_every_tool_has_fixed_operations_with_scopes(self):
        for tool_id, entry in registry().items():
            with self.subTest(tool=tool_id):
                self.assertTrue(entry.operations)
                for op in entry.operations:
                    self.assertTrue(op.name and op.input_schema and op.output_schema)
                    self.assertIn(op.scope, ("read", "write", "shell", "network", "process", "none"))

    def test_a_tool_digest_moves_with_its_operations(self):
        entry = tool("catalog-search")
        moved = Tool(entry.tool_id, entry.transport,
                     entry.operations + (Operation("extra", "in.json", "out.json", "read"),))
        self.assertNotEqual(entry.digest(), moved.digest())
        self.assertEqual(len(entry.digest()), 64)

    def test_an_unknown_tool_or_operation_is_refused(self):
        with self.assertRaisesRegex(Hold, "mcp_unknown_tool"):
            tool("not-a-tool")
        with self.assertRaisesRegex(Hold, "mcp_unknown_tool"):
            operation("not-a-tool", "search_catalog")
        with self.assertRaisesRegex(Hold, "mcp_unknown_operation"):
            operation("catalog-search", "no-such-operation")

    def test_a_local_tool_still_needs_a_grant(self):
        # Local transport is not an authorization shortcut.
        op = operation("chat-receipts", "list_receipts")
        self.assertEqual(op.scope, "read")
        with self.assertRaisesRegex(Hold, "mcp_scope_not_granted"):
            authorized(op)


class AuthorizationTests(unittest.TestCase):
    def op(self):
        return operation("manuscript-preview", "preview_measurement")

    def test_a_matching_live_grant_authorizes(self):
        self.assertTrue(authorized(self.op(), granted=["read"], approval="owner grant #42"))

    def test_an_empty_approval_is_refused_not_assumed(self):
        for approval in ("", "   ", None, 7):
            with self.subTest(approval=approval):
                with self.assertRaisesRegex(Hold, "mcp_approval_required"):
                    authorized(self.op(), granted=["read"], approval=approval)

    def test_an_ungranted_scope_is_refused(self):
        for granted in ((), ["write"], ["network"]):
            with self.subTest(granted=granted):
                with self.assertRaisesRegex(Hold, "mcp_scope_not_granted"):
                    authorized(self.op(), granted=granted, approval="owner grant")

    def test_an_unknown_scope_in_the_grant_set_is_refused(self):
        with self.assertRaisesRegex(Hold, "mcp_unknown_scope"):
            scopes(["read", "root"])
        with self.assertRaisesRegex(Hold, "mcp_grant_set_required"):
            scopes("read")

    def test_a_foreign_object_is_refused(self):
        with self.assertRaisesRegex(Hold, "mcp_operation_required"):
            authorized("preview_measurement", granted=["read"], approval="owner grant")


class BoundaryTests(unittest.TestCase):
    def test_the_module_exposes_no_call_or_broker_verb(self):
        from tihulu_jarvis import mcp_registry
        public = {name.lower() for name in dir(mcp_registry) if not name.startswith("_")}
        for forbidden in ("call", "invoke", "run", "execute", "connect", "grant", "approve"):
            self.assertNotIn(forbidden, public,
                             "the registry must discover and check, not act: %s" % forbidden)

    def test_registration_is_static_this_build(self):
        # A tool appears by an explicit entry here, never by import scanning.
        self.assertEqual(sorted(registry()), ["catalog-search", "chat-receipts",
                                             "manuscript-preview", "yardmaster"])
        with self.assertRaisesRegex(Hold, "mcp_unknown_tool"):
            tool("catalog-search ")
        self.assertEqual(operation("catalog-search", "search_catalog").input_schema,
                         "query.json")


class YardmasterEntryTests(unittest.TestCase):
    def ops(self):
        return {op.name: op for op in registry()["yardmaster"].operations}

    def test_all_sixteen_operations_are_registered(self):
        self.assertEqual(len(self.ops()), 16)
        for name in ("list_ports", "whois", "get_free_port", "wait_for_port",
                     "my_footprint", "get_usage", "get_limits", "get_config",
                     "audit_session", "check_secrets", "check_rules",
                     "check_skills", "doctor", "disk_footprint",
                     "search_history", "kill_port"):
            with self.subTest(operation=name):
                self.assertIn(name, self.ops())

    def test_kill_port_carries_the_process_scope_never_read(self):
        self.assertEqual(self.ops()["kill_port"].scope, "process")
        for name, op in self.ops().items():
            if name != "kill_port":
                with self.subTest(operation=name):
                    self.assertEqual(op.scope, "read",
                                     "a reader must stay a read grant")

    def test_a_stop_action_needs_its_own_live_grant(self):
        granted_read = authorized(self.ops()["list_ports"], granted=["read"],
                                  approval="owner grant")
        self.assertTrue(granted_read)
        with self.assertRaisesRegex(Hold, "mcp_scope_not_granted"):
            authorized(self.ops()["kill_port"], granted=["read"],
                       approval="owner grant")
        self.assertTrue(authorized(self.ops()["kill_port"], granted=["process"],
                                   approval="owner grant for a stop"))

    def test_the_source_record_names_upstream_license_and_pin(self):
        record = source("yardmaster")
        self.assertEqual(record["license"], "MIT")
        self.assertTrue(record["pin"])
        self.assertIn("bartan34/yardmaster", record["upstream"])

    def test_a_tool_without_a_source_record_cannot_be_trusted(self):
        for tool_id in ("chat-receipts", "catalog-search", "", "nope"):
            with self.subTest(tool=tool_id):
                with self.assertRaisesRegex(Hold, "mcp_tool_source_required"):
                    source(tool_id)

class UpstreamLedgerTests(unittest.TestCase):
    def test_each_record_pins_license_verdict_and_reason(self):
        from tihulu_jarvis.mcp_registry import (
            UPSTREAM_RECORDS, UPSTREAM_VERDICTS, upstream_record,
        )
        for repository in UPSTREAM_RECORDS:
            with self.subTest(repository=repository):
                record = upstream_record(repository)
                self.assertIn(record["license"], ("MIT", "Apache-2.0"))
                self.assertEqual(len(record["pin"]), 40)
                self.assertIn(record["verdict"], UPSTREAM_VERDICTS)
                self.assertTrue(record["reason"].strip())

    def test_trail_code_is_adoptable_with_a_stated_scope(self):
        record = upstream_record("trailhq/Trail-Code")
        self.assertEqual(record["verdict"], "adoptable")
        self.assertIn("telemetry", record["reason"])

    def test_threebot_is_rejected_with_its_reason_kept(self):
        record = upstream_record("swk-tools/threebot")
        self.assertEqual(record["verdict"], "rejected")
        self.assertIn("per operation", record["reason"])
        # A rejected record stays: the reason is the evidence, not decoration.
        self.assertIn("reference", record["reason"])

    def test_the_threebot_reason_separates_deployment_from_model(self):
        # The owner asked whether its autonomy defaults could be adapted. The
        # measured answer: switches exist at deployment level; the model still
        # elicits the Bot, not the owner, per operation with a receipt.
        record = upstream_record("swk-tools/threebot")
        self.assertIn("deployment level", record["reason"])
        self.assertIn("not at the model level", record["reason"])
        self.assertIn("AGENTS.md, not", record["reason"])
        self.assertEqual(record["pin"][:8], "c5dfca05")

    def test_an_unknown_repository_is_refused(self):
        with self.assertRaisesRegex(Hold, "mcp_upstream_unknown"):
            upstream_record("no/such-repo")
        with self.assertRaisesRegex(Hold, "mcp_upstream_unknown"):
            upstream_record("")


class BlenderSkillLedgerTests(unittest.TestCase):
    def record(self):
        return upstream_record("remi-kailli/blender-procedural-animation-skill")

    def test_the_skill_is_recorded_with_pin_license_and_scope(self):
        record = self.record()
        self.assertEqual(record["license"], "MIT")
        self.assertEqual(len(record["pin"]), 40)
        self.assertEqual(record["verdict"], "adoptable")
        self.assertIn("101", record["reason"])
        self.assertIn("quality contract", record["reason"])

    def test_the_reason_states_the_runtime_it_still_needs(self):
        # Adoptable is not installed: the bridge is a separate owner decision.
        self.assertIn("owner-authorized", self.record()["reason"])


class MemosLedgerTests(unittest.TestCase):
    def record(self):
        return upstream_record("MemTensor/MemOS")

    def test_memos_is_reference_only_with_its_pin_and_license(self):
        record = self.record()
        self.assertEqual(record["license"], "Apache-2.0")
        self.assertEqual(record["pin"][:8], "3a16e5fe")
        self.assertEqual(record["verdict"], "reference-only")

    def test_the_reason_states_what_was_measured_and_what_is_deferred(self):
        record = self.record()
        self.assertIn("local path exists", record["reason"])
        self.assertIn("server-grade", record["reason"])
        self.assertIn("Not needed today", record["reason"])
        # The adoption path is a gated bridge, never a vendored server.
        self.assertIn("owner-authorized bridge", record["reason"])
