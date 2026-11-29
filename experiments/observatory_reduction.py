# SPDX-License-Identifier: AGPL-3.0-only
"""Calibration-aware, offline reduction proposal; not scientific validation.

The recipe identifies a reviewed bundle, not paths, code, or a real pipeline.
A future artifact store must verify exact data and calibration bytes and
mission/instrument applicability before authorizing an actual engine run.
"""
from dataclasses import dataclass
from hashlib import sha256
import json
import re
from types import MappingProxyType

from gateway import Refused, token
from science_research import propose

# Distinct calibration systems, not interchangeable "CALDB" labels.
REDUCTION_ROUTES = MappingProxyType({
    "chandra": ("chandra_caldb", "ciao_reprocess", ("acis", "hrc")),
    "suzaku": ("heasarc_caldb", "suzaku_reprocess", ("xis", "hxd")),
    "jwst": ("jwst_crds", "jwst_reprocess", ("nircam", "nirspec", "miri", "niriss")),
    "xmm_newton": ("xmm_ccf", "xmm_reprocess", ("epic_pn", "epic_mos", "rgs", "om")),
})
_DIGEST = re.compile(r"[0-9a-f]{64}\Z")


@dataclass(frozen=True)
class ReductionRecipe:
    mission: str
    instrument: str
    observation_id: str
    input_digest: str
    calibration_system: str
    calibration_context: str
    calibration_digest: str
    pipeline_version: str

    def canonical(self):
        if type(self.mission) is not str or self.mission not in REDUCTION_ROUTES:
            raise Refused("unsupported_reduction_mission")
        cal, _, instruments = REDUCTION_ROUTES[self.mission]
        if (type(self.instrument) is not str or self.instrument not in instruments
                or type(self.calibration_system) is not str or self.calibration_system != cal):
            raise Refused("mission_calibration_mismatch")
        for value in (self.observation_id, self.calibration_context, self.pipeline_version):
            if type(value) is not str:
                raise Refused("invalid_reduction_identity")
            token(value)
        for value in (self.input_digest, self.calibration_digest):
            if type(value) is not str or not _DIGEST.fullmatch(value):
                raise Refused("invalid_reduction_digest")
        return json.dumps({"schema": "reduction-bundle-v1",
                           "mission": self.mission, "instrument": self.instrument,
                           "observation_id": self.observation_id,
                           "input_digest": self.input_digest,
                           "calibration_system": self.calibration_system,
                           "calibration_context": self.calibration_context,
                           "calibration_digest": self.calibration_digest,
                           "pipeline_version": self.pipeline_version},
                          sort_keys=True, separators=(",", ":")).encode("ascii")


def reduction_proposal(recipe, bundle_handle, staging_handle):
    if type(recipe) is not ReductionRecipe:
        raise Refused("invalid_reduction_recipe")
    data = recipe.canonical()
    _, intent, _ = REDUCTION_ROUTES[recipe.mission]
    call = propose(intent, recipe.pipeline_version,
                   (("artifact", bundle_handle), ("digest", sha256(data).hexdigest()),
                    ("output", staging_handle)))
    return call, data
