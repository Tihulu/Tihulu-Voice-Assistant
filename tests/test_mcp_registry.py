# SPDX-License-Identifier: AGPL-3.0-only
# Distributed without warranty; see LICENSE for the full terms.
"""Workshop tool boundary tests: discovery grants nothing, scopes are checked."""
import unittest
from dataclasses import replace

from tihulu_jarvis.mcp_registry import (
    Operation, Tool, authorized, operation, registry, scopes, tool,
)
from tihulu_jarvis.voice.m1 import Hold


class RegistryTests(unittest.TestCase):
    def test_every_tool_has_fixed_operations_with_scopes(self):
        for tool_id, entry in registry().items():
            with self.subTest(tool=tool_id):
                self.assertTrue(entry.operations)
                for op in entry.operations:
                    self.assertTrue(op.name and op.input_schema and op.output_schema)
                    self.assertIn(op.scope, ("read", "write", "shell", "network", "none"))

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
                                             "manuscript-preview"])
        with self.assertRaisesRegex(Hold, "mcp_unknown_tool"):
            tool("catalog-search ")
        self.assertEqual(operation("catalog-search", "search_catalog").input_schema,
                         "query.json")