# SPDX-License-Identifier: AGPL-3.0-only
"""Deterministic reference ranking of *catalogued* stellar analog candidates.

No network, ML, FITS parsing, discovery claim or actual observing. Input is
a trusted synthetic table already normalized into the same photometric
system/release and extinction convention. This is a triage metric, not a
physical likelihood or evidence of novelty.
"""
from dataclasses import dataclass
import math
from gateway import Refused, token


def number(value, low, high):
    if type(value) not in (int, float) or not low <= value <= high or not math.isfinite(value):
        raise Refused("invalid_stellar_feature")
    return float(value)


@dataclass(frozen=True)
class Features:
    bp_rp: float
    absolute_g: float
    teff_k: float
    bp_rp_error: float
    absolute_g_error: float
    teff_error_k: float

    def checked(self):
        return (
            (number(self.bp_rp, -5, 15), number(self.absolute_g, -20, 40),
             number(self.teff_k, 100, 200000)),
            (number(self.bp_rp_error, 0, 10), number(self.absolute_g_error, 0, 30),
             number(self.teff_error_k, 0, 100000)),
        )


@dataclass(frozen=True)
class StellarRow:
    source_id: str
    release: str
    convention: str
    features: Features
    quality_ok: bool
    crossmatch: str


@dataclass(frozen=True)
class Ranking:
    source_id: str
    score: float
    crossmatch: str
    status: str = "CATALOGUE_ANALOG_CANDIDATE"


def _row(row, release, convention):
    if type(row) is not StellarRow or type(row.source_id) is not str:
        raise Refused("invalid_stellar_row")
    token(row.source_id)
    if (type(row.release) is not str or row.release != release
            or type(row.convention) is not str or row.convention != convention
            or type(row.quality_ok) is not bool or type(row.features) is not Features
            or type(row.crossmatch) is not str
            or row.crossmatch not in ("known", "no_match_in_checked_catalogue", "not_checked")):
        raise Refused("stellar_metadata_mismatch")
    return row.features.checked()


def rank_analogs(reference, rows, *, floors=(0.05, 0.2, 100.0), limit=20):
    """Return ranked rows and explicit quality exclusions.

    Score uses feature differences divided by quadrature of the two reported
    errors and fixed positive scale floors. Correlations, selection effects,
    extinction inference and model uncertainties are not solved here.
    """
    if (type(reference) is not StellarRow or type(reference.release) is not str
            or type(reference.convention) is not str):
        raise Refused("invalid_stellar_reference")
    token(reference.release)
    token(reference.convention)
    ref, err = _row(reference, reference.release, reference.convention)
    if not reference.quality_ok:
        raise Refused("poor_reference_quality")
    if (type(rows) is not tuple or len(rows) > 10000
            or type(floors) is not tuple or len(floors) != 3
            or type(limit) is not int or not 1 <= limit <= 1000):
        raise Refused("invalid_stellar_rank_bounds")
    floors = tuple(number(v, 1e-6, 100000) for v in floors)
    results, excluded, seen = [], [], set()
    for row in rows:
        values, errors = _row(row, reference.release, reference.convention)
        if row.source_id in seen:
            raise Refused("duplicate_stellar_source")
        seen.add(row.source_id)
        if row.source_id == reference.source_id:
            excluded.append((row.source_id, "reference_itself"))
            continue
        if not row.quality_ok:
            excluded.append((row.source_id, "quality"))
            continue
        score = math.sqrt(sum(
            ((a - b) / math.hypot(e1, e2, f)) ** 2
            for a, b, e1, e2, f in zip(ref, values, err, errors, floors)
        ))
        results.append(Ranking(row.source_id, score, row.crossmatch))
    results.sort(key=lambda row: (row.score, row.source_id))
    return tuple(results[:limit]), tuple(excluded)
