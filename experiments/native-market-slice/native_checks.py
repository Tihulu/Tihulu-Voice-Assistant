# SPDX-License-Identifier: AGPL-3.0-only
import unittest
import gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk
from catalog_view import CatalogView
from science_research import SCIENCE_TOOLS


class NativeCatalogTests(unittest.TestCase):
    def setUp(self):
        self.window = Gtk.Window()
        self.view = CatalogView()
        self.window.set_child(self.view)

    def tearDown(self):
        self.window.destroy()

    def select(self, intent):
        row = next(r for r, i in self.view._rows.items() if i == intent)
        self.view.list.select_row(row)

    def test_catalog_is_exact_registry(self):
        self.assertEqual(set(self.view._rows.values()), set(SCIENCE_TOOLS))
        self.assertIn(str(len(SCIENCE_TOOLS)), self.view.count.get_text())

    def test_search_and_source_details(self):
        self.view.search.set_text("timesfm")
        self.assertEqual(set(self.view._rows.values()), {"time_series_forecast"})
        self.select("time_series_forecast")
        self.assertIn(SCIENCE_TOOLS["time_series_forecast"].source, self.view.source.get_text())
        self.assertIn("not verified", self.view.status.get_text())

    def test_hidden_selection_does_not_keep_details(self):
        self.select("time_series_forecast")
        self.view.search.set_text("no-result-123")
        self.assertEqual(len(self.view._rows), 0)
        self.assertEqual(self.view.source.get_text(), "")
        self.assertEqual(self.view.status.get_text(), "")

    def test_visible_selection_preserved_and_category_filter(self):
        self.select("time_series_forecast")
        self.view.search.set_text("forecast")
        self.assertEqual(self.view._rows[self.view.list.get_selected_row()], "time_series_forecast")
        self.view.search.set_text("")
        self.view.category.set_selected(self.view.domains.index("mathematics"))
        self.assertTrue(self.view._rows)
        self.assertTrue(all(SCIENCE_TOOLS[i].domain == "mathematics"
                            for i in self.view._rows.values()))
        self.assertEqual(self.view.source.get_text(), "")

    def test_service_is_not_installable_engine(self):
        self.select("gaia_catalogue")
        self.assertIn("not a downloadable engine", self.view.status.get_text())

    def test_empty_results_can_recover(self):
        self.view.search.set_text("no-result-123")
        self.assertEqual(len(self.view._rows), 0)
        self.view.search.set_text("time_series_forecast")
        self.assertEqual(set(self.view._rows.values()), {"time_series_forecast"})


if __name__ == "__main__":
    Gtk.init()
    unittest.main()
