# SPDX-License-Identifier: AGPL-3.0-only
"""Check CSV samples from the compiled unit-radius orbit against its analytic solution."""
import csv
import math
from pathlib import Path
import subprocess
import sys


def trajectory_rows(output):
    reader = csv.reader(output.decode("ascii").splitlines(), strict=True)
    fields = ["step", "time", "x", "y"]
    if next(reader, None) != fields:
        raise ValueError("unexpected trajectory header")
    rows = []
    for row in reader:
        if len(row) != len(fields):
            raise ValueError("expected four fields per trajectory row")
        rows.append(dict(zip(fields, row)))
    return rows


def check_endpoint_summary(last, summary):
    time, x, y = (float(last[key]) for key in ("time", "x", "y"))
    if float(summary["final_time"]) != time:
        raise ValueError("final time differs from the last sample")
    # The unit-radius orbit starts at (1, 0) and ends before 2*pi.
    distances = {
        "return_position_error": math.hypot(x - 1.0, y),
        "endpoint_error_steps_6283": math.hypot(x - math.cos(time), y - math.sin(time)),
    }
    for field, measured in distances.items():
        # The Fortran summary prints eight significant digits.
        if not math.isclose(measured, float(summary[field]), rel_tol=1e-7):
            raise ValueError(f"{field} differs from the last sample")


def main(binary, destination=None):
    output = subprocess.check_output([binary, "--trajectory"])
    rows = trajectory_rows(output)
    steps = [*range(0, 6284, 100), 6283]
    if [int(row["step"]) for row in rows] != steps:
        raise ValueError("unexpected trajectory step sequence")
    for step, row in zip(steps, rows):
        time, x, y = (float(row[key]) for key in ("time", "x", "y"))
        if time != step * 0.001:
            raise ValueError(f"unexpected time at step {step}")
        error = math.hypot(x - math.cos(time), y - math.sin(time))
        if not error < 3e-6:
            raise ValueError(f"invalid trajectory position at step {step}")

    summary = dict(line.split("=", 1) for line in
                   subprocess.check_output([binary], text=True).splitlines())
    last = rows[-1]
    check_endpoint_summary(last, summary)
    if destination is not None:
        Path(destination).write_bytes(output)
    print(f'{len(rows)} samples verified; final row: {last}')


if __name__ == "__main__":
    main(*sys.argv[1:])
