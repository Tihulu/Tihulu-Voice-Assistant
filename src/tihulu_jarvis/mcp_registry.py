# SPDX-License-Identifier: AGPL-3.0-only
"""Agent Workshop tool boundary: a registry that discovers, never authorizes.

A tool is registered by its fixed operations and their input/output schemas.
Seeing an operation is discovery: it grants nothing. Every operation carries
its own scope, and a call is authorized only by the owner's grant for that
operation's scope — recorded, bounded and revocable. This module registers,
lists and checks scopes; it does not call tools and does not broker grants.
"""
import hashlib
import json
from dataclasses import dataclass

from .voice.m1 import Hold

# A tool either runs outside this client's process (remote) or inside it
# (local). Either way its operations are fixed and separately scoped.
TRANSPORTS = ("local", "remote")
# The scope names this registry uses. "process" is a stop action on a local
# process: not a read and not a shell command, so it has its own live grant.
SCOPES = ("read", "write", "shell", "network", "process", "none")

# Every tool must carry its source record: what it is, where it comes from,
# its license and the pinned commit. A tool without one cannot be registered.
SOURCE_FIELDS = ("upstream", "license", "pin")


@dataclass(frozen=True, slots=True, repr=False)
class Operation:
    name: str
    input_schema: str
    output_schema: str
    scope: str


@dataclass(frozen=True, slots=True, repr=False)
class Tool:
    tool_id: str
    transport: str
    operations: tuple[Operation, ...]

    def digest(self):
        body = json.dumps({
            "tool_id": self.tool_id,
            "transport": self.transport,
            "operations": [[op.name, op.input_schema, op.output_schema, op.scope]
                           for op in self.operations],
        }, sort_keys=True, ensure_ascii=True).encode("utf-8")
        return hashlib.sha256(body).hexdigest()


YARDMASTER_PIN = "77d603269a0c00348175cdb11e7c9093cc0ef783"

_BUILTIN = (
    Tool("catalog-search", "local", (
        Operation("search_catalog", "query.json", "cards.json", "read"),
        Operation("describe_source", "source_id.txt", "source.json", "read"),
    )),
    Tool("manuscript-preview", "local", (
        Operation("preview_measurement", "task_id.txt", "preview.json", "read"),
        Operation("preview_orbit", "record_id.txt", "preview.json", "read"),
    )),
    Tool("chat-receipts", "local", (
        Operation("list_receipts", "since.json", "receipts.json", "read"),
    )),
    # Mission control for the AI coding agents on this machine. The owner's
    # fork is pinned; its upstream is the maintained project. kill_port is a
    # stop action and carries the process scope, never a read scope.
    Tool("yardmaster", "remote", (
        Operation("list_ports", "ports.query", "ports.json", "read"),
        Operation("whois", "port.ask", "port.json", "read"),
        Operation("get_free_port", "port.request", "port.json", "read"),
        Operation("wait_for_port", "port.await", "port.json", "read"),
        Operation("my_footprint", "agent.ask", "footprint.json", "read"),
        Operation("get_usage", "usage.query", "usage.json", "read"),
        Operation("get_limits", "limits.query", "limits.json", "read"),
        Operation("get_config", "config.query", "config.json", "read"),
        Operation("audit_session", "session.ask", "audit.json", "read"),
        Operation("check_secrets", "secrets.ask", "findings.json", "read"),
        Operation("check_rules", "rules.ask", "drift.json", "read"),
        Operation("check_skills", "skills.ask", "drift.json", "read"),
        Operation("doctor", "health.ask", "health.json", "read"),
        Operation("disk_footprint", "disk.ask", "disk.json", "read"),
        Operation("search_history", "history.query", "sessions.json", "read"),
        Operation("kill_port", "port.stop", "stop.receipt", "process"),
    )),
)

# What each registered tool is and where it came from. A tool that cannot
# name its source, license and pin cannot be registered — the acceptance
# rule, enforced by the registry itself.
TOOL_SOURCES = {
    "yardmaster": {
        "upstream": "https://github.com/bartan34/yardmaster",
        "fork": "https://github.com/erkamyaman/yardmaster-erkam",
        "license": "MIT",
        "pin": YARDMASTER_PIN,
    },
}


def registry():
    """Every fixed tool this build knows. Discovery is not authorization."""
    return {tool.tool_id: tool for tool in _BUILTIN}


def source(tool_id):
    """One tool's source record: upstream, license and pin, or a refusal."""
    if not isinstance(tool_id, str) or tool_id not in TOOL_SOURCES:
        raise Hold("mcp_tool_source_required")
    record = TOOL_SOURCES[tool_id]
    for field in SOURCE_FIELDS:
        value = record.get(field)
        if not isinstance(value, str) or not value.strip():
            raise Hold("mcp_tool_source_incomplete")
    return dict(record)


def tool(tool_id):
    if not isinstance(tool_id, str) or tool_id not in registry():
        raise Hold("mcp_unknown_tool")
    return registry()[tool_id]


def operation(tool_id, name):
    """One operation with its scope, or this module's own refusal."""
    found = tool(tool_id)
    for candidate in found.operations:
        if candidate.name == name:
            return candidate
    raise Hold("mcp_unknown_operation")


def scopes(granted=()):
    """The scopes a grant set covers. An unknown scope is not covered."""
    if not isinstance(granted, (list, tuple, set)):
        raise Hold("mcp_grant_set_required")
    covered = set()
    for scope in granted:
        if scope not in SCOPES:
            raise Hold("mcp_unknown_scope")
        covered.add(scope)
    return covered


def authorized(operation_record, granted=(), approval=""):
    """May this operation run now? A matching, live owner grant is required.

    A "read" scope is still an authorization: it is granted, bounded and
    revocable like any other, never implied by discovery or by the tool
    being local. An empty approval string is refused rather than assumed.
    """
    if not isinstance(operation_record, Operation):
        raise Hold("mcp_operation_required")
    covered = scopes(granted)
    if operation_record.scope not in covered:
        raise Hold("mcp_scope_not_granted")
    if not isinstance(approval, str) or not approval.strip():
        raise Hold("mcp_approval_required")
    return True