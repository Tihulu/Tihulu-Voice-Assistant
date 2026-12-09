# SPDX-License-Identifier: AGPL-3.0-only
# Distributed without warranty; see LICENSE for the full terms.
"""Yardmaster bridge tests: describe and plan, never execute or send."""
import json
import shutil
import unittest

from tihulu_jarvis.mcp_registry import registry, source
from tihulu_jarvis.yardmaster_bridge import describe, presence, request
from tihulu_jarvis.voice.m1 import Hold


class DescribeTests(unittest.TestCase):
    def test_every_registered_operation_is_described_with_its_grant(self):
        described = {item["operation"]: item for item in describe()}
        entry = registry()["yardmaster"]
        self.assertEqual(len(described), len(entry.operations))
        for item in entry.operations:
            with self.subTest(operation=item.name):
                self.assertEqual(described[item.name]["grant"], item.scope)
                self.assertEqual(described[item.name]["input"], item.input_schema)
                self.assertEqual(described[item.name]["output"], item.output_schema)

    def test_the_descriptions_are_bounded_plain_data(self):
        text = json.dumps(describe(), sort_keys=True)
        self.assertEqual(json.loads(text), list(describe()))


class PresenceTests(unittest.TestCase):
    def test_presence_is_measured_without_running_anything(self):
        found = presence()
        self.assertIsInstance(found, dict)
        for name, path in found.items():
            with self.subTest(binary=name):
                self.assertIn(name, ("yardmaster", "yardmaster-mcp"))
                self.assertIsInstance(path, str)
                self.assertTrue(path.startswith("/") or path.startswith("."))

    def test_an_absent_tool_is_not_fabricated(self):
        # This host may not carry the binaries; absence is stated, not guessed.
        self.assertTrue(set(presence()) <= {"yardmaster", "yardmaster-mcp"})
        for name in ("yardmaster", "yardmaster-mcp"):
            with self.subTest(binary=name):
                if name in presence():
                    self.assertEqual(presence()[name], shutil.which(name))
                else:
                    self.assertIsNone(shutil.which(name))


class RequestTests(unittest.TestCase):
    def test_a_request_envelope_carries_the_pin_and_the_grant(self):
        built = request("whois", {"port": 3000})
        envelope = built.envelope()
        self.assertEqual(built.grant, "read")
        self.assertEqual(built.pin, source("yardmaster")["pin"])
        self.assertEqual(len(envelope["sha256"]), 64)
        body = json.loads(envelope["body"])
        self.assertEqual(body["tool"], "yardmaster")
        self.assertEqual(body["operation"], "whois")
        self.assertEqual(body["arguments"], {"port": 3000})
        self.assertEqual(body["grant"], "read")
        self.assertEqual(body["pin"], source("yardmaster")["pin"])

    def test_a_stop_request_carries_the_process_grant(self):
        built = request("kill_port", {"port": 3000, "force": False})
        self.assertEqual(built.grant, "process")
        self.assertEqual(json.loads(built.envelope()["body"])["arguments"],
                         {"force": False, "port": 3000})

    def test_an_unknown_operation_is_refused(self):
        with self.assertRaisesRegex(Hold, "yardmaster_unknown_operation"):
            request("delete_everything")
        with self.assertRaisesRegex(Hold, "yardmaster_unknown_operation"):
            request("")

    def test_unbounded_argument_shapes_are_refused(self):
        for arguments, reason in (("port=3000", "yardmaster_arguments_required"),
                                  ([("port", 3000)], "yardmaster_arguments_required"),
                                  (7, "yardmaster_arguments_required"),
                                  ({"port": None}, "yardmaster_argument_types"),
                                  ({"port": [3000]}, "yardmaster_argument_types"),
                                  ({3: "x"}, "yardmaster_argument_types")):
            with self.subTest(arguments=arguments):
                with self.assertRaisesRegex(Hold, reason):
                    request("whois", arguments)

    def test_an_empty_argument_set_is_allowed(self):
        built = request("doctor")
        self.assertEqual(built.arguments, {})
        self.assertEqual(json.loads(built.envelope()["body"])["arguments"], {})


class BoundaryTests(unittest.TestCase):
    def test_the_bridge_sends_nothing_and_starts_nothing(self):
        from tihulu_jarvis import yardmaster_bridge
        public = {name.lower() for name in dir(yardmaster_bridge) if not name.startswith("_")}
        for forbidden in ("send", "exec", "run", "call", "spawn", "connect", "subprocess"):
            self.assertNotIn(forbidden, public,
                             "the bridge must not transport: %s" % forbidden)
        import inspect
        text = inspect.getsource(yardmaster_bridge)
        for marker in ("subprocess", "os.system", "popen", "exec(", "socket"):
            self.assertNotIn(marker, text,
                             "no transport may live in this module: %s" % marker)