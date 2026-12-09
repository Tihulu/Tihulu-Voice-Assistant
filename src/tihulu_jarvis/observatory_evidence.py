# SPDX-License-Identifier: AGPL-3.0-only
"""Observatory evidence stage: the chain this owner reviewed before citing.

The plan's `evidence` stage is the record the owner reads: every stage of the
operation with the digest it handed to the next one, so a figure, a table and
a sentence in the manuscript all point at the same fetched bytes. This module
assembles that record from the stage outputs. It grants nothing and cites
nothing — the owner's review is the citation.
"""
import hashlib
import json
from dataclasses import dataclass

from .voice.m1 import Hold


@dataclass(frozen=True, slots=True, repr=False)
class Evidence:
    """One operation's reviewed chain: plan, then each stage's digest."""
    agency: str
    objective: str
    stages: tuple[tuple[str, str], ...]

    def manifest(self):
        return [{"stage": name, "digest": digest} for name, digest in self.stages]

    def digest(self):
        body = json.dumps(self.manifest(), sort_keys=True, ensure_ascii=True).encode("utf-8")
        return hashlib.sha256(body).hexdigest()


def assemble(agency, objective, stages):
    """Assemble the reviewed chain, or refuse an incomplete one.

    Every stage the operation planned must appear, in the plan's order, with a
    digest. A missing stage, an extra stage or a non-digest value is refused:
    the record is the acceptance, and it is not completed by assumption.
    """
    from .observatory import STAGES

    if not isinstance(agency, str) or not agency.strip():
        raise Hold("evidence_agency_required")
    if not isinstance(objective, str) or not objective.strip():
        raise Hold("evidence_objective_required")
    if not isinstance(stages, (list, tuple)):
        raise Hold("evidence_stages_required")
    collected = tuple((name, digest) for name, digest in stages)
    names = [name for name, _ in collected]
    if names != list(STAGES):
        raise Hold("evidence_stage_order")
    for _, digest in collected:
        if not isinstance(digest, str) or len(digest) != 64:
            raise Hold("evidence_stage_digest")
    return Evidence(agency.strip(), objective.strip(), collected)