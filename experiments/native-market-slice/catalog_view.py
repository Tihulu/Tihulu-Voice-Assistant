# SPDX-License-Identifier: AGPL-3.0-only
"""Standalone native GTK4, read-only science catalog pilot. No network or effects."""
import gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk, Gio

from science_research import SCIENCE_TOOLS, route_info


def label(text="", css=None, wrap=False):
    widget = Gtk.Label(label=text, xalign=0)
    widget.set_wrap(wrap)
    if css:
        widget.add_css_class(css)
    return widget


def inset(box, size=16):
    for side in ("top", "bottom", "start", "end"):
        getattr(box, "set_margin_" + side)(size)
    return box


class CatalogView(Gtk.Box):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._records = tuple(sorted(SCIENCE_TOOLS.values(),
                                     key=lambda t: (t.adapter, t.intent)))
        self._rows = {}
        self._rebuilding = False
        header = inset(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8))
        header.append(label("Scientific tools", "title-1"))
        header.append(label("Offline catalog • discovery only • availability not verified",
                            "dim-label", True))
        self.search = Gtk.SearchEntry()
        if self.search.find_property("placeholder-text") is not None:
            self.search.set_property("placeholder-text", "Search tools, operations or domains")
        else:
            header.append(label("Search tools, operations or domains", wrap=True))
        self.search.update_property([Gtk.AccessibleProperty.LABEL],
                                    ["Search scientific tools"])
        header.append(self.search)
        categories = ("All domains",) + tuple(sorted({t.domain for t in self._records}))
        self.domains = categories
        self.category = Gtk.DropDown.new_from_strings(list(categories))
        self.category.update_property([Gtk.AccessibleProperty.LABEL], ["Scientific domain"])
        header.append(self.category)
        self.count = label("", "dim-label")
        header.append(self.count)
        self.append(header)
        self.append(Gtk.Separator())
        split = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        split.set_vexpand(True)
        split.set_wide_handle(True)
        self.append(split)
        self.list = Gtk.ListBox()
        self.list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.list.update_property([Gtk.AccessibleProperty.LABEL], ["Catalog results"])
        self.list.add_css_class("navigation-sidebar")
        self.empty = inset(label("No tools match. Try another term or domain.", wrap=True))
        self.list.set_placeholder(self.empty)
        left = Gtk.ScrolledWindow()
        left.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        left.set_min_content_width(240)
        left.set_child(self.list)
        split.set_start_child(left)
        split.set_resize_start_child(False)
        split.set_shrink_start_child(False)
        self.details = inset(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12), 20)
        self.title = label("Select a tool", "title-2", True)
        self.details.append(self.title)
        self.description = label("Select a catalog entry to inspect its supported operation.",
                                 wrap=True)
        self.details.append(self.description)
        self.source = label("", wrap=True)
        self.source.set_selectable(True)
        self.details.append(self.source)
        self.status = label("", "dim-label", True)
        self.details.append(self.status)
        right = Gtk.ScrolledWindow()
        right.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        right.set_child(self.details)
        split.set_end_child(right)
        split.set_shrink_end_child(False)
        split.set_position(300)
        self.search.connect("changed", self._refresh)
        self.category.connect("notify::selected", self._refresh)
        self.list.connect("row-selected", self._selected)
        self._refresh()

    def _refresh(self, *_args):
        prior = self.list.get_selected_row()
        selected = self._rows.get(prior)
        terms = self.search.get_text().replace("_", " ").casefold().split()
        domain = self.domains[self.category.get_selected()]
        self._rebuilding = True
        try:
            for row in tuple(self._rows):
                self.list.remove(row)
            self._rows.clear()
            for t in self._records:
                haystack = " ".join((t.adapter, t.intent, t.operation, t.domain))
                haystack = haystack.replace("_", " ").casefold()
                if domain != "All domains" and t.domain != domain:
                    continue
                if not all(term in haystack for term in terms):
                    continue
                row = Gtk.ListBoxRow()
                content = inset(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4), 10)
                content.append(label(t.adapter.replace("_", " "), wrap=True))
                content.append(label(t.intent.replace("_", " "), "dim-label", True))
                row.set_child(content)
                self.list.append(row)
                self._rows[row] = t.intent
                if t.intent == selected:
                    self.list.select_row(row)
            self.count.set_text(f"{len(self._rows)} of {len(self._records)} catalog operations")
        finally:
            self._rebuilding = False
        self._selected(self.list, self.list.get_selected_row())

    def _selected(self, _box, row):
        if self._rebuilding:
            return
        intent = self._rows.get(row)
        if intent is None:
            self.title.set_text("Select a tool")
            self.description.set_text("Select a catalog entry to inspect its supported operation.")
            self.source.set_text("")
            self.status.set_text("")
            return
        tool, action, classification, _, _ = route_info(intent)
        self.title.set_text(tool.adapter.replace("_", " "))
        self.description.set_text(
            f"Domain: {tool.domain.replace('_', ' ')}\n"
            f"Operation: {tool.operation.replace('_', ' ')}\n"
            f"Catalog identity: {intent}\n"
            f"Data classification: {classification}")
        self.source.set_text("Registered source (not fetched):\n" + tool.source)
        self.status.set_text(
            "Public service candidate — not a downloadable engine." if action == "research"
            else "Engine candidate — installation and activation not verified.")


class CatalogApplication(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="org.tihulu.Jarvis.CatalogPilot",
                         flags=Gio.ApplicationFlags.NON_UNIQUE)

    def do_activate(self):
        window = Gtk.ApplicationWindow(application=self)
        window.set_title("Jarvis — Scientific catalog pilot")
        window.set_default_size(1000, 650)
        window.set_child(CatalogView())
        window.present()


if __name__ == "__main__":
    raise SystemExit(CatalogApplication().run(None))
