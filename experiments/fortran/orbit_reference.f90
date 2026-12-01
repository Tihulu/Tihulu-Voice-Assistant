! SPDX-License-Identifier: AGPL-3.0-only
! Dimensionless circular orbit around fixed unit central mass; fixture only.
program orbit_reference
  use iso_fortran_env, only: real64
  use ieee_arithmetic, only: ieee_is_finite
  implicit none
  integer, parameter :: base_steps = 6283, refinements = 3
  real(real64), parameter :: base_dt = 0.001_real64, final_time = base_steps * base_dt
  real(real64) :: endpoint_error(refinements), position(2), dt, max_energy_error, return_distance
  real(real64) :: error_ratio
  integer :: level, steps

  character(len=32) :: option
  integer :: argument_status

  if (command_argument_count() /= 0) then
    call get_command_argument(1, option, status=argument_status)
    if (command_argument_count() /= 1 .or. argument_status /= 0 .or. option /= '--trajectory') then
      error stop 'usage: orbit_reference [--trajectory]'
    end if
    write(*,'(a)') 'step,time,x,y'
    call integrate_orbit(1.0_real64, base_steps, base_dt, position, max_energy_error, sample_stride=100)
    stop
  end if

  do level = 1, refinements
    steps = base_steps * 2**(level - 1)
    dt = base_dt / 2**(level - 1)
    call integrate_orbit(1.0_real64, steps, dt, position, max_energy_error)
    if (level == 1) then
      return_distance = norm2(position - [1.0_real64, 0.0_real64])
      write(*,'(a,es15.7)') 'max_energy_error=', max_energy_error
      write(*,'(a,es15.7)') 'return_position_error=', return_distance
      if (return_distance > 0.001_real64) error stop 'orbit tolerance'
      write(*,'(a,f8.5)') 'final_time=', final_time
    end if
    if (max_energy_error > 1.0e-8_real64) error stop 'energy tolerance'

    ! The integration ends at t = 6.283. The analytic solution is at (1,0) at 2*pi.
    endpoint_error(level) = norm2(position - [cos(final_time), sin(final_time)])
    if (.not. ieee_is_finite(endpoint_error(level))) error stop 'nonfinite endpoint error'
    if (endpoint_error(level) <= 0.0_real64) error stop 'unresolved endpoint error'
    write(*,'(a,i0,a,es15.7)') 'endpoint_error_steps_', steps, '=', endpoint_error(level)
  end do

  if (endpoint_error(1) > 3.0e-6_real64) error stop 'analytic endpoint tolerance'
  do level = 2, refinements
    error_ratio = endpoint_error(level-1) / endpoint_error(level)
    write(*,'(a,i0,a,es15.7)') 'refinement_ratio_', level-1, '=', error_ratio
    ! Halving dt at the same final time should quarter the second-order global error.
    if (error_ratio < 3.8_real64 .or. error_ratio > 4.2_real64) error stop 'orbit convergence'
  end do

  call check_radius_two()
contains
  subroutine check_radius_two()
    real(real64), parameter :: phase = final_time / sqrt(8.0_real64)
    real(real64) :: endpoint(2), error, energy_error

    ! At radius two, Newtonian angular frequency is 1/sqrt(8).
    call integrate_orbit(2.0_real64, base_steps, base_dt, endpoint, energy_error)
    error = norm2(endpoint - 2.0_real64 * [cos(phase), sin(phase)])
    write(*,'(a,es15.7)') 'radius_two_endpoint_error=', error
    if (.not. ieee_is_finite(error) .or. error > 3.0e-7_real64) error stop 'radius two endpoint tolerance'
    if (energy_error > 1.0e-8_real64) error stop 'radius two energy tolerance'
  end subroutine check_radius_two

  subroutine integrate_orbit(initial_radius, steps, dt, position, max_error, sample_stride)
    integer, optional, intent(in) :: sample_stride
    integer, intent(in) :: steps
    real(real64), intent(in) :: initial_radius, dt
    real(real64), intent(out) :: position(2), max_error
    real(real64) :: velocity(2), acceleration(2), next_acceleration(2), radius, energy
    integer :: i

    position = [initial_radius, 0.0_real64]
    velocity = [0.0_real64, 1.0_real64 / sqrt(initial_radius)]
    acceleration = -position / initial_radius**3
    max_error = 0.0_real64
    if (present(sample_stride)) call write_sample(0, dt, position)
    do i = 1, steps
      position = position + dt*velocity + 0.5_real64*dt*dt*acceleration
      radius = sqrt(dot_product(position,position))
      if (.not. ieee_is_finite(radius) .or. radius <= 0.0_real64) error stop 'invalid orbit radius'
      next_acceleration = -position/radius**3
      velocity = velocity + 0.5_real64*dt*(acceleration + next_acceleration)
      acceleration = next_acceleration
      energy = 0.5_real64*dot_product(velocity,velocity) - 1.0_real64/radius
      if (.not. ieee_is_finite(energy)) error stop 'nonfinite orbital energy'
      max_error = max(max_error, abs(energy + 0.5_real64 / initial_radius))
      if (present(sample_stride)) then
        if (mod(i, sample_stride) == 0 .or. i == steps) call write_sample(i, dt, position)
      end if
    end do
  end subroutine integrate_orbit

  subroutine write_sample(step, dt, position)
    integer, intent(in) :: step
    real(real64), intent(in) :: dt, position(2)

    write(*,'(i0,3(",",es24.16e3))') step, step * dt, position
  end subroutine write_sample
end program orbit_reference
