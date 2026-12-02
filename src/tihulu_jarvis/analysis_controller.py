# SPDX-License-Identifier: AGPL-3.0-only
"""Local-only, in-memory R1 controller. Not a model-facing filesystem API.

A trusted UI owns context and the live authorization callback. Workers may
compute on a selected snapshot, but only the active task may publish. The UI
must obtain results through get() again when displaying a queued event.
"""
from contextlib import contextmanager
from dataclasses import dataclass
from threading import RLock
from uuid import uuid4
from weakref import ReferenceType, WeakSet, ref
import hashlib
import json

from .files import Entry, Folder, check_reviewed_entry, read_reviewed_bytes
from .fits_image import inspect_image
from .orbit_engine import OrbitSolution, integrate_orbits
from .orbit_model import OrbitReview, parse_model
from .selected_csv import read_selected_csv
from .temperature_engine import (
    COLORS, TemperatureSeries, analyze_temperature, render_svg,
)
from .voice.m1 import Hold

MAX_ARTIFACTS = 16
ENGINE_VERSION = "temperature-series/1"
LANGUAGES = ("en", "tr", "de")


@dataclass(frozen=True)
class Context:
    session_id: str
    profile_id: str
    profile_version: int
    mode: str

    def checked(self):
        for value in (self.session_id, self.profile_id, self.mode):
            if not isinstance(value, str) or not value or len(value) > 128:
                raise Hold("invalid_analysis_context")
        if type(self.profile_version) is not int or self.profile_version < 1:
            raise Hold("invalid_analysis_context")
        return self


@dataclass(frozen=True, slots=True, repr=False)
class MeasurementOutput:
    """Normalized bytes of one original analysis, shared only by its views."""
    original_id: str
    original_task_id: str
    data_csv: bytes
    data_sha256: str
    series: TemperatureSeries

    def matches(self, artifact):
        if self is not artifact.measurement_output or self.series is not artifact.series:
            return False
        # A recolor keeps the producer's exact series object. The root must
        # additionally be the artifact and job that published these bytes.
        return artifact.parent_id is not None or (
            self.original_id == artifact.id and self.original_task_id == artifact.task_id)


@dataclass(frozen=True)
class Artifact:
    id: str
    task_id: str
    parent_id: str | None
    engine: str
    series: TemperatureSeries
    color: str
    svg: bytes
    svg_sha256: str
    language: str
    summary: str
    measurement_output: MeasurementOutput | None = None


@dataclass(frozen=True, eq=False, repr=False)
class FitsSelection:
    """Local grant target. Even an identical new review needs its own approval."""
    folder: Folder
    entry: Entry
    expected_sha256: str
    extension: tuple[str, int]

    def __post_init__(self):
        if (not isinstance(self.folder, Folder) or not isinstance(self.entry, Entry)
                or type(self.folder.entries) is not tuple or self.entry not in self.folder.entries
                or self.entry.directory):
            raise Hold("file_selection_changed")
        for identity, length in ((self.folder.identity, 2), (self.entry.identity, 6)):
            if (type(identity) is not tuple or len(identity) != length
                    or any(type(value) is not int for value in identity)):
                raise Hold("file_selection_changed")
        if (type(self.expected_sha256) is not str or len(self.expected_sha256) != 64
                or any(c not in "0123456789abcdef" for c in self.expected_sha256)):
            raise Hold("fits_source_changed")
        if (type(self.extension) is not tuple or len(self.extension) != 2
                or type(self.extension[0]) is not str or not self.extension[0].strip()
                or type(self.extension[1]) is not int):
            raise Hold("fits_invalid_extension")


@dataclass(frozen=True, repr=False)
class FitsArtifact:
    id: str
    task_id: str
    receipt_json: bytes


@dataclass(frozen=True, repr=False)
class OrbitArtifact:
    id: str
    task_id: str
    solution: OrbitSolution


@dataclass(frozen=True, repr=False)
class PaperEvidence:
    """Local source material. Continued display requires read grants for lineage, root first."""
    original: Artifact
    selected: Artifact
    data_csv: bytes
    data_sha256: str
    lineage: tuple[str, ...]
    direct_parent: Artifact | None = None

    @property
    def measurement_output(self):
        return self.selected.measurement_output


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class _Job:
    id: str
    context: Context
    generation: int
    action: str
    target: str | FitsSelection | OrbitReview
    color: str | None
    language: str | None
    expected_identity: tuple | None
    expected_sha256: str | None
    parent: ReferenceType | None


@dataclass(slots=True, eq=False, repr=False)
class _JobObservation:
    _claimed: bool = False
    _published_id: str | None = None

    @property
    def claimed(self):
        return self._claimed

    def check_id(self, ident):
        if not self.claimed or type(ident) is not str or ident != self._published_id:
            raise Hold("analysis_invalid_lineage")


