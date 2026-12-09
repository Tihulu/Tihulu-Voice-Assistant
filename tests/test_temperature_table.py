# SPDX-License-Identifier: AGPL-3.0-only
# Distributed without warranty; see LICENSE for the full terms.
"""Sample-table tests with a recording stand-in for the missing GTK runtime.

This host cannot import GTK 4 (`Namespace Gtk not available`), so the module
is imported against a documented recording stub: only this module's own logic
is asserted — row stability, out-of-range handling, column wiring, the
accessible label and the short/long scroll policy. The real GTK adapter stays
measured by the CI-native suite in `tests/gtk/`.
"""
import sys
import types
import unittest
from unittest.mock import patch


class _Label:
    def __init__(self, **_kwargs):
        self.text = ""

    def set_text(self, text):
        self.text = text


class _Factory:
    def __init__(self):
        self.handlers = {}

    def connect(self, name, handler, *bound):
        self.handlers[name] = (handler, bound)


class _Column:
    def __init__(self, header, factory):
        self.header = header
        self.factory = factory


class _Selection:
    def __init__(self, model):
        self.model = model


class _View:
    def __init__(self, model):
        self.model = model
        self.columns = []
        self.accessible = None

    def update_property(self, names, values):
        self.accessible = dict(zip([str(n) for n in names], values))

    def append_column(self, column):
        self.columns.append(column)


class _Scroll:
    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.child = None
        self.policy = None
        self.min_height = None
        self.max_height = None

    def set_policy(self, horizontal, vertical):
        self.policy = (horizontal, vertical)

    def set_min_content_height(self, height):
        self.min_height = height

    def set_max_content_height(self, height):
        self.max_height = height

    def set_child(self, child):
        self.child = child


def _gtk_stub():
    """A recording Gtk namespace: constructors keep their arguments."""
    module = types.ModuleType("gi.repository.Gtk")
    module.Label = _Label
    module.SignalListItemFactory = _Factory
    module.ColumnViewColumn = types.SimpleNamespace(new=_Column)
    module.ColumnView = types.SimpleNamespace(new=_View)
    module.NoSelection = types.SimpleNamespace(new=_Selection)
    module.ScrolledWindow = _Scroll
    module.AccessibleProperty = types.SimpleNamespace(LABEL="accessible-label")
    module.PolicyType = types.SimpleNamespace(AUTOMATIC="automatic", NEVER="never")
    module.WrapMode = types.SimpleNamespace(WORD_CHAR="word-char")
    return module


class _Item:
    def __init__(self, point, child=None):
        self.point = point
        self.child = child

    def set_child(self, child):
        self.child = child

    def get_item(self):
        # The module reads item.get_item().point; the stand-in is the row.
        return self

    def get_child(self):
        return self.child


def setUpModule():
    module = _gtk_stub()
    patch.dict(sys.modules, {"gi.repository.Gtk": module}).start()
    global sample_table
    import tihulu_jarvis.temperature_table as loaded
    sample_table = loaded.sample_table
    globals()["SampleRows"] = loaded.SampleRows


def tearDownModule():
    patch.stopall()
    sys.modules.pop("tihulu_jarvis.temperature_table", None)


class RowModelTests(unittest.TestCase):
    def points(self, count):
        return [(index, float(index)) for index in range(count)]

    def test_rows_report_the_series_length(self):
        self.assertEqual(SampleRows(self.points(7)).do_get_n_items(), 7)
        self.assertEqual(SampleRows(()).do_get_n_items(), 0)

    def test_a_row_is_created_once_and_stays_stable(self):
        points = self.points(4)
        rows = SampleRows(points)
        self.assertIs(rows.do_get_item(2), rows.do_get_item(2))
        self.assertIs(rows.do_get_item(2).point, points[2])

    def test_an_out_of_range_position_returns_none(self):
        rows = SampleRows(self.points(3))
        self.assertIsNone(rows.do_get_item(3))
        self.assertIsNone(rows.do_get_item(99))

    def test_rows_are_plain_python_objects_with_the_point(self):
        row = SampleRows(self.points(2)).do_get_item(1)
        self.assertEqual(tuple(row.point), (1, 1.0))


class TableWiringTests(unittest.TestCase):
    def build(self, points, headers=("time", "temperature")):
        return sample_table(points, "Samples", headers)

    def test_one_column_per_header_in_order(self):
        view = self.build([(0.0, 1.0), (1.0, 2.0)]).child
        self.assertEqual([column.header for column in view.columns],
                         ["time", "temperature"])

    def test_the_table_carries_the_accessible_label(self):
        view = self.build([(0.0, 1.0)]).child
        self.assertEqual(view.accessible, {"accessible-label": "Samples"})

    def test_the_selection_wraps_the_same_row_model(self):
        scroll = self.build([(0.0, 1.0)])
        view = scroll.child
        self.assertIs(view.model.model.get_n_items(), 1)

    def test_a_short_table_scrolls_with_the_conversation(self):
        scroll = self.build([(0.0, 1.0)] * 5)
        self.assertEqual(scroll.policy, ("automatic", "never"))
        self.assertIsNone(scroll.min_height)
        self.assertIsNone(scroll.max_height)

    def test_a_long_table_is_capped_at_the_measured_height(self):
        scroll = self.build([(float(i), float(i)) for i in range(6)])
        self.assertEqual((scroll.min_height, scroll.max_height), (220, 220))

    def test_a_bound_label_shows_the_plain_number(self):
        scroll = self.build([(0.0, 1.0)])
        column = scroll.child.columns[0]
        factory = column.factory
        setup, _ = factory.handlers["setup"]
        bind, bound = factory.handlers["bind"]
        label = _Label()
        setup(None, _Item((0.0, 1.0), label))
        bind(None, _Item((0.0, 1.0), label), *bound)
        self.assertEqual(label.text, "0")
        bind(None, _Item((2.5, 1.0), label), *bound)
        self.assertEqual(label.text, "2.5")
        plain = _Label()
        bind(None, _Item((3.0, 7.25), plain), 1)
        self.assertEqual(plain.text, "7.25")