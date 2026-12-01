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


def main(binary, destination=None):
    output = subprocess.check_output([binary, "--trajectory"])
    rows = trajectory_rows(output)
    steps = [*range(0, 6284, 100), 6283]
    assert [int(row["step"]) for row in rows] == steps
    for step, row in zip(steps, rows):
        time, x, y = (float(row[key]) for key in ("time", "x", "y"))
        assert time == step * 0.001
        assert math.hypot(x - math.cos(time), y - math.sin(time)) < 3e-6

    summary = dict(line.split("=", 1) for line in
                   subprocess.check_output([binary], text=True).splitlines())
    last = rows[-1]
    endpoint_error = math.hypot(float(last["x"]) - math.cos(time),
                                float(last["y"]) - math.sin(time))
    assert math.isclose(endpoint_error, float(summary["endpoint_error_steps_6283"]), rel_tol=1e-7)
    if destination is not None:
        Path(destination).write_bytes(output)
    print(f'{len(rows)} samples verified; final row: {last}')


if __name__ == "__main__":
    main(*sys.argv[1:])
