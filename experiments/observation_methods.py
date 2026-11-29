# SPDX-License-Identifier: AGPL-3.0-only
"""Method selection reference; no observing, inference or execution."""
from types import MappingProxyType
from gateway import Refused
from science_research import SCIENCE_TOOLS

# Method, input data, known limitations, ordered proposal intents.
METHODS = MappingProxyType({
    "stellar_analog": (
        ("gaia_astrometry", "gaia_photometry", "stellar_parameters"),
        "Extinction, selection, uncertainty and independent crossmatch required",
        ("gaia_stellar_parameters", "stellar_candidates", "gaia_xp")),
    "stellar_photometry": (
        ("calibrated_fits",),
        "WCS, masks, PSF, zero point, crowding and completeness required",
        ("fits_analysis", "stellar_photometry", "topcat_crossmatch")),
    "stellar_spectroscopy": (
        ("calibrated_spectrum",),
        "Resolution, wavelength, radial velocity, line blends and model assumptions",
        ("stellar_spectroscopy", "nist_spectra")),
    "variability": (
        ("time_series",),
        "Window function, aliases, cadence, false positives and uncertainty",
        ("gaia_variability", "stellar_variability")),
    "planet_transit": (
        ("time_series",),
        "Dilution, eclipsing binaries, systematics and independent vetting",
        ("transit_analysis", "transit_model")),
    "radial_velocity": (
        ("rv_time_series",),
        "Activity, instrumental offsets, aliases and mass inclination degeneracy",
        ("stellar_spectroscopy", "numerical_physics")),
    "planet_direct_imaging": (
        ("calibrated_image_cube",),
        "PSF subtraction, throughput, contrast curves and common proper motion",
        ("direct_imaging",)),
    "interferometry": (
        ("oifits",),
        "Calibrator, baseline geometry, closure phase and model degeneracy",
        ("oifits_inspect", "litpro_fit")),
    "asteroseismology": (
        ("time_series", "stellar_model"),
        "Mode identification, sampling, model and rotation uncertainties",
        ("stellar_variability", "stellar_oscillations")),
    "stellar_evolution": (
        ("stellar_parameters",),
        "Composition, mixing, mass loss, initial conditions and model uncertainty",
        ("stellar_isochrones", "stellar_evolution")),
    "disk_synthetic_observation": (
        ("simulation_output",),
        "Radiative transfer, dust opacity, inclination, instrument response",
        ("disk_radiative_transfer",)),
})


def method_plan(method):
    if type(method) is not str or method not in METHODS:
        raise Refused("unsupported_observation_method")
    inputs, limits, intents = METHODS[method]
    if any(i not in SCIENCE_TOOLS for i in intents):
        raise Refused("method_engine_missing")
    return inputs, limits, intents, "PROPOSED_ACTIVATION_HOLD"
