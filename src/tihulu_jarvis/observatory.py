# SPDX-License-Identifier: AGPL-3.0-only
"""Observatory and Data Lab: an agency name becomes a *planned* operation.

This module plans; it executes nothing. It has no network access and none may
be added here. A plan says which stage would run next — query, fetch, parse,
reduce, visualize, evidence — and what each stage needs from the owner before
it may run. The stages themselves live in their own modules: the approved
catalog source contract, the narrow download transport and the measurement
engines. Turning a plan into work is a separate, explicitly authorized step.
"""
import hashlib
import json
from dataclasses import dataclass

from .voice.m1 import Hold

# The ordered stages of one observatory operation. A stage never runs twice
# and no stage is skipped: the order is the contract.
STAGES = ("query", "fetch", "parse", "reduce", "visualize", "evidence")

# What the owner must grant before a stage may run. "none" stages run inside
# this client with no additional right; each other stage names its own gate.
STAGE_GRANTS = {
    "query": "none",           # a search path on an approved source
    "fetch": "owner_target",   # the approved transport's explicit target
    "parse": "none",           # local schema validation of fetched bytes
    "reduce": "none",          # a measurement engine, locally
    "visualize": "none",       # a chart from a reduced result
    "evidence": "owner_review",  # the owner reads it before it is cited
}

# Archives this client can name. An unlisted agency is refused rather than
# guessed: a wrong archive is worse than a stated refusal.
AGENCIES = {
    "esa": ("cds-es", "query", "parse"),
    "nasa": ("nasa-es", "query", "parse"),
    "eso": ("eso-archive", "query", "parse"),
    "scix": ("scix-explorer", "query", "parse"),
}


@dataclass(frozen=True, slots=True, repr=False)
class Stage:
    name: str
    grant: str


@dataclass(frozen=True, slots=True, repr=False)
class Operation:
    """One planned operation: the stages, in order, with their grants."""
    agency: str
    objective: str
    stages: tuple[Stage, ...]

    def digest(self):
        body = json.dumps({
            "agency": self.agency,
            "objective": self.objective,
            "stages": [[stage.name, stage.grant] for stage in self.stages],
        }, sort_keys=True, ensure_ascii=True).encode("utf-8")
        return hashlib.sha256(body).hexdigest()


def plan(agency, objective):
    """Plan an operation for a named agency and a stated objective.

    Both must be stated. An unlisted agency or an empty objective is refused
    with this module's own reason; nothing is fetched, so nothing can leak.
    """
    if not isinstance(agency, str) or agency.strip().lower() not in AGENCIES:
        raise Hold("observatory_unknown_agency")
    if not isinstance(objective, str) or not objective.strip():
        raise Hold("observatory_objective_required")
    stages = tuple(Stage(name, STAGE_GRANTS[name]) for name in STAGES)
    return Operation(agency.strip().lower(), objective.strip(), stages)


def owed_grant(operation, completed=()):
    """The first owner grant this plan still owes, or None when none is owed.

    The `completed` argument names stages already executed elsewhere; this
    module does not execute anything and cannot mark a stage done by itself.
    A stage whose grant is "none" needs nothing from the owner.
    """
    if not isinstance(operation, Operation):
        raise Hold("observatory_operation_required")
    done = {name for name in completed if isinstance(name, str)}
    for stage in operation.stages:
        if stage.name in done:
            continue
        if stage.grant != "none":
            return stage.grant
    return None