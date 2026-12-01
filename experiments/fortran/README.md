# Circular orbit reference

This synthetic fixture models a test particle moving in a plane around a fixed
point mass under Newtonian gravity. Distance, time and speed are normalized so
that the gravitational parameter, initial radius and initial tangential speed
are all one. The unit circle has exact position `(cos(t), sin(t))` and period
`2π`. The output is suited to checking a numerical method. Comparing it to an
observation would require physical units, an epoch and a reference frame.

Compile and run from the project root with a Fortran 2008 compiler. For GNU
Fortran, the CI invocation is:

```sh
gfortran -std=f2008 -Wall -Wextra -Werror -pedantic -fcheck=all -O0 \
  experiments/fortran/orbit_reference.f90 -o orbit_reference
./orbit_reference
```

All three velocity Verlet runs stop at the same dimensionless time, **6.283**.
They take 6,283, 12,566 and 25,132 steps, with step sizes 0.001, 0.0005 and
0.00025 respectively.

| Output | Meaning |
| --- | --- |
| `max_energy_error` | Maximum absolute error in specific energy on the coarsest grid, relative to the exact value −0.5. All three grids must pass the energy check. |
| `return_position_error` | Legacy field. Distance between the coarsest computed endpoint and its initial point. Even the exact solution ends about 0.0001853 from the initial point because 6.283 falls short of a full period. |
| `final_time` | Common evaluation time in normalized units. |
| `endpoint_error_steps_N` | Euclidean distance from the computed endpoint after N steps to the analytic endpoint at 6.283. Expected values are approximately 2.0944e−6, 5.2361e−7 and 1.3090e−7. |
| `refinement_ratio_1`, `refinement_ratio_2` | Successive endpoint errors divided coarse by fine. Each should be close to four for this second-order method. |

A nonzero exit signals an invalid state or a failed tolerance. These checks cover
a single near-period circular orbit with fixed initial conditions. The reported
values are numerical error and convergence diagnostics. The program emits only
scalar summaries. It provides no trajectory samples, observational uncertainty,
perturbing bodies or measurements on a real instrument.
