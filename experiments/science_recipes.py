# SPDX-License-Identifier: AGPL-3.0-only
"""Closed science recipe reference. No Manim/YADE import or execution.

The canonical bytes describe an approved template, not a program. A future
broker must store and resolve these exact bytes using an owned artifact handle,
then independently review the renderer, resource caps and runtime isolation.
"""
from dataclasses import dataclass
from hashlib import sha256
import json
import math

from gateway import Refused
from science_research import propose


def _integer(value, minimum, maximum):
    if type(value) is not int or not minimum <= value <= maximum:
        raise Refused("invalid_science_integer")
    return value


def _number(value, minimum, maximum):
    if (type(value) not in (int, float) or not minimum <= value <= maximum
            or not math.isfinite(value)):
        raise Refused("invalid_science_number")
    return float(value)


def _encode(fields):
    return json.dumps(fields, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode("ascii")


@dataclass(frozen=True)
class ManimRecipe:
    template: str
    duration_seconds: int
    samples: int
    quality: str

    def canonical(self):
        if type(self.template) is not str or self.template not in (
                "orbit_xy", "bloch_sphere", "harmonic_wave", "vector_field"):
            raise Refused("unsupported_scene_template")
        if type(self.quality) is not str or self.quality not in ("preview", "standard"):
            raise Refused("unsupported_scene_quality")
        return _encode({"schema": "manim-recipe-v1", "template": self.template,
                        "duration_seconds": _integer(self.duration_seconds, 1, 60),
                        "samples": _integer(self.samples, 2, 4096), "quality": self.quality})


@dataclass(frozen=True)
class DemRecipe:
    """Synthetic dry spherical packing template; SI units; not a validated material model."""
    particles: int
    radius_m: float
    density_kg_m3: float
    gravity_m_s2: float
    friction_coefficient: float
    max_steps: int
    seed: int

    def canonical(self):
        return _encode({"schema": "dem-recipe-v1", "template": "dry_sphere_settling",
                        "particles": _integer(self.particles, 2, 2000),
                        "radius_m": _number(self.radius_m, 1e-6, 1.0),
                        "density_kg_m3": _number(self.density_kg_m3, 100, 30000),
                        "gravity_m_s2": _number(self.gravity_m_s2, 0, 100),
                        "friction_coefficient": _number(self.friction_coefficient, 0, 2),
                        "max_steps": _integer(self.max_steps, 1, 100000),
                        "seed": _integer(self.seed, 0, 2**32 - 1)})


def recipe_proposal(recipe, version, artifact, output):
    """Bind canonical recipe digest to the existing checked proposal."""
    if type(recipe) is ManimRecipe:
        intent = "math_animation"
    elif type(recipe) is DemRecipe:
        intent = "granular_simulation"
    else:
        raise Refused("unsupported_science_recipe")
    data = recipe.canonical()
    call = propose(intent, version, (("artifact", artifact),
                                    ("digest", sha256(data).hexdigest()),
                                    ("output", output)))
    return call, data
