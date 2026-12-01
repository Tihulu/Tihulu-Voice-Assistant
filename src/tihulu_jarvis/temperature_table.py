# SPDX-License-Identifier: AGPL-3.0-only
"""GTK sample table backed by the verified series already in the result."""
from gi.repository import Gio, GObject, Gtk


class SampleRow(GObject.Object):
    def __init__(self, point):
        super().__init__()
        self.point = point


class SampleRows(GObject.Object, Gio.ListModel):
    """Create stable row objects on demand, even for a 10,000-sample chart."""

    def __init__(self, points):
        super().__init__()
        self.points = points
        self.rows = {}

    def do_get_item_type(self):
        return SampleRow.__gtype__

    def do_get_n_items(self):
        return len(self.points)

    def do_get_item(self, position):
        if position >= len(self.points):
            return None
        if position not in self.rows:
            self.rows[position] = SampleRow(self.points[position])
        return self.rows[position]


def sample_table(points, name, headers):
    view = Gtk.ColumnView.new(Gtk.NoSelection.new(SampleRows(points)))
    view.update_property([Gtk.AccessibleProperty.LABEL], [name])

    def setup(factory, item):
        item.set_child(Gtk.Label(xalign=1))

    def bind(factory, item, column):
        value = item.get_item().point[column]
        item.get_child().set_text(str(value).removesuffix(".0"))

    for column, header in enumerate(headers):
        factory = Gtk.SignalListItemFactory()
        factory.connect("setup", setup)
        factory.connect("bind", bind, column)
        view.append_column(Gtk.ColumnViewColumn.new(header, factory))

    scroll = Gtk.ScrolledWindow(propagate_natural_height=True)
    if len(points) <= 5:
        # A short table scrolls with the conversation. Let GTK measure its
        # full height, including the header and the user's font size.
        scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
    else:
        scroll.set_min_content_height(220)
        scroll.set_max_content_height(220)
    scroll.set_child(view)
    return scroll
