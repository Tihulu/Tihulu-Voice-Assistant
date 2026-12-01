# SPDX-License-Identifier: AGPL-3.0-only
import hashlib
import tempfile
import unittest
from dataclasses import FrozenInstanceError, replace
from pathlib import Path
from unittest.mock import patch

from tihulu_jarvis import analysis_export
from tihulu_jarvis.analysis_controller import AnalysisController, Context
from tihulu_jarvis.manuscript_preview import MAX_SOURCE_BYTES, make_table_preview
from tihulu_jarvis.temperature_engine import MAX_BYTES, MAX_ROWS
from tihulu_jarvis.voice.m1 import Hold

DATA = b"time_s,temperature_c\r\n0,-0.0\r\n1,21.000000000000004\r\n2.5,-4.75\r\n"
TABLE = (
    r"\begin{tabular}{rr}", r"Time (s) & Temperature ($^\circ$C) \\",
    r"0.0 & -0.0 \\", r"1.0 & 21.000000000000004 \\", r"2.5 & -4.75 \\",
    r"\end{tabular}",
)


class ManuscriptPreviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name).resolve() / "measurement.csv"
        self.grants = {("selected_csv_analysis", str(self.path))}
        self.controller = AnalysisController(lambda ctx, action, target: (action, target) in self.grants)
        self.controller.activate(Context("session", "private", 1, "LOCAL_ONLY"))
        self.evidence = self.controller.paper_evidence(self.analyze(DATA))

    def analyze(self, data):
        self.path.write_bytes(data)
        root = self.controller.analyze_selected(str(self.path))
        self.grants.add(("artifact_read", root))
        return root

    def test_exact_unicode_insertion_bytes_digests_and_diff(self):
        prefix = "Giriş\r\n📐e\u0301"
        source = prefix + " sonuç"
        result = make_table_preview(self.evidence, source, len(prefix), 7)
        expected = (prefix + "\r\n" + "\r\n".join(TABLE) + "\r\n sonuç").encode("utf-8")
        self.assertEqual(result.replacement_bytes, expected)
        self.assertEqual(result.base_sha256, hashlib.sha256(source.encode("utf-8")).hexdigest())
        self.assertEqual(result.after_sha256, hashlib.sha256(expected).hexdigest())
        self.assertEqual((result.offset, result.revision, result.row_count), (len(prefix), 7, 3))
        self.assertIsNone(result.direct_parent_id)
        self.assertIsNone(result.direct_parent_task_id)
        self.assertEqual(result.diff, "\n".join((
            "--- manuscript", "+++ proposed manuscript", "@@ -2,1 +2,8 @@",
            "-📐e\u0301 sonuç", "\\ No newline at end of file", "+📐e\u0301",
            *("+" + line for line in TABLE), "+ sonuç", "\\ No newline at end of file", "",
        )))
        self.assertEqual(result, make_table_preview(self.evidence, source, len(prefix), 7))
        self.assertFalse(hasattr(result, "apply"))
        with self.assertRaises(FrozenInstanceError):
            result.replacement_bytes = b"changed"

    def test_display_breaks_cannot_start_an_apparent_equation_deletion(self):
        for separator, displayed in (
            ("\u2029", "<U+2029>"),
            ("<U+2029>", "<U+003C>U+2029>"),
            ("<\u2029", "<<U+2029>"),
            ("\v\f\x1c\x1d\x1e\x85\u2028",
             "<U+000B><U+000C><U+001C><U+001D><U+001E><U+0085><U+2028>"),
        ):
            with self.subTest(separator=repr(separator)):
                source = f"Result{separator}-E=mc²"
                result = make_table_preview(self.evidence, source, len(source), 0)
                expected = "\n".join((source, *TABLE)).encode("utf-8")
                self.assertEqual(result.replacement_bytes, expected)
                self.assertEqual(result.base_sha256, hashlib.sha256(source.encode("utf-8")).hexdigest())
                self.assertEqual(result.after_sha256, hashlib.sha256(expected).hexdigest())
                equation = f"Result{displayed}-E=mc²"
                self.assertEqual(result.diff.splitlines(), [
                    "--- manuscript", "+++ proposed manuscript", f"@@ -1,1 +1,{1 + len(TABLE)} @@",
                    "-" + equation, r"\ No newline at end of file", "+" + equation,
                    *("+" + row for row in TABLE), r"\ No newline at end of file",
                ])

    def test_older_recolored_view_keeps_its_original_producer_after_new_analysis(self):
        original = self.evidence.original
        self.grants.add(("artifact_recolor", original.id))
        middle = self.controller.recolor(original.id, color="green")
        self.grants.update({("artifact_read", middle), ("artifact_recolor", middle)})
        selected_id = self.controller.recolor(middle, color="purple")
        self.grants.add(("artifact_read", selected_id))
        latest = self.analyze(b"time_s,temperature_c\n0,99\n")
        self.grants.remove(("artifact_read", latest))
        self.path.unlink()

        evidence = self.controller.paper_evidence(selected_id)
        result = make_table_preview(evidence, "", 0, 0)
        self.assertEqual((result.original_id, result.original_task_id), (original.id, original.task_id))
        self.assertEqual((result.selected_id, result.selected_task_id), (selected_id, evidence.selected.task_id))
        self.assertEqual((result.direct_parent_id, result.direct_parent_task_id),
                         (middle, self.controller.get(middle).task_id))
        self.assertEqual(result.lineage, (original.id, middle, selected_id))
        self.assertEqual(result.input_sha256, hashlib.sha256(DATA).hexdigest())
        self.assertEqual(result.data_sha256, hashlib.sha256(evidence.data_csv).hexdigest())
        self.assertEqual(result.selected_svg_sha256, hashlib.sha256(evidence.selected.svg).hexdigest())
        self.assertNotEqual(result.selected_svg_sha256, original.svg_sha256)
        self.assertEqual(result.replacement_bytes, "\n".join(TABLE).encode())

    def test_equal_output_producers_cannot_supply_each_others_measurement(self):
        first = self.evidence
        second = self.controller.paper_evidence(self.analyze(DATA))
        a, b = (make_table_preview(view, "draft", 5, 1) for view in (first, second))
        self.assertEqual(first.data_csv, second.data_csv)
        self.assertEqual(first.selected.svg, second.selected.svg)
        self.assertEqual(a.replacement_bytes, b.replacement_bytes)
        self.assertEqual(a.after_sha256, b.after_sha256)
        self.assertNotEqual(a.original_id, b.original_id)
        self.assertNotEqual(a.original_task_id, b.original_task_id)
        self.assertIsNot(first.measurement_output, second.measurement_output)
        with self.assertRaisesRegex(Hold, "^manuscript_review_evidence_again$"):
            make_table_preview(replace(first, data_csv=second.data_csv), "draft", 5, 1)
        for label, wrong in (
            ("another output", second.measurement_output),
            ("wrong original", replace(first.measurement_output, original_id=b.original_id)),
            ("wrong job", replace(first.measurement_output, original_task_id=b.original_task_id)),
        ):
            root = replace(first.original, measurement_output=wrong)
            mixed = replace(first, selected=root, original=root, data_csv=wrong.data_csv)
            with self.subTest(label), patch.dict(self.controller._artifacts, {a.original_id: root}):
                with self.assertRaisesRegex(Hold, "^analysis_invalid_lineage$"):
                    self.controller.paper_evidence(a.original_id)
                with self.assertRaisesRegex(Hold, "^manuscript_review_evidence_again$"):
                    make_table_preview(mixed, "draft", 5, 1)

    def test_writer_uses_exact_published_cells_including_float_spelling(self):
        # A writer using floats from series.points would silently change both cells.
        published = b"time_s,temperature_c\n-0.00,1.000E-06\n"
        with patch.object(analysis_export, "normalized_csv", return_value=published) as normalize:
            root = self.analyze(b"time_s,temperature_c\n-0,1e-6\n")
            self.grants.add(("artifact_recolor", root))
            view = self.controller.recolor(root, color="green")
            self.grants.add(("artifact_read", view))
            evidence = self.controller.paper_evidence(view)
            self.assertIs(analysis_export.encode(evidence.selected, "data"), published)
            preview = make_table_preview(evidence, "", 0, 0)
            normalize.assert_called_once()
        self.assertEqual(preview.replacement_bytes.decode().splitlines()[2:-1],
                         [r"-0.00 & 1.000E-06 \\"])

    def test_writer_rejects_markup_even_in_a_digest_matching_publication(self):
        with patch.object(analysis_export, "normalized_csv",
                          return_value=b"time_s,temperature_c\n0,\\input{outside}\n"):
            evidence = self.controller.paper_evidence(self.analyze(b"time_s,temperature_c\n0,3\n"))
        with self.assertRaisesRegex(Hold, "^manuscript_review_evidence_again$"):
            make_table_preview(evidence, "", 0, 0)

    def test_digest_matching_numbers_must_still_match_the_observation(self):
        for row in (b"-0.0,99.0\n", b"0.0,20.0\n"):
            with self.subTest(row=row), patch.object(
                    analysis_export, "normalized_csv", return_value=b"time_s,temperature_c\n" + row):
                evidence = self.controller.paper_evidence(self.analyze(b"time_s,temperature_c\n-0,20\n"))
                with self.assertRaisesRegex(Hold, "^manuscript_review_evidence_again$"):
                    make_table_preview(evidence, "", 0, 0)

    def test_line_boundaries_and_final_newline(self):
        for source, offset, eol, left, right in (
            ("", 0, "\n", "", ""),
            ("fin", 3, "\n", "fin\n", ""),
            ("fin", 0, "\n", "", "\nfin"),
            ("\n\n", 0, "\n", "", "\n\n\n"),
            ("a\r\nb", 3, "\r\n", "a\r\n", "\r\nb"),
            ("a\nb\r\nc", 3, "\r\n", "a\nb\r\n", "\r\nc"),
            ("a\r\n\nb", 2, "\r\n", "a\r\n", "\r\n\nb"),
            ("a\r\n", 3, "\r\n", "a\r\n", "\r\n"),
            ("a\rb\r", 4, "\r", "a\rb\r", "\r"),
        ):
            with self.subTest(source=source, offset=offset):
                result = make_table_preview(self.evidence, source, offset, 0)
                self.assertEqual(result.replacement_bytes, (left + eol.join(TABLE) + right).encode())

    def test_repeated_lines_at_source_limit_show_only_the_actual_hunk(self):
        source = "%\n" * (MAX_SOURCE_BYTES // 2)
        offset = len(source) - 4
        result = make_table_preview(self.evidence, source, offset, 2)
        preceding = offset // 2
        self.assertIn(f"@@ -{preceding},0 +{preceding + 1},{len(TABLE)} @@", result.diff)
        self.assertLess(len(result.diff), 512)
        self.assertEqual(result.replacement_bytes,
                         (source[:offset] + "\n".join(TABLE) + "\n" + source[offset:]).encode())

    def test_size_cursor_revision_and_encoding_holds(self):
        for source, offset, revision, reason in (
            ("x" * (MAX_SOURCE_BYTES + 1), 0, 0, str(MAX_SOURCE_BYTES)),
            ("🌡" * (MAX_SOURCE_BYTES // 4 + 1), 0, 0, str(MAX_SOURCE_BYTES)),
            ("\ud800", 0, 0, "utf8_text"), ("\x00", 0, 0, "utf8_text"),
            ("α", len("α".encode()), 0, "cursor"), ("x", -1, 0, "cursor"),
            ("x", True, 0, "cursor"), ("", 0, -1, "revision"), ("", 0, False, "revision"),
        ):
            with self.subTest(length=len(source), offset=offset, revision=revision):
                with self.assertRaisesRegex(Hold, reason):
                    make_table_preview(self.evidence, source, offset, revision)

    def test_all_rows_survive_even_when_normalized_csv_is_larger_than_input_limit(self):
        start, temperature = 100000000000, 99999999999
        data = b"time_s,temperature_c\n" + b"".join(
            f"{start + i},{temperature}\n".encode() for i in range(MAX_ROWS))
        evidence = self.controller.paper_evidence(self.analyze(data))
        self.assertLessEqual(len(data), MAX_BYTES)
        self.assertGreater(len(evidence.data_csv), MAX_BYTES)
        result = make_table_preview(evidence, "", 0, 0)
        self.assertEqual(result.row_count, MAX_ROWS)
        self.assertEqual(result.replacement_bytes.decode().splitlines()[2:-1],
                         [fr"{start + i}.0 & {temperature}.0 \\" for i in range(MAX_ROWS)])

    def test_changed_export_cannot_supply_other_numbers_or_markup(self):
        changed = replace(self.evidence, data_csv=self.evidence.data_csv.replace(b"-4.75", b"42"))
        with self.assertRaisesRegex(Hold, "review_evidence_again"):
            make_table_preview(changed, "", 0, 0)
        for data in (changed.data_csv, self.evidence.data_csv.replace(b"-0.0", b"0.0"),
                     b"time_s,temperature_c\n0,\\input{outside}\n"):
            changed = replace(self.evidence, data_csv=data, data_sha256=hashlib.sha256(data).hexdigest())
            with self.assertRaises(Hold):
                make_table_preview(changed, "", 0, 0)
