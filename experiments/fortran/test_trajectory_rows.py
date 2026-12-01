# SPDX-License-Identifier: AGPL-3.0-only
import unittest

from check_trajectory import check_endpoint_summary, trajectory_rows


class TrajectoryRowTests(unittest.TestCase):
    def test_four_fields(self):
        rows = trajectory_rows(b"step,time,x,y\n0,0,1,0\n")
        self.assertEqual(rows, [{"step": "0", "time": "0", "x": "1", "y": "0"}])

    def test_invalid_width_after_valid_sample(self):
        for row in (b"100,.1,.99", b"100,.1,.99,.1,", b"100,.1,.99,.1,extra", b""):
            with self.subTest(row=row), self.assertRaisesRegex(ValueError, "four fields"):
                trajectory_rows(b"step,time,x,y\n0,0,1,0\n" + row + b"\n")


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
