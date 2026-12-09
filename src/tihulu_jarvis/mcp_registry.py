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
SCOPES = ("read", "write", "shell", "network", "none")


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
)


def registry():
    """Every fixed tool this build knows. Discovery is not authorization."""
    return {tool.tool_id: tool for tool in _BUILTIN}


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