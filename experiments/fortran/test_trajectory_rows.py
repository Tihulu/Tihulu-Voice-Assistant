# SPDX-License-Identifier: AGPL-3.0-only
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from check_trajectory import check_endpoint_summary, main, trajectory_rows


class TrajectoryRowTests(unittest.TestCase):
    def test_four_fields(self):
        rows = trajectory_rows(b"step,time,x,y\n0,0,1,0\n")
        self.assertEqual(rows, [{"step": "0", "time": "0", "x": "1", "y": "0"}])

    def test_invalid_width_after_valid_sample(self):
        for row in (b"100,.1,.99", b"100,.1,.99,.1,", b"100,.1,.99,.1,extra", b""):
            with self.subTest(row=row), self.assertRaisesRegex(ValueError, "four fields"):
                trajectory_rows(b"step,time,x,y\n0,0,1,0\n" + row + b"\n")


class RetentionTests(unittest.TestCase):
    def test_bad_interior_sample_preserves_prior_artifact(self):
        rows = ["step,time,x,y"]
        for step in range(0, 6201, 100):
            time = step * 0.001
            rows.append(f"{step},{time},{math.cos(time)},{math.sin(time)}")
        rows.append("6283,6.2830000000000004,0.99999998244032795,-1.8740160366509766e-4")
        summary = ("final_time=6.28300\nreturn_position_error=1.8740160e-4\n"
                   "endpoint_error_steps_6283=2.0944252e-6\n")
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "trajectory.csv"
            destination.write_bytes(b"prior verified artifact")
            for replacement in ("101,.1,1,0", "100,.2,1,0", "100,.1,nan,0"):
                damaged = rows.copy()
                damaged[2] = replacement
                data = ("\n".join(damaged) + "\n").encode("ascii")
                with self.subTest(row=replacement), patch(
                    "check_trajectory.subprocess.check_output", side_effect=[data, summary]
                ):
                    with self.assertRaises(ValueError):
                        main("orbit", destination)
                    self.assertEqual(destination.read_bytes(), b"prior verified artifact")


class EndpointSummaryTests(unittest.TestCase):
    def test_summary_fields_match_the_compiled_final_sample(self):
        # Last row and rounded summary from the 64-sample GNU Fortran reference.
        last = {"time": "6.2830000000000004", "x": "0.99999998244032795",
                "y": "-1.8740160366509766e-4"}
        summary = {"final_time": "6.28300", "return_position_error": "1.8740160e-4",
                   "endpoint_error_steps_6283": "2.0944252e-6"}
        check_endpoint_summary(last, summary)
        wrong_values = {
            "final_time": "6.28319",
            "return_position_error": summary["endpoint_error_steps_6283"],
            "endpoint_error_steps_6283": summary["return_position_error"],
        }
        for field, wrong in wrong_values.items():
            with self.subTest(field=field), self.assertRaises(ValueError):
                check_endpoint_summary(last, {**summary, field: wrong})


if __name__ == "__main__":
    unittest.main()
