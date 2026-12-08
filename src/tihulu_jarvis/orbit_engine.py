# SPDX-License-Identifier: AGPL-3.0-only
"""Integrate two independent planar test particles from reviewed normalized data."""
import math
from dataclasses import dataclass

from .orbit_model import OrbitModel, SolverSettings, parse_model
from .voice.m1 import Hold


@dataclass(frozen=True)
class OrbitSample:
    time: float
    states: tuple[tuple[float, ...], tuple[float, ...]]  # (x, y, vx, vy) per body


@dataclass(frozen=True)
class OrbitSolution:
    model: OrbitModel
    settings: SolverSettings
    scipy_version: str
    numpy_version: str
    rhs_evaluations: tuple[int, int]  # coarse, fine; includes interpolation
    max_position_difference: float
    samples: tuple[OrbitSample, ...]  # fine grid only, in the model's frame


def _derivative(state, mu):
    x, y, vx, vy = map(float, state)
    radius = math.hypot(x, y)
    if not (math.isfinite(radius) and radius > 0 and math.isfinite(vx) and math.isfinite(vy)):
        raise Hold("orbit_unusable_state")
    acceleration = (mu / radius) / radius
    if not math.isfinite(acceleration) or acceleration == 0:
        raise Hold("orbit_unusable_state")
    return vx, vy, -(x / radius) * acceleration, -(y / radius) * acceleration


def integrate_orbits(source: bytes, expected_sha256: str, settings: SolverSettings, *, checkpoint):
    """Validate both integrations before returning any samples. No path, job or UI access."""
    checkpoint()
    model = parse_model(source)
    if model.source_sha256 != expected_sha256:
        raise Hold("orbit_model_changed")
    fixed = SolverSettings()
    if type(settings) is not SolverSettings or settings != fixed:
        raise Hold("orbit_unsupported_settings")
    try:
        import numpy as np
        import scipy
        from scipy.integrate import solve_ivp
    except (ImportError, OSError):
        raise Hold("orbit_engine_unavailable") from None

    start, end = float(model.epoch), float(model.end_time)
    initial = tuple(float(v) for state in model.states for v in state)
    mu = float(model.mu)
    evaluations = 0

    def rhs(t, state):
        nonlocal evaluations
        checkpoint()
        if evaluations >= fixed.max_rhs_total:
            raise Hold("orbit_evaluation_budget")
        evaluations += 1
        return (*_derivative(state[:4], mu), *_derivative(state[4:], mu))

    def integrate_grid(times, step):
        checkpoint()
        before = evaluations
        # This force is autonomous. A large absolute epoch must not set the
        # integrator's minimum step above the reviewed maximum step.
        result = solve_ivp(rhs, (0.0, times[-1]), initial, method="DOP853", t_eval=times,
                           max_step=step, rtol=fixed.rtol, atol=fixed.atol)
        if (result.status != 0 or not result.success or not np.array_equal(result.t, times)
                or result.y.shape != (8, len(times)) or not np.isfinite(result.y).all()):
            raise Hold("orbit_incomplete_solution")
        return result.y.T.reshape(len(times), 2, 4), evaluations - before

    try:
        with np.errstate(over="raise", invalid="raise", divide="raise", under="ignore"):
            times = np.linspace(start, end, fixed.samples_per_grid)
            if not np.isfinite(times).all() or not (np.diff(times) > 0).all():
                raise Hold("orbit_unusable_time_grid")
            elapsed = times - start
            coarse, coarse_calls = integrate_grid(elapsed, fixed.max_steps[0])
            fine, fine_calls = integrate_grid(elapsed, fixed.max_steps[1])
            # A real copy in this runtime's own array type also normalizes
            # away any array left behind by a re-initialized numeric backend.
            delta = np.array(coarse[:, :, :2] - fine[:, :, :2], dtype=float, copy=True)
            # Only a reviewable real-valued difference grid may be reduced. An
            # empty, object-typed or non-finite grid is refused by the contract
            # here instead of surfacing the numeric core's own error class.
            if (delta.dtype.kind != "f" or delta.shape != (len(times), 2, 2)
                    or delta.size == 0 or not np.isfinite(delta).all()):
                raise Hold("orbit_incomplete_solution")
            # An explicit initial keeps the reduction from converting numpy's internal
            # no-value sentinel, which some re-initialized numeric backends
            # refuse and surface as an internal TypeError instead of a result.
            distance = np.hypot(delta[:, :, 0], delta[:, :, 1])
            discrepancy = float(distance.max(initial=-math.inf))
    except (ArithmeticError, ValueError, TypeError) as e:
        raise Hold("orbit_numerical_range") from e
    if not math.isfinite(discrepancy) or discrepancy > fixed.position_tolerance:
        raise Hold("orbit_not_converged")
    samples = tuple(OrbitSample(float(t), (tuple(map(float, a)), tuple(map(float, b))))
                    for t, (a, b) in zip(times, fine))
    checkpoint()
    return OrbitSolution(model, fixed, scipy.__version__, np.__version__, (coarse_calls, fine_calls),
                         discrepancy, samples)
