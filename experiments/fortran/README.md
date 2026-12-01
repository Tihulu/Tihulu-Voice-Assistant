# Circular orbit reference

This synthetic fixture models a test particle moving in a plane around a fixed
point mass under Newtonian gravity. Distance, time and speed are normalized so
that the gravitational parameter is one. On the first orbit the initial radius
and tangential speed are both one. The unit circle has exact position `(cos(t), sin(t))` and period
`2π`. The output is suited to checking a numerical method. Comparing it to an
observation would require physical units, an epoch and a reference frame.

Compile and run from the project root with a Fortran 2008 compiler. For GNU
Fortran, the CI invocation is:

```sh
gfortran -std=f2008 -Wall -Wextra -Werror -pedantic -fcheck=all -O0 \
  experiments/fortran/orbit_reference.f90 -o orbit_reference
./orbit_reference
```

The three unit-radius velocity Verlet runs stop at the same dimensionless time, **6.283**.
They take 6,283, 12,566 and 25,132 steps, with step sizes 0.001, 0.0005 and
0.00025 respectively.

| Output | Meaning |
| --- | --- |
| `max_energy_error` | Maximum absolute error in specific energy on the coarsest grid, relative to the exact value −0.5. All three grids must pass the energy check. |
| `return_position_error` | Legacy field. Distance between the coarsest computed endpoint and its initial point. Even the exact solution ends about 0.0001853 from the initial point because 6.283 falls short of a full period. |
| `final_time` | Common evaluation time in normalized units. |
| `endpoint_error_steps_N` | Euclidean distance from the computed endpoint after N steps to the analytic endpoint at 6.283. Expected values are approximately 2.0944e−6, 5.2361e−7 and 1.3090e−7. |
| `refinement_ratio_1`, `refinement_ratio_2` | Successive endpoint errors divided coarse by fine. Each should be close to four for this second-order method. |
| `radius_two_endpoint_error` | Euclidean endpoint error for the radius-two orbit at the same time and coarsest step size. Expected value is about 1.32e−7. |

The second orbit starts at `(2, 0)` with velocity `(0, 1/√2)` and specific
energy −1/4. Its exact position is `2(cos(t/√8), sin(t/√8))`. On the unit
circle a harmonic acceleration `−x` and Newtonian acceleration `−x/|x|³`
agree at every point. Testing a second radius distinguishes their period laws.

A nonzero exit signals an invalid state or a failed tolerance. These checks cover
two circular initial conditions. The reported values are numerical error and
convergence diagnostics. The default invocation emits the scalar summaries listed above.

Run `./orbit_reference --trajectory` to print CSV columns `step,time,x,y` from the
coarsest unit-radius integration. The 64 rows cover the initial state, every
100th step, and the final step 6283. Time and both position coordinates are
dimensionless. The final interval is 83 steps. Use these computed coordinates
for an orbit plot. The fixture supplies no observational uncertainties or
measurements from an instrument.