@dataclass(slots=True, eq=False, repr=False)
class _ObservedJob:
    job: _Job
    observation: _JobObservation
    publication: ReferenceType | None = None


def _summary(series, language):
    values = dict(n=series.count, mean=format(series.mean_c, ".6g"),
                  lo=format(series.minimum_c, ".6g"),
                  hi=format(series.maximum_c, ".6g"))
    templates = {
        "en": "{n} measurements. Mean {mean} degrees Celsius, minimum {lo}, maximum {hi}.",
        "tr": "{n} ölçüm. Ortalama {mean} santigrat derece, en düşük {lo}, en yüksek {hi}.",
        "de": "{n} Messwerte. Mittelwert {mean} Grad Celsius, Minimum {lo}, Maximum {hi}.",
    }
    return templates[language].format(**values)


class AnalysisController:
    """One active computation per controller, with bounded session artifacts.

    authorize(context, action, target) must return literal True for an active,
    scoped grant. It is called under the controller lock: it must be fast,
    nonblocking, and must not reenter the controller. It must not consult an
    LLM or expose private paths. This class is not an OS sandbox.
    """

    def __init__(self, authorize):
        if not callable(authorize):
            raise Hold("analysis_authorizer_required")
        self._authorize = authorize
        self._lock = RLock()
        self._context = None
        self._generation = 0
        # Revoking publication drops _active immediately. A worker that has
        # already started keeps its slot until it leaves run_job.
        self._active = None
        self._running_job = None
        self._observed = None
        self._artifacts = {}
        self._reserved_reviews = WeakSet()

    def activate(self, context):
        """Trusted UI only. Invalidate prior jobs/results. The UI owns grant revocation."""
        if not isinstance(context, Context):
            raise Hold("invalid_analysis_context")
        context.checked()
        with self._lock:
            self._invalidate()
            self._context = context

    def _invalidate(self):
        self._generation += 1
        self._active = None
        self._artifacts.clear()
        self._context = None

    def hard_stop(self):
        with self._lock:
            self._invalidate()

    def cancel(self):
        """Cancel only this controller's current job, preserving prior results."""
        with self._lock:
            was_busy = self.busy
            self._active = None
            return was_busy

    def discard_job(self, job):
        """Stop just this job. Return True if its worker still needs to drain."""
        with self._lock:
            if self._active is job:
                self._active = None
            return job is not None and self._running_job is job

    def _observed_job(self, job):
        if self._observed is not None and self._observed.job is job:
            return self._observed

    @contextmanager
    def observe_reserved_job(self, job):
        """Bind a display check before dispatch. The observation grants no read access."""
        with self._lock:
            if (job is None or self._active is not job or self._running_job is not None
                    or self._observed_job(job) is not None):
                raise Hold("analysis_cancelled")
            observed = _ObservedJob(job, _JobObservation())
            self._observed = observed
        try:
            yield observed.observation
        finally:
            with self._lock:
                observed.observation._published_id = None
                if self._observed is observed:
                    self._observed = None

    def check_publication(self, job, artifact):
        """Verify the object obtained by a separate authorized read before display."""
        with self._lock:
            observed = self._observed_job(job)
            if (observed is None or observed.publication is None or self._running_job is job
                    or artifact is None or artifact is not observed.publication()
                    or artifact is not self._artifacts.get(artifact.id)):
                raise Hold("analysis_invalid_lineage")
            self._allow_job(job)
            self._allow("artifact_read", artifact.id)

    @property
    def busy(self):
        with self._lock:
            return self._active is not None or self._running_job is not None

    def _require_mode(self):
        if self._context is None or self._context.mode != "LOCAL_ONLY":
            raise Hold("analysis_mode_denied")

    def _allow(self, action, target):
        self._require_mode()
        try:
            allowed = self._authorize(self._context, action, target)
        except Exception:
            raise Hold("analysis_not_authorized") from None
        if allowed is not True:
            raise Hold("analysis_not_authorized")

    @contextmanager
    def _job_scope(self, action, target, color, language, identity=None, digest=None):
        if action == "selected_fits_analysis":
            if type(target) is not FitsSelection:
                raise Hold("file_selection_changed")
        elif action in ("reserve_orbit", "run_orbit"):
            if type(target) is not OrbitReview:
                raise Hold("file_selection_changed")
        else:
            if not isinstance(target, str):
                reason = "csv_invalid_selection" if action == "selected_csv_analysis" else "analysis_artifact_not_found"
                raise Hold(reason)
            if not isinstance(color, str) or color not in COLORS:
                raise Hold("chart_invalid_color")
            if not isinstance(language, str) or language not in LANGUAGES:
                raise Hold("analysis_invalid_language")
        with self._lock:
            self._allow(action, target)
            if self.busy:
                raise Hold("analysis_busy")
            if len(self._artifacts) >= MAX_ARTIFACTS:
                raise Hold("analysis_artifact_limit")
            if identity is not None and (
                    type(identity) is not tuple or len(identity) != 6
                    or any(type(value) is not int for value in identity)):
                raise Hold("csv_selection_changed")
            if digest is not None and (
                    type(digest) is not str or len(digest) != 64
                    or any(c not in "0123456789abcdef" for c in digest)):
                raise Hold("csv_selection_changed")
            parent = None
            if action == "artifact_recolor":
                original = self.get(target)
                if not isinstance(original, Artifact):
                    raise Hold("analysis_unsupported_artifact")
                parent = ref(original)
            if action in ("selected_fits_analysis", "reserve_orbit", "run_orbit"):
                if target in self._reserved_reviews:
                    raise Hold("fits_selection_already_reserved" if action == "selected_fits_analysis"
                               else "orbit_review_already_reserved")
                self._reserved_reviews.add(target)
            job = _Job(uuid4().hex, self._context, self._generation,
                       action, target, color, language, identity, digest, parent)
            self._active = job
        try:
            yield job
        finally:
            self.discard_job(job)

    def _check(self, job):
        with self._lock:
            if (self._active is not job
                    or self._generation != job.generation
                    or self._context != job.context):
                raise Hold("analysis_cancelled")
            self._allow_job(job)
        return False

    def _allow_job(self, job):
        self._allow(job.action, job.target)
        if job.action == "artifact_recolor":
            self._allow("artifact_read", job.target)

    def _publish(self, job, series, parent):
        from .analysis_export import normalized_csv

        check = lambda: self._check(job)
        svg = render_svg(series, color=job.color, cancelled=check)
        ident = uuid4().hex
        if parent is None:
            data = normalized_csv(series)
            output = MeasurementOutput(ident, job.id, data, hashlib.sha256(data).hexdigest(), series)
        else:
            output = parent.measurement_output
            if not isinstance(output, MeasurementOutput) or not output.matches(parent):
                raise Hold("analysis_invalid_lineage")
        result = Artifact(ident, job.id, parent.id if parent else None, ENGINE_VERSION,
                          series, job.color, svg, hashlib.sha256(svg).hexdigest(),
                          job.language, _summary(series, job.language), output)
        return self._commit_result(job, result)

    def _commit_result(self, job, result):
        if job.action == "run_orbit":
            check_reviewed_entry(job.target.folder, job.target.entry, checkpoint=lambda: self._check(job))
        with self._lock:
            self._check(job)
            # The commit and invalidation are ordered by the same lock.
            self._artifacts[result.id] = result
            observed = self._observed_job(job)
            if observed is not None:
                observed.publication = ref(result)
                observed.observation._published_id = result.id
            return result.id

    def selected_fits_job(self, selection):
        """Reserve one confirmed selection. Authorization must check live folder and file scope."""
        return self._job_scope("selected_fits_analysis", selection, None, None)

    def selected_orbit_job(self, review):
        return self._job_scope("run_orbit", review, None, None)

    @staticmethod
    def _orbit_bytes(review, check):
        data = read_reviewed_bytes(review.folder, review.entry, checkpoint=check)
        if hashlib.sha256(data).hexdigest() != review.model.source_sha256 or parse_model(data) != review.model:
            raise Hold("orbit_model_changed")
        check_reviewed_entry(review.folder, review.entry, checkpoint=check)
        return data

    def reserve_orbit(self, review, *, checkpoint):
        """Verify and release one slot. This approval never authorizes later execution."""
        if type(review) is not OrbitReview:
            raise Hold("file_selection_changed")

        def check():
            checkpoint()
            if review.row_changed.is_set():
                raise Hold("file_selection_changed")
            with self._lock:
                self._allow("reserve_orbit", review)

        check()
        with self._lock:
            if review in self._reserved_reviews:
                raise Hold("orbit_review_already_reserved")
        self._orbit_bytes(review, check)
        with self._job_scope("reserve_orbit", review, None, None) as job:
            check()
            self._check(job)
            return job.id

    def selected_job(self, path, *, color="blue", language="en", expected_identity=None,
                     expected_sha256=None):
        """Reserve a reviewed input before dispatch; a path alone cannot pin queued work."""
        if expected_identity is None and expected_sha256 is None:
            raise Hold("csv_invalid_selection")
        return self._job_scope("selected_csv_analysis", path, color, language,
                               expected_identity, expected_sha256)

    def recolor_job(self, artifact_id, *, color, language="en"):
        return self._job_scope("artifact_recolor", artifact_id, color, language)

    def run_job(self, job):
        """Claim this owner's exact reservation once, then recheck its live grants."""
        with self._lock:
            if self._active is None or self._active is not job or self._running_job is not None:
                raise Hold("analysis_cancelled")
            self._running_job = job
            observed = self._observed_job(job)
            if observed is not None:
                observed.observation._claimed = True
        try:
            check = lambda: self._check(job)
            check()
            if job.action == "reserve_orbit":
                raise Hold("orbit_reservation_only")
            if job.action == "run_orbit":
                review = job.target
                data = self._orbit_bytes(review, check)
                solution = integrate_orbits(data, review.model.source_sha256, review.settings, checkpoint=check)
                if solution.model != review.model or solution.settings != review.settings:
                    raise Hold("analysis_invalid_lineage")
                return self._commit_result(job, OrbitArtifact(uuid4().hex, job.id, solution))
            if job.action == "selected_fits_analysis":
                selection = job.target
                data = read_reviewed_bytes(selection.folder, selection.entry, checkpoint=check)
                check()
                receipt = inspect_image(data, selection.expected_sha256, selection.extension)
                name, version = selection.extension
                if (receipt.get("source_sha256") != selection.expected_sha256
                        or receipt.get("extname") != name or type(receipt.get("extver")) is not int
                        or receipt["extver"] != version):
                    raise Hold("analysis_invalid_lineage")
                encoded = json.dumps(receipt, sort_keys=True, allow_nan=False).encode("utf-8")
                check_reviewed_entry(selection.folder, selection.entry, checkpoint=check)
                return self._commit_result(job, FitsArtifact(uuid4().hex, job.id, encoded))
            if job.parent is not None:
                parent = self.get(job.target)
                if parent is not job.parent():
                    raise Hold("analysis_invalid_lineage")
                return self._publish(job, parent.series, parent)

            def authorized():
                check()
                return True
            data = read_selected_csv(job.target, authorized=authorized, cancelled=check,
                                     expected_identity=job.expected_identity).data
            if job.expected_sha256 is not None and hashlib.sha256(data).hexdigest() != job.expected_sha256:
                raise Hold("csv_selection_changed")
            series = analyze_temperature(data, cancelled=check)
            return self._publish(job, series, None)
        finally:
            with self._lock:
                self._active = None
                self._running_job = None

    def analyze_selected(self, path, *, color="blue", language="en", expected_identity=None,
                         expected_sha256=None):
        """Synchronous callers may still select at the actual open, without a queue gap."""
        with self._job_scope("selected_csv_analysis", path, color, language, expected_identity,
                             expected_sha256) as job:
            return self.run_job(job)

    def get(self, artifact_id):
        """Trusted local UI only. Never pass the returned object to a model."""
        if not isinstance(artifact_id, str):
            raise Hold("analysis_artifact_not_found")
        with self._lock:
            self._allow("artifact_read", artifact_id)
            result = self._artifacts.get(artifact_id)
            if result is None:
                raise Hold("analysis_artifact_not_found")
            return result

    def paper_evidence(self, selected_id: str) -> PaperEvidence:
        """Prepare local export bytes for one explicitly selected view."""
        from .analysis_export import encode

        with self._lock:
            chain = {}
            task_ids = set()
            artifact_id = selected_id
            while True:
                artifact = self.get(artifact_id)
                if (not isinstance(artifact, Artifact) or artifact.id != artifact_id
                        or artifact_id in chain or artifact.engine != ENGINE_VERSION
                        or not isinstance(artifact.task_id, str) or not artifact.task_id
                        or artifact.task_id in task_ids):
                    raise Hold("analysis_invalid_lineage")
                # Recolors share the original in-memory series. Independent
                # analyses can have identical points, source digests and SVGs.
                if chain and (artifact.series is not chain[selected_id].series
                              or artifact.measurement_output is not chain[selected_id].measurement_output):
                    raise Hold("analysis_invalid_lineage")
                chain[artifact_id] = artifact
                task_ids.add(artifact.task_id)
                if artifact.parent_id is None:
                    break
                artifact_id = artifact.parent_id

            original = artifact
            selected = chain[selected_id]
            output = selected.measurement_output
            if not isinstance(output, MeasurementOutput) or not output.matches(original):
                raise Hold("analysis_invalid_lineage")
            data_csv = encode(selected, "data")
            if original is not selected:
                encode(original, "svg")
            lineage = tuple(reversed(chain))
            # A live grant can expire while the in-memory exports are encoded.
            for artifact_id in lineage:
                self._allow("artifact_read", artifact_id)
            return PaperEvidence(original, selected, data_csv, output.data_sha256, lineage,
                                 chain.get(selected.parent_id))

    def recolor(self, artifact_id, *, color, language="en"):
        """Derive a new artifact from an explicitly authorized local parent."""
        with self.recolor_job(artifact_id, color=color, language=language) as job:
            return self.run_job(job)
