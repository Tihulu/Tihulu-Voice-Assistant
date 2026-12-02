# SPDX-License-Identifier: AGPL-3.0-only
import math
import unittest
from decimal import Decimal
from xml.etree import ElementTree

from tihulu_jarvis import orbit_trajectory as orbit
from tihulu_jarvis.orbit_engine import OrbitSample
from tihulu_jarvis.voice.m1 import Hold

HEADER = b"step,time,x,y\n"


def chart_points(samples):
    svg = ElementTree.fromstring(orbit.trajectory_svg(samples))
    line = svg.find("{http://www.w3.org/2000/svg}polyline")
    return [tuple(map(float, pair.split(","))) for pair in line.attrib["points"].split()]


class OrbitTrajectoryTests(unittest.TestCase):
    def test_saved_bodies_share_axes_and_mark_the_same_sample(self):
        samples = [OrbitSample(float(i), ((x, y, 0., 0.), (4*x, 4*y, 0., 0.)))
                   for i, (x, y) in enumerate(((1., 0.), (0., 1.), (-1., 0.), (0., -1.)))]
        svg = ElementTree.fromstring(orbit.SavedOrbitPlot(samples).svg(1))
        lines = svg.findall("{*}polyline")
        self.assertEqual(len(lines), 2)
        for line, radius in zip(lines, (27.5, 110.)):
            actual = [tuple(map(float, s.split(","))) for s in line.get("points").split()]
            self.assertEqual(actual, [(160 + radius, 132), (160, 132 - radius),
                                      (160 - radius, 132), (160, 132 + radius)])
        dot = svg.find("{*}circle")
        square = svg.findall("{*}rect")[-1]
        self.assertEqual((float(dot.get("cx")), float(dot.get("cy"))), (160, 104.5))
        self.assertEqual((float(square.get("x")) + 4, float(square.get("y")) + 4), (160, 22))

    def test_saved_projection_handles_opposite_float_extrema_and_subnormals(self):
        for edge in (1.79e308, 5e-324):
            sample = OrbitSample(0., ((edge, -edge, 0., 0.), (-edge, edge, 0., 0.)))
            svg = ElementTree.fromstring(orbit.SavedOrbitPlot([sample]).svg(0))
            self.assertEqual([line.get("points") for line in svg.findall("{*}polyline")],
                             ["270.000,242.000", "50.000,22.000"])

    def test_exact_schema_fortran_spelling_and_irregular_final_interval(self):
        steps = [*range(0, 6201, 100), 6283]
        # Synthetic coordinates, not reference-solver output.
        data = b"\xef\xbb\xbfstep,time,x,y\r\n" + b"".join(
            f"{step}, {step * Decimal('.001'):.16E}, -2.500E+000, 1.250E+000\r\n".encode() for step in steps)
        samples = orbit.parse_trajectory(data)
        self.assertEqual(len(samples), 64)
        self.assertEqual([row[0] for row in samples], steps)
        self.assertEqual(samples[-1], (6283, Decimal("6.283"), -2.5, 1.25))
        for header in (b"time_s,temperature_c", b"step,time,y,x", b"step,time,x,y,z", b" step,time,x,y"):
            self.assertFalse(orbit.has_orbit_header(header + b"\n"))
            with self.assertRaisesRegex(Hold, "csv_invalid_header"):
                orbit.parse_trajectory(header + b"\n0,0,0,0")

    def test_invalid_or_unbounded_rows_are_not_silently_truncated(self):
        for rows in (b"", b"0,0,1", b"0,0,1,1,1", b"-1,0,1,1", b"1.0,0,1,1",
                     b"0,0.0,NaN,2", b"1,1,0,1e999", b"0,1,2,\xff", b'0,1,2,"3',
                     b"0,0,1,2\n0,1,2,3", b"0,0,1,2\n5,0,2,3"):
            with self.subTest(rows=rows), self.assertRaises(Hold):
                orbit.parse_trajectory(HEADER + rows)
        with self.assertRaisesRegex(Hold, "csv_invalid_size"):
            orbit.parse_trajectory(HEADER + b"1" * orbit.MAX_BYTES)
        data = HEADER + b"".join(f"{n},{n},1,2\n".encode() for n in range(orbit.MAX_ROWS + 1))
        with self.assertRaisesRegex(Hold, "csv_too_many_rows"):
            orbit.parse_trajectory(data)
        with self.assertRaisesRegex(Hold, "analysis_cancelled"):
            orbit.parse_trajectory(HEADER + b"0,1,2,3", cancelled=lambda: True)

    def test_equal_scale_orientation_row_order_and_open_endpoint(self):
        samples = orbit.parse_trajectory(HEADER + b"0,0,4,-1\n1,1,5,0\n3,2,1,-1\n")
        a, b, c = chart_points(samples)
        self.assertGreater(b[0], a[0])
        self.assertGreater(a[1], b[1])
        self.assertAlmostEqual(b[0] - a[0], a[1] - b[1])
        self.assertAlmostEqual(b[0] - c[0], 4 * (a[1] - b[1]))
        self.assertEqual(a[1], c[1])
        self.assertNotEqual(c, a)

    def test_degenerate_subnormal_and_opposite_extreme_coordinates(self):
        single, = chart_points(((0, 0, 4, 6),))
        self.assertEqual(single, (160, 132))
        flat = chart_points(((0, 0, 4, 6), (1, 1, 4, 6)))
        self.assertEqual(flat, [single, single])
        for delta in map(Decimal, ("5e-324", "1e-400", "1e-300", "1.79e308", "1e512")):
            with self.subTest(delta=delta):
                a, b = chart_points(((0, 0, -delta, -delta), (1, 1, delta, delta)))
                self.assertEqual(b[0] - a[0], 220)
                self.assertEqual(a[1] - b[1], 220)
                self.assertTrue(all(map(math.isfinite, (*a, *b))))
        vertical = chart_points(orbit.parse_trajectory(HEADER + b"0,0,1.79e308,0\n1,1,1.79e308,5e-324"))
        self.assertEqual(vertical, [(160, 242), (160, 22)])

    def test_exact_measurements_and_offsets_before_display_rounding(self):
        samples = orbit.parse_trajectory(HEADER +
            b"0,9007199254740992,9007199254740993,1e-400\n1,9007199254740993,9007199254740992,0")
        self.assertEqual(samples[0][2:], (9007199254740993, Decimal("1e-400")))
        self.assertEqual(samples[1][2:], (9007199254740992, 0))
        a, b = chart_points(samples)
        self.assertEqual(a[0] - b[0], 220)
        # A unit change at the end of a 64-character signed measurement.
        close = b"-" + b"9" * 62
        samples = orbit.parse_trajectory(HEADER + b"0,0," + close + b"2,0\n1,1," + close + b"1,1")
        self.assertEqual(chart_points(samples), [(50, 242), (270, 22)])
        for value in (b"1e-513", b"1e513", b"1e" + b"9" * 60):
            with self.assertRaisesRegex(Hold, "csv_trajectory_range"):
                orbit.parse_trajectory(HEADER + b"0,0," + value + b",0")
        with self.assertRaisesRegex(Hold, "analysis_cancelled"):
            orbit.trajectory_svg(samples, cancelled=lambda: True)
