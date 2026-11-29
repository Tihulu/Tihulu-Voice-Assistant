# SPDX-License-Identifier: AGPL-3.0-only
"""Offline multi-mission search planning and metadata receipt reference.

No resolver, HTTP, scraper, downloader, FITS parser or live mission adapter.
Each search has a separate source/mission/query digest and existing gateway
proposal. Only explicitly public fixed ICRS cones are accepted here; moving
targets and private coordinates require separate reviewed workflows.
"""
from dataclasses import dataclass
from hashlib import sha256
import json
import math
from types import MappingProxyType

from gateway import Refused, token
from science_research import propose

MISSION_ROUTES = MappingProxyType({
    "gaia": ("gaia_catalogue",),
    "jwst": ("jwst_observations", "esa_jwst_observations"),
    "hst": ("mast_observations",),
    "chandra": ("chandra_observations", "heasarc_observations"),
    "suzaku": ("suzaku_observations", "heasarc_observations"),
    "xmm_newton": ("xmm_observations", "heasarc_observations"),
    "nustar": ("heasarc_observations",),
    "swift": ("heasarc_observations",),
    "nicer": ("heasarc_observations",),
    "xrism": ("heasarc_observations",),
    "tess": ("mast_observations",),
    "kepler": ("mast_observations",),
    "wise": ("irsa_observations",),
    "spitzer": ("irsa_observations",),
    "euclid": ("euclid_catalogue",),
    "eso_vlt": ("eso_observations",),
    "eso_vlti": ("eso_observations", "oifits_search"),
})


def _number(value, low, high):
    if (type(value) not in (int, float) or not low <= value <= high
            or not math.isfinite(value)):
        raise Refused("invalid_cone_value")
    return 0.0 if value == 0 else float(value)


@dataclass(frozen=True)
class Cone:
    ra_deg: float
    dec_deg: float
    radius_deg: float
    row_limit: int = 100

    def checked(self):
        ra = _number(self.ra_deg, 0, 360)
        if ra == 360:
            raise Refused("invalid_ra")
        dec = _number(self.dec_deg, -90, 90)
        radius = _number(self.radius_deg, 0.000001, 2)
        if type(self.row_limit) is not int or not 1 <= self.row_limit <= 1000:
            raise Refused("invalid_row_limit")
        return (ra, dec, radius, self.row_limit)


@dataclass(frozen=True)
class SearchLeg:
    mission: str
    intent: str
    query: bytes
    call: object


def plan_search(cone, missions, versions, *, public_opt_in=False):
    """Pure plan, not a grant. Explicit source versions; no silent fallback."""
    if public_opt_in is not True:
        raise Refused("public_query_not_confirmed")
    if type(cone) is not Cone:
        raise Refused("invalid_cone")
    ra, dec, radius, limit = cone.checked()
    if (type(missions) is not tuple or not 1 <= len(missions) <= 10
            or any(type(m) is not str or m not in MISSION_ROUTES for m in missions)
            or len(set(missions)) != len(missions)):
        raise Refused("invalid_mission_selection")
    needed = {intent for m in missions for intent in MISSION_ROUTES[m]}
    if type(versions) is not dict or set(versions) != needed:
        raise Refused("missing_or_extra_source_version")
    legs = []
    for mission in missions:
        for intent in MISSION_ROUTES[mission]:
            query = json.dumps({"schema": "public-icrs-cone-v1",
                                "mission": mission, "source_intent": intent,
                                "ra_deg": ra, "dec_deg": dec,
                                "radius_deg": radius, "row_limit": limit},
                               sort_keys=True, separators=(",", ":"),
                               allow_nan=False).encode("ascii")
            call = propose(intent, versions[intent],
                           (("query_digest", sha256(query).hexdigest()),))
            legs.append(SearchLeg(mission, intent, query, call))
    return tuple(legs)


@dataclass(frozen=True)
class Observation:
    """Source metadata only; no URLs, data rights or download authority."""
    collection: str
    obs_id: str
    product_id: str


@dataclass(frozen=True)
class SearchReceipt:
    mission: str
    intent: str
    query_digest: str
    status: str
    rows: tuple


def summarize(legs, receipts):
    """Reject inconsistent receipts; report partial/missing explicitly.

    Retain each source's product identity rather than deduplicating by
    target name or conflating catalogue sources with observation products.
    This does not authenticate upstream data or verify live grants.
    """
    if (type(legs) is not tuple or not 1 <= len(legs) <= 20
            or type(receipts) is not tuple or len(receipts) > len(legs)):
        raise Refused("invalid_search_summary")
    expected = {}
    for leg in legs:
        if type(leg) is not SearchLeg:
            raise Refused("invalid_search_leg")
        if type(leg.mission) is not str or leg.mission not in MISSION_ROUTES:
            raise Refused("invalid_search_leg")
        if type(leg.intent) is not str or leg.intent not in MISSION_ROUTES[leg.mission]:
            raise Refused("invalid_search_leg")
        from capabilities import CapabilityCall
        if type(leg.call) is not CapabilityCall or type(leg.query) is not bytes:
            raise Refused("invalid_search_leg")
        if not 0 < len(leg.query) <= 1024:
            raise Refused("invalid_search_leg")
        try:
            q = json.loads(leg.query)
            cone = Cone(q["ra_deg"], q["dec_deg"], q["radius_deg"], q["row_limit"])
            ra, dec, radius, limit = cone.checked()
        except (ValueError, TypeError, KeyError, UnicodeError):
            raise Refused("invalid_search_leg") from None
        canonical = json.dumps({"schema": "public-icrs-cone-v1",
                                "mission": leg.mission, "source_intent": leg.intent,
                                "ra_deg": ra, "dec_deg": dec, "radius_deg": radius,
                                "row_limit": limit}, sort_keys=True,
                               separators=(",", ":"), allow_nan=False).encode("ascii")
        digest = sha256(canonical).hexdigest()
        if leg.query != canonical or leg.call != propose(
                leg.intent, leg.call.version, (("query_digest", digest),)):
            raise Refused("invalid_search_leg")
        key = (leg.mission, leg.intent, digest)
        if key in expected:
            raise Refused("duplicate_search_leg")
        expected[key] = limit
    found = {}
    for receipt in receipts:
        if type(receipt) is not SearchReceipt:
            raise Refused("invalid_search_receipt")
        if any(type(v) is not str for v in
               (receipt.mission, receipt.intent, receipt.query_digest, receipt.status)):
            raise Refused("invalid_search_receipt")
        key = (receipt.mission, receipt.intent, receipt.query_digest)
        if key not in expected or key in found:
            raise Refused("unexpected_search_receipt")
        if (receipt.status not in ("complete", "truncated", "failed", "denied")
                or type(receipt.rows) is not tuple or len(receipt.rows) > expected[key]
                or (receipt.status in ("failed", "denied") and receipt.rows)):
            raise Refused("invalid_search_receipt")
        seen = set()
        for row in receipt.rows:
            if type(row) is not Observation:
                raise Refused("invalid_observation")
            values = (row.collection, row.obs_id, row.product_id)
            if any(type(v) is not str for v in values):
                raise Refused("invalid_observation")
            for value in values:
                token(value)
            if values in seen:
                raise Refused("duplicate_observation")
            seen.add(values)
        found[key] = receipt
    return tuple((key, found[key].status, found[key].rows) if key in found
                 else (key, "not_searched", ()) for key in expected)
