# SPDX-License-Identifier: AGPL-3.0-only
"""Yardmaster adapter: describe and plan, never execute.

Presence is read from PATH without running anything, and a request is built
as an envelope — operation, arguments, the grant it needs, the pinned tool
digest — for a future, separately authorized transport. This module sends
nothing, starts no process and imports no transport client: the round trip
belongs to an adapter the owner approves, in the roadmap's order.
"""
import hashlib
import json
import shutil
from dataclasses import dataclass

from .mcp_registry import operation, registry, source
from .voice.m1 import Hold

BINARIES = ("yardmaster", "yardmaster-mcp")
# JSON scalars only: an envelope must stay bounded, plain data.
_ARGUMENT_TYPES = (str, int, float, bool)


@dataclass(frozen=True, slots=True, repr=False)
class Request:
    """One planned request: what would be asked, under which grant."""
    operation: str
    arguments: dict
    grant: str
    pin: str
    tool_digest: str

    def envelope(self):
        body = json.dumps({
            "tool": "yardmaster",
            "operation": self.operation,
            "arguments": self.arguments,
            "grant": self.grant,
            "pin": self.pin,
            "tool_digest": self.tool_digest,
        }, sort_keys=True, ensure_ascii=True).encode("utf-8")
        return {"body": body.decode("utf-8"), "sha256": hashlib.sha256(body).hexdigest()}


def presence():
    """What is on PATH, measured. Nothing is executed to learn this."""
    found = {}
    for name in BINARIES:
        path = shutil.which(name)
        if path:
            found[name] = path
    return found


def describe():
    """Every yardmaster operation with its schemas and the grant it needs."""
    entry = registry()["yardmaster"]
    return tuple({"operation": item.name, "input": item.input_schema,
                  "output": item.output_schema, "grant": item.scope}
                 for item in entry.operations)


def request(operation_name, arguments=None):
    """Build one request envelope. No result is returned; nothing is sent."""
    if operation_name not in {item["operation"] for item in describe()}:
        raise Hold("yardmaster_unknown_operation")
    if arguments is None:
        arguments = {}
    if not isinstance(arguments, dict):
        raise Hold("yardmaster_arguments_required")
    for key, value in arguments.items():
        if not isinstance(key, str) or type(value) not in _ARGUMENT_TYPES:
            raise Hold("yardmaster_argument_types")
    found = operation("yardmaster", operation_name)
    record = source("yardmaster")
    return Request(operation_name, dict(sorted(arguments.items())), found.scope,
                  record["pin"], registry()["yardmaster"].digest())