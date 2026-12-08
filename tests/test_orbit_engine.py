# SPDX-License-Identifier: AGPL-3.0-only
import hashlib
import importlib.util
import math
import sys
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch

from tihulu_jarvis.orbit_engine import integrate_orbits
from tihulu_jarvis.orbit_model import SolverSettings
from tihulu_jarvis.voice.m1 import Hold


MODEL = (b'{"model":"fixed-central-mass","frame":"central-inertial-xy","units":"normalized",'
         b'"mu":1,"epoch":0,"end_time":51,"states":[[1,0,0,1],[4,0,0,0.5]]}')
SETTINGS = SolverSettings()


def solve(data=MODEL, *, checkpoint=lambda: None):
    return integrate_orbits(data, hashlib.sha256(data).hexdigest(), SETTINGS, checkpoint=checkpoint)


class OrbitAdmissionTests(unittest.TestCase):
    def test_digest_and_settings_checked_without_a_runtime(self):
        digest = hashlib.sha256(MODEL).hexdigest()
        with patch.dict(sys.modules, {"numpy": None, "scipy": None}):
            with self.assertRaisesRegex(Hold, "orbit_model_changed"):
                integrate_orbits(MODEL + b"\n", digest, SETTINGS, checkpoint=lambda: None)
            with self.assertRaisesRegex(Hold, "orbit_unsupported_settings"):
                integrate_orbits(MODEL, digest, replace(SETTINGS, max_rhs_total=40_000), checkpoint=lambda: None)
            with self.assertRaisesRegex(Hold, "orbit_engine_unavailable"):
                solve()


@unittest.skipUnless(importlib.util.find_spec("scipy") and importlib.util.find_spec("numpy"),
                     "optional orbit runtime unavailable")
class OrbitEngineTests(unittest.TestCase):
    def test_real_states_match_two_independent_circular_oracles(self):
        import numpy
        import scipy

        result = solve()
        self.assertEqual(result.model.source_sha256, hashlib.sha256(MODEL).hexdigest())
        self.assertEqual((result.scipy_version, result.numpy_version), (scipy.__version__, numpy.__version__))
        self.assertEqual(result.settings, SETTINGS)
        self.assertTrue(all(n > 0 for n in result.rhs_evaluations))
        self.assertLessEqual(sum(result.rhs_evaluations), SETTINGS.max_rhs_total)
        self.assertLessEqual(result.max_position_difference, SETTINGS.position_tolerance)
        self.assertEqual(len(result.samples), SETTINGS.samples_per_grid)
        for index, sample in enumerate(result.samples):
            elapsed = index * 51 / (SETTINGS.samples_per_grid - 1)
            self.assertEqual(sample.time, elapsed)
            for radius, angular_speed, state in zip((1, 4), (1, 0.125), sample.states):
                angle = angular_speed * elapsed
                position = (radius * math.cos(angle), radius * math.sin(angle))
                velocity = (-angular_speed * position[1], angular_speed * position[0])
                self.assertLess(math.dist(state[:2], position), 1e-7)
                self.assertLess(math.dist(state[2:], velocity), 1e-7)

    def test_large_epoch_does_not_change_the_physics_or_solver_step_limits(self):
        epoch = 2 ** 49
        data = MODEL.replace(b'"epoch":0,"end_time":51', f'"epoch":{epoch},"end_time":{epoch + 64}'.encode())
        large_epoch = solve(data)
        reference = solve(MODEL.replace(b'"end_time":51', b'"end_time":64'))
        self.assertEqual(large_epoch.rhs_evaluations, reference.rhs_evaluations)
        for shifted, original in zip(large_epoch.samples, reference.samples):
            self.assertEqual(shifted.time - epoch, original.time)
            self.assertEqual(shifted.states, original.states)

    def test_both_integrations_share_one_hard_budget(self):
        from scipy.integrate import solve_ivp

        counts = []

        def observed(rhs, *args, **kwargs):
            counts.append(0)

            def counted(t, state):
                value = rhs(t, state)
                counts[-1] += 1
                return value

            return solve_ivp(counted, *args, **kwargs)

        with patch("scipy.integrate.solve_ivp", side_effect=observed):
            with self.assertRaisesRegex(Hold, "orbit_evaluation_budget"):
                solve(MODEL.replace(b'"end_time":51', b'"end_time":140'))
        self.assertEqual(len(counts), 2)
        self.assertGreater(min(counts), 0)
        self.assertEqual(sum(counts), SETTINGS.max_rhs_total)

    def test_cancellation_and_unrepresentable_state_or_grid_return_no_solution(self):
        checks = 0

        def checkpoint():
            nonlocal checks
            checks += 1
            if checks == 16:
                raise Hold("analysis_cancelled")

        with self.assertRaisesRegex(Hold, "analysis_cancelled"):
            solve(checkpoint=checkpoint)
        self.assertEqual(checks, 16)
        with self.assertRaisesRegex(Hold, "orbit_unusable_state"):
            solve(MODEL.replace(b"[1,0,0,1]", b"[1e-300,0,0,1]"))
        with self.assertRaisesRegex(Hold, "orbit_unusable_time_grid"):
            solve(MODEL.replace(b'"epoch":0,"end_time":51', b'"epoch":1e16,"end_time":10000000000000002'))

    def test_rejects_partial_nonfinite_and_nonconverged_outputs(self):
        import numpy as np

        for failure, reason in (("partial", "orbit_incomplete_solution"), ("nonfinite", "orbit_incomplete_solution"),
                                ("divergent", "orbit_not_converged")):
            def response(rhs, span, initial, *, t_eval, max_step, **kwargs):
                times = t_eval[:-1] if failure == "partial" else t_eval
                states = np.repeat(np.array(initial)[:, None], len(times), axis=1)
                if failure == "nonfinite":
                    states[7, -1] = np.nan
                elif failure == "divergent" and max_step == SETTINGS.max_steps[1]:
                    states[5, 1] += 2 * SETTINGS.position_tolerance
                return SimpleNamespace(status=0, success=True, t=times, y=states)

            with self.subTest(failure=failure), patch("scipy.integrate.solve_ivp", side_effect=response):
                with self.assertRaisesRegex(Hold, reason):
                    solve()

    def test_an_unreviewable_difference_grid_is_refused_without_a_solver(self):
        # A solver answer whose states are not a reviewable real-valued grid
        # must be refused by the contract, never crash the numeric core.
        import numpy as np

        def typed(rhs, span, initial, *, t_eval, max_step, **kwargs):
            states = np.repeat(np.array(initial, dtype=object)[:, None], len(t_eval), axis=1)
            return SimpleNamespace(status=0, success=True, t=t_eval, y=states)

        with patch("scipy.integrate.solve_ivp", side_effect=typed):
            with self.assertRaisesRegex(Hold, "orbit_numerical_range"):
                solve()

    def test_an_unreadable_reduction_is_refused_with_a_clean_reason(self):
        # Any error class the numeric core raises while reducing the difference
        # grid must reach the caller as this module's own refusal reason. A
        # synthetic reduction refusal stands in for an environment-specific one.
        def boom(*_args, **_kwargs):
            raise TypeError("reduction refused")

        with patch("numpy.hypot", side_effect=boom):
            with self.assertRaisesRegex(Hold, "orbit_numerical_range"):
                solve()
