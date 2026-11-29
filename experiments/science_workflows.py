# SPDX-License-Identifier: AGPL-3.0-only
"""Reviewed workflow *templates*, not running scientific pipelines.

Port names describe intended scientific contracts; actual converters,
unit/epoch checks, artifact lineage and independent per-step grants are
still required. No automatic installation or permission inheritance.
"""
from dataclasses import dataclass
from types import MappingProxyType

from gateway import Refused
from on_demand_engines import discover
from remote_compute import digest


@dataclass(frozen=True)
class Stage:
    intent: str
    inputs: tuple
    output: str


WORKFLOWS = MappingProxyType({
    "planet_interior": (
        Stage("exoplanet_catalogue", ("approved_public_query",), "catalog_metadata"),
        Stage("planet_interior_retrieval", ("reviewed_mass_radius_bundle",),
              "interior_posterior"),
    ),
    "disk_observation": (
        Stage("disk_formation", ("reviewed_disk_parameters",), "disk_model"),
        Stage("disk_radiative_transfer", ("reviewed_radiative_transfer_input",),
              "synthetic_image"),
        Stage("ds9_fits_view", ("reviewed_fits_image",), "image_preview"),
    ),
    "stellar_research": (
        Stage("gaia_stellar_parameters", ("approved_public_query",), "catalog_metadata"),
        Stage("stellar_candidates", ("reviewed_normalized_stellar_table",),
              "candidate_table"),
        Stage("stellar_evolution", ("reviewed_stellar_model_input",), "evolution_track"),
    ),
    "plasma_cpu": (
        Stage("plasma_mhd", ("reviewed_mhd_configuration",), "simulation_output"),
        Stage("plasma_output_analysis", ("reviewed_pluto_output",), "plasma_analysis"),
    ),
    "plasma_gpu": (
        Stage("plasma_mhd_gpu", ("reviewed_gpu_mhd_configuration",), "simulation_output"),
        Stage("plasma_output_analysis", ("reviewed_compatible_pluto_output",), "plasma_analysis"),
    ),
    "ocean_world": (
        Stage("ocean_world_interior", ("reviewed_ocean_world_parameters",),
              "interior_model"),
    ),
    "time_series_prediction": (
        Stage("time_series_forecast", ("reviewed_regular_series_and_cutoff",),
              "forecast_with_quantiles_and_validation"),
    ),
    "observation_schedule": (
        Stage("astroplan_visibility", ("reviewed_target_site_time",), "visibility_windows"),
        Stage("temporal_planning", ("reviewed_temporal_constraints",), "schedule_proposal"),
    ),
})


def propose_workflow(name, available):
    """Available is a trusted synthetic intent-to-reviewed-release digest map.

    Even present evidence does not mean an engine is authorized or runnable.
    All input handoffs remain review boundaries, including between stages.
    """
    if type(name) is not str or name not in WORKFLOWS:
        raise Refused("unknown_science_workflow")
    stages = WORKFLOWS[name]
    if (type(available) is not dict or len(available) > len(stages)
            or any(type(k) is not str or k not in {s.intent for s in stages}
                   for k in available)):
        raise Refused("unexpected_workflow_engine")
    for value in available.values():
        digest(value)
    return tuple((stage, discover(stage.intent),
                  "reviewed_release_present" if stage.intent in available
                  else "catalog_only_needs_resolution",
                  "separate_input_and_execution_review")
                 for stage in stages)
