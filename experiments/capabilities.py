# SPDX-License-Identifier: AGPL-3.0-only
"""Non-shipping typed capability experiment; no OS, browser or network I/O.

The existing FixtureGateway owns all grants. An immutable call binds exact
adapter, operation, target and arguments; only approved synthetic receipts
are returned. No executable paths, generic functions or script strings.
"""
from dataclasses import dataclass
from hashlib import sha256
import json
import re
from urllib.parse import urlsplit
from types import MappingProxyType

from gateway import Context, Request, FixtureGateway, Refused, token

# Closed capability table: new operations require code review, not model input.
# Fields: gateway action, classification, input schema.
CAPABILITIES = MappingProxyType({
    ("tesseract", "ocr_image"): ("document_engine", "private", ("artifact", "digest", "language")),
    ("tesseract", "pdf_page_ocr"): ("document_engine", "private",
                                   ("artifact", "digest", "page", "render_digest", "language")),
    ("poppler", "pdf_extract"): ("document_engine", "private", ("artifact", "digest", "page")),
    ("jan_local", "summarize_document"): ("document_engine", "private",
                                         ("artifact", "digest", "page", "result_digest", "language")),
    ("poppler", "pdf_render"): ("document_engine", "private", ("artifact", "digest", "page")),
    ("pdf_engine", "pdf_export"): ("document_export", "private", ("artifact", "digest", "output")),
    ("poppler", "pdf_split"): ("application_engine", "private",
                               ("artifact","digest","page_order","output")),
    ("poppler", "pdf_merge"): ("application_engine", "private",
                               ("artifact","digest","page_order","part_digests","output")),
    ("search_provider", "web_search"): ("research", "public", ("query_digest",)),
    # No arbitrary file URL or public navigation in offline fixture operations.
    ("firefox", "offline_open"): ("offline_browser", "private", ("profile","tab","artifact","digest")),
    ("firefox", "offline_read"): ("offline_browser", "private", ("profile","tab","artifact","digest","element")),
    ("firefox", "offline_click"): ("offline_browser", "private", ("profile","tab","artifact","digest","element")),
    ("firefox", "browser_read"): ("browser_read", "public", ("origin", "tab")),
    ("brave", "browser_read"): ("browser_read", "public", ("origin", "tab")),
    # Explicit task-owned profile and immutable page/document bindings.
    ("firefox", "navigate"): ("browser_read", "public", ("profile", "tab", "url")),
    ("brave", "navigate"): ("browser_read", "public", ("profile", "tab", "url")),
    ("firefox", "snapshot"): ("browser_read", "public", ("profile", "tab", "url", "digest")),
    ("brave", "snapshot"): ("browser_read", "public", ("profile", "tab", "url", "digest")),
    ("libreoffice", "window_inspect"): ("application_ui", "private", ("window",)),
    ("gimp", "window_inspect"): ("application_ui", "private", ("window",)),
    ("whisper_cpp", "detect_language"): ("application_engine","private",
                                          ("artifact","digest","model_digest","output")),
    ("whisper_cpp", "transcribe_wav"): ("application_engine","private",
                                        ("artifact","digest","model_digest","language","output")),
    ("piper", "neural_text_to_wav"): ("application_engine","private",
                                      ("artifact","digest","model_digest","config_digest","language","output")),
    ("espeak_ng", "text_to_wav"): ("application_engine", "private",
                                ("artifact","digest","language","output")),
    ("ffmpeg", "audio_convert"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("ffmpeg", "wav_to_flac"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("libreoffice", "text_to_pdf"): ("application_engine", "private", ("artifact", "digest", "output")),
    # Scientific proposals bind a reviewed recipe artifact, never script text.
    # These are synthetic capability identities; no upstream tool is invoked.
    ("manim", "render_scene"): ("application_engine", "private",
        ("artifact", "digest", "output")),
    ("yade_mcp", "api_lookup"): ("document_engine", "private",
        ("artifact", "digest")),
    ("yade_mcp", "dem_recipe"): ("application_engine", "private",
        ("artifact", "digest", "output")),
    ("astropy", "inspect_fits"): ("application_engine", "private",
        ("artifact", "digest", "output")),
    ("astropy", "cosmology"): ("application_engine", "private",
        ("artifact", "digest", "output")),
    ("rebound", "orbit_recipe"): ("application_engine", "private",
        ("artifact", "digest", "output")),
    ("qutip", "open_system_recipe"): ("application_engine", "private",
        ("artifact", "digest", "output")),
    ("qiskit", "circuit_recipe"): ("application_engine", "private",
        ("artifact", "digest", "output")),
    ("sympy", "symbolic_recipe"): ("application_engine", "private",
        ("artifact", "digest", "output")),
    ("einsteinpy", "tensor_recipe"): ("application_engine", "private",
        ("artifact", "digest", "output")),
    ("cadabra", "field_theory_recipe"): ("application_engine", "private",
        ("artifact", "digest", "output")),
    ("lean", "verify_theorem"): ("application_engine", "private",
        ("artifact", "digest", "output")),
    ("scipy", "numerical_recipe"): ("application_engine", "private",
        ("artifact", "digest", "output")),
    ("pysr", "symbolic_regression_recipe"): ("application_engine", "private",
        ("artifact", "digest", "output")),
    ("astroquery_mcp", "public_catalog_search"): ("research", "public",
        ("query_digest",)),
    ("scix_mcp", "public_literature_search"): ("research", "public",
        ("query_digest",)),
    ("jupyter_mcp", "notebook_recipe"): ("application_engine", "private",
        ("artifact", "digest", "output")),
    ("eso_archive", "public_observation_search"): ("research", "public",
        ("query_digest",)),
    ("eso_archive", "public_catalogue_search"): ("research", "public",
        ("query_digest",)),
    ("eso_skycalc", "public_sky_model"): ("research", "public",
        ("query_digest",)),
    ("eso_edps", "reduction_recipe"): ("application_engine", "private",
        ("artifact", "digest", "output")),
    ("esa_esasky", "public_sky_search"): ("research", "public",
        ("query_digest",)),
    ("esa_gaia", "public_gaia_search"): ("research", "public",
        ("query_digest",)),
    ("esa_euclid", "public_euclid_search"): ("research", "public",
        ("query_digest",)),
    ("esa_psa", "public_planetary_search"): ("research", "public",
        ("query_digest",)),
    ("esa_neocc", "public_neo_lookup"): ("research", "public",
        ("query_digest",)),
    ("spiceypy", "geometry_recipe"): ("application_engine", "private",
        ("artifact", "digest", "output")),
    ("jpl_horizons", "public_ephemeris"): ("research", "public",
        ("query_digest",)),
    ("jpl_sbdb", "public_orbit_lookup"): ("research", "public",
        ("query_digest",)),
    ("mpc", "public_observation_search"): ("research", "public",
        ("query_digest",)),
    ("nist_asd", "public_line_search"): ("research", "public",
        ("query_digest",)),
    ("cern_open_data", "public_dataset_search"): ("research", "public",
        ("query_digest",)),
    ("inspire_hep", "public_literature_search"): ("research", "public",
        ("query_digest",)),
    ("scix_mcp", "public_citation_search"): ("research", "public", ("query_digest",)),
    ("scix_mcp", "public_related_data_search"): ("research", "public", ("query_digest",)),
    ("scix_mcp", "public_bibliography_lookup"): ("research", "public", ("query_digest",)),
    ("arxiv", "public_preprint_search"): ("research", "public", ("query_digest",)),
    ("crossref", "public_doi_search"): ("research", "public", ("query_digest",)),
    ("openalex", "public_scholarly_search"): ("research", "public", ("query_digest",)),
    ("zenodo", "public_dataset_search"): ("research", "public", ("query_digest",)),
    ("cds_simbad", "public_object_lookup"): ("research", "public", ("query_digest",)),
    ("cds_vizier", "public_catalogue_search"): ("research", "public", ("query_digest",)),
    ("nasa_mast", "public_observation_search"): ("research", "public", ("query_digest",)),
    ("nasa_irsa", "public_observation_search"): ("research", "public", ("query_digest",)),
    ("nasa_heasarc", "public_observation_search"): ("research", "public", ("query_digest",)),
    ("nasa_exoplanet", "public_catalogue_search"): ("research", "public", ("query_digest",)),
    ("qfitsview", "view_fits"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("qfitsview", "cube_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("dpuser", "analysis_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("ds9", "view_fits"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("ds9", "region_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("aladin", "layer_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("stilts", "crossmatch_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("aspro2", "observability_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("aspro2", "observable_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("jmmc_searchcal", "public_calibrator_search"): ("research", "public", ("query_digest",)),
    ("jmmc_oidb", "public_oifits_search"): ("research", "public", ("query_digest",)),
    ("oifits_explorer", "inspect_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("litpro", "fit_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("oimaging", "reconstruct_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("pmoired", "fit_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("chandra_cda", "public_observation_search"): ("research", "public", ("query_digest",)),
    ("chandra_csc", "public_source_search"): ("research", "public", ("query_digest",)),
    ("jaxa_darts", "public_suzaku_search"): ("research", "public", ("query_digest",)),
    ("mast_jwst", "public_observation_search"): ("research", "public", ("query_digest",)),
    ("esa_jwst", "public_observation_search"): ("research", "public", ("query_digest",)),
    ("esa_xmm", "public_observation_search"): ("research", "public", ("query_digest",)),
    ("heasarc_caldb", "public_calibration_lookup"): ("research", "public", ("query_digest",)),
    ("chandra_caldb", "public_calibration_lookup"): ("research", "public", ("query_digest",)),
    ("stsci_crds", "public_reference_lookup"): ("research", "public", ("query_digest",)),
    ("esa_ccf", "public_calibration_lookup"): ("research", "public", ("query_digest",)),
    ("ciao", "reprocess_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("ciao", "spectrum_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("heasoft", "suzaku_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("xspec", "fit_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("xmm_sas", "reprocess_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("jwst_pipeline", "reprocess_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("drizzlepac", "reprocess_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("pyvo", "public_registry_search"): ("research", "public", ("query_digest",)),
    ("nasa_skyview", "public_image_search"): ("research", "public", ("query_digest",)),
    ("gaiaxpy", "spectrum_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("casa", "reduction_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("astroplan", "visibility_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("skyfield", "orbit_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("celestrak", "public_orbit_search"): ("research", "public", ("query_digest",)),
    ("esa_gaia", "public_stellar_parameters"): ("research", "public", ("query_digest",)),
    ("esa_gaia", "public_variability_search"): ("research", "public", ("query_digest",)),
    ("esa_gaia", "public_datalink_metadata"): ("research", "public", ("query_digest",)),
    ("esa_gaia", "public_binary_search"): ("research", "public", ("query_digest",)),
    ("esa_gaia", "public_sso_search"): ("research", "public", ("query_digest",)),
    ("gaia_aip", "public_stellar_search"): ("research", "public", ("query_digest",)),
    ("stellar_lab", "candidate_rank_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("photutils", "photometry_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("specutils", "spectrum_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("astrobase", "variability_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("lightkurve", "transit_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("batman", "transit_model_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("vip_hci", "contrast_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("plasmapy", "diagnostics_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("smilei", "pic_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("warpx", "pic_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("pluto", "mhd_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("entity_pic", "grpic_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("gizmo", "formation_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("dustpy", "disk_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("phantom", "sph_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("fargo3d", "disk_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("radmc3d", "synthetic_observation_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("mesa", "evolution_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("isochrones", "isochrone_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("gyre", "oscillation_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("vplanet", "evolution_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("proteus", "evolution_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("nasa_emac", "public_tool_search"): ("research", "public", ("query_digest",)),
    ("ascl", "public_tool_search"): ("research", "public", ("query_digest",)),
    ("planetic", "interior_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("nasa_europa", "constraint_plan_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("planetprofile", "interior_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("mespa", "structure_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("planit", "impact_analysis_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("gpluto", "mhd_gpu_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("pypluto", "analyze_recipe"): ("application_engine", "private", ("artifact", "digest", "output")),
    ("timesfm", "forecast_recipe"): ("application_engine", "private",
        ("artifact", "digest", "model_digest", "config_digest", "output")),
    ("artifact_store", "publish_conversion"): ("conversion_publish", "private",
                                                ("artifact", "digest", "result_digest", "output")),
})
_DIGEST = re.compile(r"[0-9a-f]{64}\Z")
# A fixture origin identity, not a URL or DNS proof. A real adapter must
# separately validate actual navigation, redirects and network isolation.
_ORIGIN = re.compile(r"[a-z0-9](?:[a-z0-9.-]{0,125}[a-z0-9])?\Z")


def public_fixture_url(raw):
    """Closed HTTPS DNS/path syntax; no DNS/peer or real transport claim."""
    if (type(raw) is not str or not 9 <= len(raw) <= 512
            or not raw.isascii() or not raw.startswith("https://")
            or any(ord(c) < 33 or ord(c) == 127 or c in "%\\?#@" for c in raw)):
        raise Refused("invalid_fixture_url")
    try:
        parts = urlsplit(raw)
    except ValueError:
        raise Refused("invalid_fixture_url") from None
    host = parts.netloc
    labels = host.split(".")
    if (len(host) > 253 or len(labels) < 2
            or any(not re.fullmatch(r"[a-z][a-z0-9-]{0,62}", v)
                   or v.endswith("-") or v.startswith("xn--") for v in labels)
            or labels[-1] in ("local", "localhost", "internal", "invalid", "test", "onion", "arpa")):
        raise Refused("invalid_fixture_url")
    if not parts.path.startswith("/"):
        raise Refused("invalid_fixture_url")
    if parts.path != "/" and any(
            segment in (".", "..") or not re.fullmatch(r"[A-Za-z0-9_~.-]{1,80}", segment)
            for segment in parts.path[1:].split("/")):
        raise Refused("invalid_fixture_url")
    return raw


def checked_value(key, value):
    if key in ("digest", "query_digest", "render_digest", "result_digest", "model_digest", "config_digest"):
        if type(value) is not str or not _DIGEST.fullmatch(value):
            raise Refused("invalid_digest")
    elif key == "language":
        if type(value) is not str or value not in ("tr", "en", "de", "tr-en-de"):
            raise Refused("invalid_language")
    elif key == "page_order":
        if (type(value) is not tuple or not 1 <= len(value) <= 16
                or any(type(p) is not int or not 1 <= p <= 500 for p in value)
                or len(set(value)) != len(value)):
            raise Refused("invalid_page_order")
    elif key == "part_digests":
        if (type(value) is not tuple or not 1 <= len(value) <= 16
                or any(type(d) is not str or not _DIGEST.fullmatch(d) for d in value)):
            raise Refused("invalid_part_digests")
    elif key == "page":
        if type(value) is not int or not 1 <= value <= 500:
            raise Refused("invalid_page")
    elif key == "element":
        if type(value) is not str or value not in ("message","change"):
            raise Refused("invalid_fixture_element")
    elif key == "url":
        public_fixture_url(value)
    elif key == "origin":
        if (type(value) is not str or not _ORIGIN.fullmatch(value)
                or "." not in value or ".." in value
                or any(not re.fullmatch(r"[a-z][a-z0-9-]{0,62}", label)
                       or label.endswith("-") for label in value.split("."))
                or value.endswith((".local", ".internal", ".localhost"))):
            raise Refused("invalid_fixture_origin")
    else:
        if type(value) is not str:
            raise Refused("invalid_identity")
        token(value)
    return value


@dataclass(frozen=True)
class CapabilityCall:
    adapter: str
    version: str
    operation: str
    args: tuple

    def checked(self):
        for value in (self.adapter, self.version, self.operation):
            if type(value) is not str:
                raise Refused("invalid_identity")
            token(value)
        spec = CAPABILITIES.get((self.adapter, self.operation))
        if spec is None:
            raise Refused("unsupported_capability")
        if type(self.args) is not tuple or len(self.args) != len(spec[2]):
            raise Refused("invalid_arguments")
        for pair, key in zip(self.args, spec[2]):
            if (type(pair) is not tuple or len(pair) != 2
                    or type(pair[0]) is not str or pair[0] != key):
                raise Refused("invalid_arguments")
            checked_value(key, pair[1])
        if "output" in spec[2] and dict(self.args)["output"] == dict(self.args)["artifact"]:
            raise Refused("source_overwrite_denied")
        if self.operation in ("text_to_wav","neural_text_to_wav","transcribe_wav") and dict(self.args)["language"] not in ("tr","en","de"):
            raise Refused("invalid_speech_language")
        if self.operation=="pdf_merge":
            args=dict(self.args)
            if len(args["page_order"])!=len(args["part_digests"]):
                raise Refused("pdf_merge_part_count")
        return self

    def request(self, context, *, actor="local"):
        self.checked()
        if type(context) is not Context:
            raise Refused("invalid_context")
        action, classification, _ = CAPABILITIES[(self.adapter, self.operation)]
        encoded = json.dumps((self.adapter, self.version, self.operation, self.args),
                             ensure_ascii=True, separators=(",", ":")).encode("ascii")
        return Request(context, action, sha256(encoded).hexdigest(), actor, classification).checked()


def simulate(gateway, grant, context, call, *, actor="local"):
    """Single-use claim and checked publication of a synthetic receipt only."""
    if type(gateway) is not FixtureGateway or type(call) is not CapabilityCall:
        raise Refused("invalid_fixture")
    request = call.request(context, actor=actor)
    gateway.claim(grant, request)
    gateway.checkpoint(grant, request)
    return ("SIMULATED_ONLY", call.adapter, call.operation, request.target)
