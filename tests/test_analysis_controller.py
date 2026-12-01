# SPDX-License-Identifier: AGPL-3.0-only
import hashlib
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError, replace
from pathlib import Path
from threading import Event, Thread
from unittest.mock import patch

from tihulu_jarvis import analysis_controller as ac
from tihulu_jarvis import analysis_export
from tihulu_jarvis.voice.m1 import Hold

DATA = b"time_s,temperature_c\n0,20\n10,22\n20,24\n30,26\n40,28\n"
DATA_SHA256 = hashlib.sha256(DATA).hexdigest()


class AnalysisControllerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = str(Path(self.tmp.name).resolve() / "fixture.csv")
        Path(self.path).write_bytes(DATA)
        self.context = ac.Context("session-a", "private-assistant", 1, "LOCAL_ONLY")
        self.grants = {("selected_csv_analysis", self.path)}
        self.controller = ac.AnalysisController(
            lambda context, action, target:
            context == self.context and (action, target) in self.grants)
        self.controller.activate(self.context)

    def analyze(self, **kw):
        ident = self.controller.analyze_selected(self.path, **kw)
        self.grants.add(("artifact_read", ident))
        return ident

    def recolor(self, ident, color):
        self.grants.add(("artifact_recolor", ident))
        child = self.controller.recolor(ident, color=color)
        self.grants.add(("artifact_read", child))
        return child

    def test_exact_artifact_and_summary(self):
        ident = self.analyze()
        result = self.controller.get(ident)
        self.assertEqual(result.series.mean_c, 24)
        self.assertEqual(result.series.count, 5)
        self.assertEqual(result.series.input_sha256, hashlib.sha256(DATA).hexdigest())
        self.assertEqual(result.svg_sha256, hashlib.sha256(result.svg).hexdigest())
        self.assertIn("Mean 24 degrees Celsius", result.summary)
        self.assertNotIn(self.path, repr(result))
        self.assertIsNone(result.parent_id)
        self.assertEqual(Path(self.path).read_bytes(), DATA)

    def test_followups_use_snapshot_not_original_file(self):
        ident = self.analyze()
        root = self.controller.get(ident)
        Path(self.path).unlink()
        for color, lang, word in (("green", "tr", "Ortalama 24"),
                                  ("orange", "de", "Mittelwert 24"),
                                  ("blue", "en", "Mean 24")):
            self.grants.add(("artifact_recolor", ident))
            new = self.controller.recolor(ident, color=color, language=lang)
            self.grants.add(("artifact_read", new))
            result = self.controller.get(new)
            self.assertEqual(result.parent_id, ident)
            self.assertIs(result.series, root.series)
            self.assertIn(word, result.summary)
            self.assertEqual(result.color, color)
            ident = new

    def test_selected_view_exports_original_series_after_another_result_completes(self):
        original = self.analyze()
        self.grants.add(("artifact_recolor", original))
        selected = self.controller.recolor(original, color="green")
        self.grants.add(("artifact_read", selected))
        selected_svg = self.controller.get(selected).svg
        self.assertNotEqual(selected_svg, self.controller.get(original).svg)

        # The same selected path now supplies different data for the next run.
        Path(self.path).write_bytes(b"time_s,temperature_c\n0,90\n5,95\n")
        latest = self.analyze()
        Path(self.path).unlink()
        with patch.object(ac, "analyze_temperature") as compute:
            view = self.controller.get(selected)
            self.assertEqual(view.id, selected)
            self.assertEqual(view.parent_id, original)
            self.assertEqual(view.series.input_sha256, hashlib.sha256(DATA).hexdigest())
            self.assertEqual(analysis_export.encode(view, "svg"), selected_svg)
            self.assertEqual(analysis_export.encode(view, "data"),
                             b"time_s,temperature_c\n0.0,20.0\n10.0,22.0\n20.0,24.0\n30.0,26.0\n40.0,28.0\n")
            self.assertEqual(analysis_export.encode(self.controller.get(latest), "data"),
                             b"time_s,temperature_c\n0.0,90.0\n5.0,95.0\n")
            self.grants.remove(("artifact_read", selected))
            with self.assertRaisesRegex(Hold, "analysis_not_authorized"):
                self.controller.get(selected)
            compute.assert_not_called()

    def test_review_digest_mismatch_stops_before_computation(self):
        with patch.object(ac, "analyze_temperature") as compute:
            with self.assertRaisesRegex(Hold, "csv_selection_changed"):
                self.analyze(expected_sha256=hashlib.sha256(b"different input").hexdigest())
            compute.assert_not_called()

    def test_held_executor_rechecks_each_grant_and_invalidation_before_work(self):
        root = self.analyze()
        self.grants.add(("artifact_recolor", root))
        with ThreadPoolExecutor(max_workers=1) as pool, \
                patch.object(ac, "read_selected_csv") as read, patch.object(ac, "render_svg") as render, \
                patch.object(self.controller, "_publish") as publish:
            for operation, invalidate, reason in (
                ("analyze", "cancel", "analysis_cancelled"),
                ("analyze", "selected_csv_analysis", "analysis_not_authorized"),
                ("recolor", "artifact_recolor", "analysis_not_authorized"),
                ("recolor", "artifact_read", "analysis_not_authorized"),
                ("recolor", "context reset", "analysis_cancelled"),
            ):
                with self.subTest(operation=operation, invalidate=invalidate), patch.object(
                        self, "grants", self.grants.copy()):
                    if operation == "analyze":
                        scope = self.controller.selected_job(self.path, expected_sha256=DATA_SHA256)
                    else:
                        scope = self.controller.recolor_job(root, color="purple")
                    gate = Event()
                    pool.submit(gate.wait, 5)
                    with scope as job:
                        future = pool.submit(self.controller.run_job, job)
                        try:
                            self.assertTrue(self.controller.busy)
                            if invalidate == "cancel":
                                self.controller.cancel()
                            elif invalidate == "context reset":
                                self.controller.activate(self.context)
                            else:
                                self.grants.remove((invalidate, job.target))
                        finally:
                            gate.set()
                        with self.assertRaisesRegex(Hold, reason):
                            future.result(timeout=3)
                    self.assertFalse(self.controller.busy)
            read.assert_not_called()
            render.assert_not_called()
            publish.assert_not_called()

    def test_duplicate_dispatch_and_replay_cannot_publish_or_clear_another_job(self):
        entered, release = Event(), Event()
        reader = ac.read_selected_csv

        def held(*args, **kwargs):
            entered.set()
            if not release.wait(5):
                raise AssertionError("worker timeout")
            return reader(*args, **kwargs)

        other = ac.AnalysisController(self.controller._authorize)
        other.activate(self.context)
        with other.selected_job(self.path, expected_sha256=DATA_SHA256) as foreign, \
                self.controller.selected_job(self.path, expected_sha256=DATA_SHA256) as job:
            with self.assertRaisesRegex(Hold, "analysis_cancelled"):
                other.run_job(job)
            self.assertFalse(other.discard_job(job))
            self.assertTrue(other.busy)
            with ThreadPoolExecutor(max_workers=1) as pool, patch.object(ac, "read_selected_csv", held):
                future = pool.submit(self.controller.run_job, job)
                try:
                    self.assertTrue(entered.wait(3))
                    with self.assertRaisesRegex(Hold, "analysis_cancelled"):
                        self.controller.run_job(job)
                    self.assertTrue(self.controller.busy)
                finally:
                    release.set()
                ident = future.result(timeout=3)
            self.grants.add(("artifact_read", ident))
            self.assertEqual(self.controller.get(ident).task_id, job.id)
            with self.controller.selected_job(self.path, expected_sha256=DATA_SHA256) as successor:
                with self.assertRaisesRegex(Hold, "analysis_cancelled"):
                    self.controller.run_job(job)
                self.assertFalse(self.controller.discard_job(job))
                self.assertIs(self.controller._active, successor)
            self.assertEqual(tuple(self.controller._artifacts), (ident,))
            ident = other.run_job(foreign)
            self.grants.add(("artifact_read", ident))
            self.assertEqual(other.get(ident).task_id, foreign.id)

    def test_queued_input_requires_a_pin_and_recolor_requires_the_reserved_parent(self):
        with self.assertRaisesRegex(Hold, "csv_invalid_selection"):
            self.controller.selected_job(self.path)
        with self.controller.selected_job(self.path, expected_sha256=DATA_SHA256) as job:
            Path(self.path).write_bytes(DATA.replace(b"20", b"19"))
            with patch.object(ac, "analyze_temperature") as compute:
                with self.assertRaisesRegex(Hold, "csv_selection_changed"):
                    self.controller.run_job(job)
                compute.assert_not_called()
        root = self.analyze()
        middle = self.recolor(root, "green")
        self.grants.add(("artifact_recolor", middle))
        with self.controller.recolor_job(middle, color="purple") as job:
            copy = replace(self.controller.get(middle))
            with patch.dict(self.controller._artifacts, {middle: copy}), patch.object(ac, "render_svg") as render:
                with self.assertRaisesRegex(Hold, "analysis_invalid_lineage"):
                    self.controller.run_job(job)
                render.assert_not_called()
        self.assertFalse(self.controller.busy)

    def test_scoped_publication_requires_the_committed_object_and_expires(self):
        controller = self.controller
        with controller.selected_job(self.path, expected_sha256=DATA_SHA256) as job:
            with controller.observe_reserved_job(job) as observation:
                self.assertFalse(observation.claimed)
                ident = controller.run_job(job)
                self.assertTrue(observation.claimed)
                observation.check_id(ident)
                with self.assertRaisesRegex(Hold, "analysis_not_authorized"):
                    controller.get(ident)
                self.grants.add(("artifact_read", ident))
                artifact = controller.get(ident)
                controller.check_publication(job, artifact)
                copy = replace(artifact)
                with self.assertRaisesRegex(Hold, "analysis_invalid_lineage"):
                    controller.check_publication(job, copy)
                with patch.dict(controller._artifacts, {ident: copy}), \
                        self.assertRaisesRegex(Hold, "analysis_invalid_lineage"):
                    controller.check_publication(job, controller.get(ident))
            with self.assertRaisesRegex(Hold, "analysis_invalid_lineage"):
                observation.check_id(ident)
            with self.assertRaisesRegex(Hold, "analysis_invalid_lineage"):
                controller.check_publication(job, artifact)

    def test_paper_evidence_uses_selected_lineage_and_exact_export_bytes(self):
        root_id = self.analyze()
        middle_id = self.recolor(root_id, "green")
        selected_id = self.recolor(middle_id, "purple")
        original = self.controller.get(root_id)
        selected = self.controller.get(selected_id)
        Path(self.path).write_bytes(DATA.replace(b"\n", b"\r\n"))
        latest = self.controller.get(self.analyze(color="purple"))
        self.assertEqual(latest.svg, selected.svg)
        self.assertNotEqual(latest.series.input_sha256, original.series.input_sha256)
        Path(self.path).unlink()
        lineage = (root_id, middle_id, selected_id)
        self.grants = {("artifact_read", ident) for ident in lineage}

        with patch.object(self.controller, "_authorize", wraps=self.controller._authorize) as authorize:
            evidence = self.controller.paper_evidence(selected_id)
        self.assertEqual({call.args[1:] for call in authorize.call_args_list}, self.grants)
        self.assertEqual(evidence.lineage, lineage)
        self.assertIs(evidence.original, original)
        self.assertIs(evidence.selected, selected)
        self.assertIs(evidence.direct_parent, self.controller.get(middle_id))
        output = evidence.measurement_output
        self.assertEqual((output.original_id, output.original_task_id), (root_id, original.task_id))
        self.assertIs(output, original.measurement_output)
        self.assertIs(output, evidence.direct_parent.measurement_output)
        self.assertIs(output.data_csv, evidence.data_csv)
        with self.assertRaises(FrozenInstanceError):
            output.data_csv = b"changed"
        self.assertEqual(evidence.original.series.input_sha256, hashlib.sha256(DATA).hexdigest())
        expected_csv = (b"time_s,temperature_c\n0.0,20.0\n10.0,22.0\n"
                        b"20.0,24.0\n30.0,26.0\n40.0,28.0\n")
        self.assertEqual(evidence.data_csv, expected_csv)
        self.assertEqual(evidence.data_sha256, hashlib.sha256(expected_csv).hexdigest())
        self.assertEqual(evidence.selected.svg_sha256, hashlib.sha256(selected.svg).hexdigest())
        with self.assertRaises(FrozenInstanceError):
            evidence.lineage = ()

        self.grants = {("artifact_read", root_id)}
        root_only = self.controller.paper_evidence(root_id)
        self.assertEqual(root_only.lineage, (root_id,))
        self.assertIs(root_only.original, root_only.selected)
        self.assertIsNone(root_only.direct_parent)

    def test_paper_evidence_requires_live_read_on_every_link(self):
        root = self.analyze()
        middle = self.recolor(root, "green")
        selected = self.recolor(middle, "orange")
        for label, ident in (("original", root), ("middle", middle), ("selected", selected)):
            with self.subTest(label), patch.object(
                    self, "grants", self.grants - {("artifact_read", ident)}):
                with self.assertRaisesRegex(Hold, "^analysis_not_authorized$"):
                    self.controller.paper_evidence(selected)

        encode = analysis_export.encode

        def revoke_during_export(artifact, kind):
            data = encode(artifact, kind)
            self.grants.discard(("artifact_read", middle))
            return data

        with patch.object(analysis_export, "encode", side_effect=revoke_during_export):
            with self.assertRaisesRegex(Hold, "^analysis_not_authorized$"):
                self.controller.paper_evidence(selected)

    def test_paper_evidence_rejects_broken_lineage_and_corrupt_svg(self):
        root = self.analyze()
        selected = self.recolor(root, "green")
        other = self.analyze()
        parent = self.controller.get(root)
        child = self.controller.get(selected)
        independent = self.controller.get(other)
        self.assertEqual(parent.series, independent.series)
        mixed = replace(child, measurement_output=independent.measurement_output)
        with self.assertRaisesRegex(Hold, "^analysis_invalid_lineage$"):
            analysis_export.encode(mixed, "data")
        artifacts = self.controller._artifacts
        with patch.dict(artifacts):
            del artifacts[root]
            with self.assertRaisesRegex(Hold, "^analysis_artifact_not_found$"):
                self.controller.paper_evidence(selected)
        for label, key, invalid in (
            ("cycle", root, replace(parent, parent_id=selected)),
            ("wrong lookup ID", root, self.controller.get(other)),
            ("unrelated equal series", selected, replace(child, parent_id=other)),
            ("repeated task", selected, replace(child, task_id=parent.task_id)),
            ("different engine", selected, replace(child, engine="other")),
            ("missing measurement", selected, replace(child, measurement_output=None)),
            ("another producer's measurement", selected, mixed),
            ("different measurement object", selected,
             replace(child, measurement_output=replace(parent.measurement_output))),
        ):
            with self.subTest(label), patch.dict(artifacts, {key: invalid}):
                with self.assertRaisesRegex(Hold, "^analysis_invalid_lineage$"):
                    self.controller.paper_evidence(selected)
        for key in (selected, root):
            with self.subTest(corrupt_svg=key), patch.dict(
                    artifacts, {key: replace(artifacts[key], svg=b"changed")}):
                with self.assertRaisesRegex(Hold, "^export_digest_mismatch$"):
                    self.controller.paper_evidence(selected)
        corrupt = replace(parent.measurement_output, data_csv=b"changed")
        with patch.dict(artifacts, {root: replace(parent, measurement_output=corrupt)}):
            with self.assertRaisesRegex(Hold, "^export_digest_mismatch$"):
                self.controller.paper_evidence(root)

    def test_denies_unselected_file_before_io(self):
        with patch.object(ac, "read_selected_csv", side_effect=AssertionError("io")):
            with self.assertRaisesRegex(Hold, "analysis_not_authorized"):
                self.controller.analyze_selected(self.path + ".other")

    def test_other_modes_deny_even_with_grant(self):
        for mode in ("CLOUD_CHAT", "SECURE_HYBRID", "STANDARD_HYBRID", "CUSTOM"):
            self.context = ac.Context("session-a", "private-assistant", 1, mode)
            self.controller.activate(self.context)
            with self.assertRaisesRegex(Hold, "analysis_mode_denied"):
                self.controller.analyze_selected(self.path)

    def test_read_and_recolor_need_separate_grants(self):
        ident = self.controller.analyze_selected(self.path)
        with self.assertRaisesRegex(Hold, "analysis_not_authorized"):
            self.controller.get(ident)
        with self.assertRaisesRegex(Hold, "analysis_not_authorized"):
            self.controller.recolor(ident, color="green")
        self.grants.add(("artifact_recolor", ident))
        with self.assertRaisesRegex(Hold, "analysis_not_authorized"):
            self.controller.recolor(ident, color="green")
        self.assertFalse(self.controller.busy)

    def test_revocation_before_publication(self):
        real_render = ac.render_svg
        def render_then_revoke(*args, **kwargs):
            result = real_render(*args, **kwargs)
            self.grants.clear()
            return result
        with patch.object(ac, "render_svg", side_effect=render_then_revoke):
            with self.assertRaisesRegex(Hold, "analysis_not_authorized"):
                self.controller.analyze_selected(self.path)
        self.assertFalse(self.controller.busy)
        self.grants.add(("selected_csv_analysis", self.path))
        self.assertEqual(self.controller.get(self.analyze()).series.mean_c, 24)

    def test_cancel_before_publication_keeps_previous_result(self):
        ident = self.analyze()
        real_render = ac.render_svg
        def render_then_cancel(*args, **kwargs):
            result = real_render(*args, **kwargs)
            self.controller.cancel()
            return result
        with patch.object(ac, "render_svg", side_effect=render_then_cancel):
            with self.assertRaisesRegex(Hold, "analysis_cancelled"):
                self.controller.analyze_selected(self.path)
        self.assertFalse(self.controller.busy)
        self.assertEqual(self.controller.get(ident).series.count, 5)

    def test_switch_context_invalidates_old_artifacts(self):
        ident = self.analyze()
        self.context = ac.Context("session-b", "private-assistant", 2, "LOCAL_ONLY")
        self.controller.activate(self.context)
        with self.assertRaisesRegex(Hold, "analysis_artifact_not_found"):
            self.controller.get(ident)

    def test_hard_stop_requires_explicit_reactivation(self):
        ident = self.analyze()
        self.controller.hard_stop()
        with self.assertRaisesRegex(Hold, "analysis_mode_denied"):
            self.controller.get(ident)
        self.controller.activate(self.context)
        with self.assertRaisesRegex(Hold, "analysis_artifact_not_found"):
            self.controller.get(ident)

    def test_switch_during_worker_prevents_stale_commit(self):
        entered, release = Event(), Event()
        errors = []
        real_render = ac.render_svg
        def slow_render(*args, **kwargs):
            entered.set()
            if not release.wait(3):
                raise AssertionError("test timeout")
            return real_render(*args, **kwargs)
        def worker():
            try:
                self.controller.analyze_selected(self.path)
            except Exception as error:
                errors.append(str(error))
        with patch.object(ac, "render_svg", side_effect=slow_render):
            thread = Thread(target=worker, daemon=True)
            thread.start()
            try:
                self.assertTrue(entered.wait(3))
                self.controller.activate(self.context)
                with self.assertRaisesRegex(Hold, "analysis_busy"):
                    self.controller.analyze_selected(self.path)
            finally:
                release.set()
                thread.join(3)
            self.assertFalse(thread.is_alive())
        self.assertEqual(errors, ["analysis_cancelled"])
        self.assertFalse(self.controller.busy)

    def test_parent_read_revoked_before_recolor_publication(self):
        ident = self.analyze()
        self.grants.add(("artifact_recolor", ident))
        real_render = ac.render_svg
        def revoke_parent(*args, **kwargs):
            result = real_render(*args, **kwargs)
            self.grants.remove(("artifact_read", ident))
            return result
        with patch.object(ac, "render_svg", side_effect=revoke_parent):
            with self.assertRaisesRegex(Hold, "analysis_not_authorized"):
                self.controller.recolor(ident, color="green")
        self.assertFalse(self.controller.busy)

    def test_bounded_artifacts(self):
        with patch.object(ac, "MAX_ARTIFACTS", 1):
            self.analyze()
            with self.assertRaisesRegex(Hold, "analysis_artifact_limit"):
                self.analyze()

    def test_callback_failure_does_not_leak_diagnostics(self):
        def failure(*args):
            raise RuntimeError("PRIVATE-CANARY")
        controller = ac.AnalysisController(failure)
        controller.activate(self.context)
        with self.assertRaisesRegex(Hold, "^analysis_not_authorized$"):
            controller.analyze_selected(self.path)

    def test_invalid_arguments_and_failed_job_cleanup(self):
        with self.assertRaisesRegex(Hold, "analysis_invalid_language"):
            self.controller.analyze_selected(self.path, language="fr")
        with self.assertRaisesRegex(Hold, "chart_invalid_color"):
            self.controller.analyze_selected(self.path, color="<svg>")
        Path(self.path).write_bytes(b"wrong header\n")
        with self.assertRaisesRegex(Hold, "csv_invalid_header"):
            self.analyze()
        self.assertFalse(self.controller.busy)


if __name__ == "__main__":
    unittest.main()
