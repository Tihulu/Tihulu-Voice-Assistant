# SPDX-License-Identifier: AGPL-3.0-only
"""Blender skill bridge: the production vocabulary and the envelope, no render.

The owner-offered Blender skill family (remi-kailli/blender-procedural-
animation-skill) is recorded as adoptable in the workshop ledger. This bridge
describes what that family can be asked for, states the gates where the skill
itself stops for the client to judge, and builds a bounded production envelope
for a future, separately authorized run. Nothing renders, nothing starts
Blender and no keyframe is written here.
"""
import hashlib
import json
import shutil
from dataclasses import dataclass

from .voice.m1 import Hold

SKILL_PIN = "c17e674fa5e35ed547504888948fd3b22797a6e3"
SKILL_LICENSE = "MIT"
SKILL_UPSTREAM = "https://github.com/remi-kailli/blender-procedural-animation-skill"

# The family's roles, read from its own repository map. A request names one
# role; the pilot role is the only entry point.
ROLES = ("pilot", "modeling", "rigging", "body-animation", "hands-contacts",
         "lookdev", "mise-en-scene", "staging", "finishing", "quality-review")
ENTRY = ("pilot",)

# The skill's own gate vocabulary: where a production stops for its client.
GATES = ("admission", "criteria", "fidelity", "evidence", "client-judgement")

# The fidelity tiers the skill's contract defines. "Unset" is not a tier.
TIERS = ("high", "stylized")

MAX_BRIEF_BYTES = 16 * 1024
MAX_CRITERIA = 24


@dataclass(frozen=True, slots=True, repr=False)
class Request:
    """One planned production: the brief, the role, the tier, the gates."""
    role: str
    brief: str
    tier: str
    gates: tuple[str, ...]

    def envelope(self):
        body = json.dumps({
            "skill": SKILL_UPSTREAM,
            "pin": SKILL_PIN,
            "license": SKILL_LICENSE,
            "role": self.role,
            "brief": self.brief,
            "tier": self.tier,
            "gates": list(self.gates),
            "client_judgement": "owner",
        }, sort_keys=True, ensure_ascii=True).encode("utf-8")
        return {"body": body.decode("utf-8"), "sha256": _sha256(body)}


def _sha256(body):
    return hashlib.sha256(body).hexdigest()


def presence():
    """What Blender runtimes are on PATH, measured. Nothing is launched."""
    found = {}
    for name in ("blender", "blender-4.2", "blender-5.0"):
        path = shutil.which(name)
        if path:
            found[name] = path
    return found


def describe():
    """The family's roles and gates as bounded plain data, with its pin."""
    return {"upstream": SKILL_UPSTREAM, "pin": SKILL_PIN, "license": SKILL_LICENSE,
            "roles": list(ROLES), "entry": list(ENTRY), "gates": list(GATES),
            "tiers": list(TIERS)}


def request(role, brief, tier, gates=("admission", "criteria", "fidelity")):
    """Build one production envelope. Nothing is rendered by this module."""
    if role not in ROLES:
        raise Hold("blender_unknown_role")
    if role not in ENTRY:
        # Every production enters through the pilot; the other roles are its
        # own delegations, not separate entry points an owner can start.
        raise Hold("blender_role_not_an_entry")
    if not isinstance(brief, str) or not brief.strip():
        raise Hold("blender_brief_required")
    if len(brief.encode("utf-8")) > MAX_BRIEF_BYTES:
        raise Hold("blender_brief_too_large")
    if tier not in TIERS:
        raise Hold("blender_unknown_tier")
    if not isinstance(gates, (list, tuple)) or not gates:
        raise Hold("blender_gates_required")
    if len(gates) > MAX_CRITERIA:
        raise Hold("blender_too_many_gates")
    for gate in gates:
        if gate not in GATES:
            raise Hold("blender_unknown_gate")
    return Request(role, brief.strip(), tier, tuple(gates))