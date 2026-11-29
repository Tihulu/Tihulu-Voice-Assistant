! SPDX-License-Identifier: AGPL-3.0-only
! Dimensionless circular orbit around fixed unit central mass; fixture only.
program orbit_reference
  use iso_fortran_env, only: real64
  implicit none
  integer, parameter :: steps = 6283
  real(real64), parameter :: dt = 0.001_real64
  real(real64) :: x(2), v(2), a(2), next_a(2), r, e0, energy, max_error
  integer :: i
  x = [1.0_real64, 0.0_real64]
  v = [0.0_real64, 1.0_real64]
  a = -x
  e0 = -0.5_real64
  max_error = 0.0_real64
  do i = 1, steps
    x = x + dt*v + 0.5_real64*dt*dt*a
    r = sqrt(dot_product(x,x))
    next_a = -x/r**3
    v = v + 0.5_real64*dt*(a + next_a)
    a = next_a
    energy = 0.5_real64*dot_product(v,v) - 1.0_real64/r
    max_error = max(max_error, abs(energy-e0))
  end do
  write(*,'(a,es15.7)') 'max_energy_error=', max_error
  write(*,'(a,es15.7)') 'return_position_error=', sqrt(sum((x-[1.0_real64, 0.0_real64])**2))
  if (max_error > 1.0e-8_real64) error stop 'energy tolerance'
  if (sqrt(sum((x-[1.0_real64, 0.0_real64])**2)) > 0.001_real64) error stop 'orbit tolerance'
end program orbit_reference
