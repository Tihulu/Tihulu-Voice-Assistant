# SPDX-License-Identifier: AGPL-3.0-only
import unittest

from check_trajectory import trajectory_rows


class TrajectoryRowTests(unittest.TestCase):
    def test_four_fields(self):
        rows = trajectory_rows(b"step,time,x,y\n0,0,1,0\n")
        self.assertEqual(rows, [{"step": "0", "time": "0", "x": "1", "y": "0"}])

    def test_invalid_width_after_valid_sample(self):
        for row in (b"100,.1,.99", b"100,.1,.99,.1,", b"100,.1,.99,.1,extra", b""):
            with self.subTest(row=row), self.assertRaisesRegex(ValueError, "four fields"):
                trajectory_rows(b"step,time,x,y\n0,0,1,0\n" + row + b"\n")


if __name__ == "__main__":
    unittest.main()
