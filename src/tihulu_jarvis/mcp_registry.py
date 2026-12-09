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

# Upstream repositories the owner offered, evaluated from their own source and
# kept as a ledger: what was pinned, its license, the verdict and the reason.
# A rejected record stays — the reason is the evidence for the next reader.
UPSTREAM_VERDICTS = ("adoptable", "reference-only", "rejected")
UPSTREAM_RECORDS = {
    "trailhq/Trail-Code": {
        "upstream": "https://github.com/trailhq/Trail-Code",
        "license": "MIT",
        "pin": "d8a59c17cf58abdbbaa2ba310c103b2fb38ca802",
        "verdict": "adoptable",
        "reason": ("Local tree-sitter code graph plus git-native `.trail/learnings` "
                   "files reviewed with the change they came from; telemetry is fully "
                   "disableable (picker, CLI, DO_NOT_TRACK, CI, source build). Serves "
                   "the workshop's agent-context and project-memory layers."),
    },
    "swk-tools/threebot": {
        "upstream": "https://github.com/swk-tools/threebot",
        "license": "MIT",
        "pin": "c5dfca05852af563945f8f1a08dfc9a694f83757",
        "verdict": "rejected",
        "reason": ("Re-measured after the owner's objection, from the repository's own "
                   "architecture and sandbox documents at pin c5dfca05 (main moved from "
                   "the earlier pin). The three autonomy defaults are configurable at "
                   "deployment level but not at the model level: executorApproval "
                   "ask/automatic is a per-Bot URL parameter whose 'ask' has the "
                   "Executor elicit the Bot (agent-side, all apps, not per operation); "
                   "the vault boundary is 'the rule against that is in AGENTS.md, not "
                   "enforced by the OS' — Bots and the gateway share one Unix user — and "
                   "relayed Bot-to-Bot requests carry the owner's permission through a "
                   "provider instruction block. Making them owner-gated means rebuilding "
                   "the boundary, not flipping a switch: adoption would use their UX "
                   "shell while the gate stays ours. Also depends on the external T3 "
                   "Code subscription. Retained as a UX reference for the deliberately "
                   "unbuilt personal surface."),
    },
    "MemTensor/MemOS": {
        "upstream": "https://github.com/MemTensor/MemOS",
        "license": "Apache-2.0",
        "pin": "3a16e5fe3048a209f722806f4123fa2e533588fd",
        "verdict": "reference-only",
        "reason": ("A Memory Operating System for LLM agents: graph-structured, "
                   "inspectable and editable memory cubes, MemScheduler async ingestion, "
                   "multi-modal memory and natural-language correction, Apache-2.0, with a "
                   "paper (arXiv 2507.03724). Measured: a local path exists (Qdrant on a "
                   "local path, SQLite user manager, Ollama embedder, an "
                   "OpenAI-compatible or local model), but the package is server-grade — "
                   "fastapi, sqlalchemy, pymysql, transformers, scikit-learn, fastmcp, "
                   "prometheus — and its API client defaults to MemTensor's cloud unless "
                   "MEMOS_BASE_URL and a key are set. Not needed today: this product's "
                   "conversation memory is its own (transcript and search), the workshop's "
                   "code context is Trail-Code's local graft map, and our bounded-runtime "
                   "rules reject a background service as a dependency. The design worth "
                   "studying is the memory model itself — inspectable graphs, cube "
                   "isolation, correction-with-history — for our own project-memory "
                   "contract in the Data Lab stage; adoption, if it ever comes, goes "
                   "behind an owner-authorized bridge with this pin, never as a vendored "
                   "server inside the client."),
    },
    "remi-kailli/blender-procedural-animation-skill": {
        "upstream": "https://github.com/remi-kailli/blender-procedural-animation-skill",
        "license": "MIT",
        "pin": "c17e674fa5e35ed547504888948fd3b22797a6e3",
        "verdict": "adoptable",
        "reason": ("A ten-skill SKILL.md family that drives Blender through Python: brief, "
                   "model, rig, animate, lookdev, stage, finish and quality-review, with a "
                   "visual quality contract whose linter rejects adjective-only criteria "
                   "(cinematic/premium/AAA) and gates that stop where the client must "
                   "judge. Measured evidence on this host: its 101 own tests pass with 16 "
                   "principled skips (Blender executable and Windows-only cases), plus a "
                   "delivered 15-second film produced with the skill. Serves the owner's "
                   "requested animation layer (text-to-video, physical-event explainers) "
                   "and the Workshop's skill discipline; using it needs a Blender host "
                   "runtime and an owner-authorized bridge, prepared like the yardmaster "
                   "adapter rather than assumed."),
    },
}


def upstream_record(repository):
    """One evaluated upstream record, or this module's own refusal."""
    if not isinstance(repository, str) or repository not in UPSTREAM_RECORDS:
        raise Hold("mcp_upstream_unknown")
    record = UPSTREAM_RECORDS[repository]
    for field in ("upstream", "license", "pin", "verdict", "reason"):
        if not isinstance(record.get(field), str) or not record[field].strip():
            raise Hold("mcp_upstream_incomplete")
    if record["verdict"] not in UPSTREAM_VERDICTS:
        raise Hold("mcp_upstream_verdict_unknown")
    return dict(record)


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