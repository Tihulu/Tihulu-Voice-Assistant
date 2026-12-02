# SPDX-License-Identifier: AGPL-3.0-only
"""In-memory source proposals for locally reviewed measurements and simulations."""
import hashlib
import io
import json
import re
from dataclasses import dataclass

from .analysis_controller import FitsArtifact, MeasurementOutput, PaperEvidence
from .analysis_export import encode
from .orbit_record import SavedOrbit
from .temperature_engine import MAX_ROWS, NUMBER
from .voice.m1 import Hold

MAX_SOURCE_BYTES = 256 * 1024
_NEWLINE = re.compile(r"\r\n?|\n")
# The normalized CSV writer emits two unquoted ASCII numbers and LF per row.
_MEASUREMENT_ROW = re.compile(rf"({NUMBER.pattern}),({NUMBER.pattern})\n".encode("ascii"))
# str.splitlines() boundaries other than the manuscript's physical CR/LF.
_DISPLAY_BREAKS = {
    ord(ch): f"<U+{ord(ch):04X}>" for ch in "\v\f\x1c\x1d\x1e\x85\u2028\u2029"
}


@dataclass(frozen=True, slots=True, repr=False)
class SourcePreview:
    """Exact proposed manuscript bytes and their provenance; confers no authority."""
    revision: int
    offset: int
    base_sha256: str
    after_sha256: str
    replacement_bytes: bytes
    diff: str


@dataclass(frozen=True, slots=True, repr=False)
class TablePreview(SourcePreview):
    original_id: str
    original_task_id: str
    selected_id: str
    selected_task_id: str
    direct_parent_id: str | None
    direct_parent_task_id: str | None
    lineage: tuple[str, ...]
    input_sha256: str
    data_sha256: str
    selected_svg_sha256: str
    row_count: int


def _measurement_table(evidence):
    if not isinstance(evidence, PaperEvidence):
        raise Hold("manuscript_select_verified_temperature_result")
    original, selected, parent = evidence.original, evidence.selected, evidence.direct_parent
    output = evidence.measurement_output
    if (not isinstance(output, MeasurementOutput) or not output.matches(original)
            or original.parent_id is not None or selected.series is not original.series
            or evidence.data_sha256 != output.data_sha256
            or evidence.lineage[:1] != (original.id,) or evidence.lineage[-1:] != (selected.id,)):
        raise Hold("manuscript_review_evidence_again")
    if parent is None:
        if selected is not original or len(evidence.lineage) != 1:
            raise Hold("manuscript_review_evidence_again")
    elif (parent.id != selected.parent_id or evidence.lineage[-2:-1] != (parent.id,)
          or parent.measurement_output is not output):
        raise Hold("manuscript_review_evidence_again")

    # encode checks the stored digests and export bound. The cells below come
    # from that very output, without formatting the series a second time.
    if original is not selected:
        encode(original, "svg")
    data = encode(selected, "data")
    if data is not evidence.data_csv:
        raise Hold("manuscript_review_evidence_again")
    rows = io.BytesIO(data)
    if rows.readline() != b"time_s,temperature_c\n":
        raise Hold("manuscript_review_evidence_again")
    lines = [r"\begin{tabular}{rr}", r"Time (s) & Temperature ($^\circ$C) \\"]
    row_count = 0
    expected_points = original.series.points
    for row_count, row in enumerate(rows, start=1):
        cells = _MEASUREMENT_ROW.fullmatch(row)
        if row_count > MAX_ROWS or row_count > len(expected_points) or cells is None:
            raise Hold("manuscript_review_evidence_again")
        time, temperature = (cell.decode("ascii") for cell in cells.groups())
        # A matching digest alone cannot verify the measured values.
        # Compare binary64 values including signed zero; print the CSV spelling.
        expected_time, expected_temperature = expected_points[row_count - 1]
        if (float(time).hex() != expected_time.hex()
                or float(temperature).hex() != expected_temperature.hex()):
            raise Hold("manuscript_review_evidence_again")
        lines.append(fr"{time} & {temperature} \\")
    if not row_count or row_count != len(expected_points):
        raise Hold("manuscript_review_evidence_again")
    lines.append(r"\end{tabular}")
    return lines, row_count


def _source_diff(number, old_line, new_text):
    """One known changed hunk. Never search for similar lines elsewhere."""
    new_lines = io.StringIO(new_text, newline="").readlines()
    old_count = int(bool(old_line))
    old_start = number if old_count else number - 1
    chunks = ["--- manuscript\n+++ proposed manuscript\n",
              f"@@ -{old_start},{old_count} +{number},{len(new_lines)} @@\n"]

    def show(prefix, line):
        # Quote a literal marker opener before introducing any display markers.
        body = line.rstrip("\r\n").replace("<U+", "<U+003C>U+")
        chunks.append(prefix + body.translate(_DISPLAY_BREAKS) + "\n")
        if not line.endswith(("\r", "\n")):
            chunks.append("\\ No newline at end of file\n")

    if old_line:
        show("-", old_line)
    for line in new_lines:
        show("+", line)
    return "".join(chunks)


def _stage(source, offset, lines):
    # A cursor between CR and LF can retain both original halves: the
    # inserted bytes there are LF + table + CR. This is equivalent to
    # inserting a whole CRLF-terminated table just after that boundary.
    inside_crlf = offset > 0 and source.startswith("\r\n", offset - 1)
    if inside_crlf:
        offset += 1
    start = max(source.rfind("\r", 0, offset), source.rfind("\n", 0, offset)) + 1
    number = (1 + source.count("\r", 0, start) + source.count("\n", 0, start)
              - source.count("\r\n", 0, start))
    end = _NEWLINE.search(source, offset)
    if inside_crlf:
        newline = "\r\n"
    elif end:
        newline = end.group()
    elif source.endswith("\r\n", 0, start):
        newline = "\r\n"
    else:
        newline = source[start - 1:start] or "\n"

    block = newline.join(lines)
    if offset == start:
        # Prepend whole rows; at EOF keep the manuscript's final newline.
        insertion = block + (newline if source else "")
        diff = _source_diff(number, "", insertion)
    elif end and offset == end.start():
        # The line to the left retains its original terminator.
        insertion = newline + block
        diff = _source_diff(number + 1, "", block + newline)
    else:
        line_end = end.end() if end else len(source)
        insertion = newline + block + (newline if offset < len(source) else "")
        diff = _source_diff(number, source[start:line_end],
                            source[start:offset] + insertion + source[offset:line_end])
    return (source[:offset] + insertion + source[offset:]).encode("utf-8"), diff


def _source_bytes(source, offset, revision):
    size_reason = f"manuscript_limit_source_to_{MAX_SOURCE_BYTES}_utf8_bytes"
    if type(source) is not str:
        raise Hold("manuscript_use_utf8_text")
    if len(source) > MAX_SOURCE_BYTES:
        raise Hold(size_reason)
    if type(offset) is not int or not 0 <= offset <= len(source):
        raise Hold("manuscript_place_cursor_in_draft")
    if type(revision) is not int or revision < 0:
        raise Hold("manuscript_check_draft_revision")
    if "\x00" in source:
        raise Hold("manuscript_use_utf8_text")
    try:
        base = source.encode("utf-8")
    except UnicodeEncodeError:
        raise Hold("manuscript_use_utf8_text") from None
    if len(base) > MAX_SOURCE_BYTES:
        raise Hold(size_reason)
    return base


def make_table_preview(evidence: PaperEvidence, source: str, offset: int,
                       revision: int) -> TablePreview:
    """Stage a table at a Unicode character offset; never change the draft."""
    base = _source_bytes(source, offset, revision)
    lines, row_count = _measurement_table(evidence)
    staged, diff = _stage(source, offset, lines)
    original, selected, parent = evidence.original, evidence.selected, evidence.direct_parent
    return TablePreview(
        revision=revision, offset=offset, base_sha256=hashlib.sha256(base).hexdigest(),
        after_sha256=hashlib.sha256(staged).hexdigest(), replacement_bytes=staged, diff=diff,
        original_id=original.id, original_task_id=original.task_id, selected_id=selected.id,
        selected_task_id=selected.task_id, direct_parent_id=parent.id if parent else None,
        direct_parent_task_id=parent.task_id if parent else None, lineage=evidence.lineage,
        input_sha256=original.series.input_sha256, data_sha256=evidence.data_sha256,
        selected_svg_sha256=selected.svg_sha256, row_count=row_count,
    )


def _source_proposal(source, offset, revision, lines):
    base = _source_bytes(source, offset, revision)
    staged, diff = _stage(source, offset, lines)
    return SourcePreview(revision, offset, hashlib.sha256(base).hexdigest(),
                         hashlib.sha256(staged).hexdigest(), staged, diff)


_TEX_CELL = str.maketrans({
    "\\": r"\textbackslash{}", "{": r"\{", "}": r"\}", "&": r"\&", "%": r"\%",
    "$": r"\$", "#": r"\#", "_": r"\_", "^": r"\textasciicircum{}", "~": r"\textasciitilde{}",
    "<": r"\textless{}", ">": r"\textgreater{}", "|": r"\textbar{}",
})


def make_fits_preview(artifact: FitsArtifact, source: str, offset: int, revision: int) -> SourcePreview:
    """Describe the approved measurement from its immutable producer receipt."""
    receipt = json.loads(artifact.receipt_json)
    height, width = receipt["shape_yx"]
    cells = (receipt["extname"].translate(_TEX_CELL), receipt["extver"], height, width,
             receipt["finite_pixels"], receipt["missing_pixels"], receipt["median"], receipt["unit"].translate(_TEX_CELL))
    lines = [
        r"\paragraph{Observed FITS image}",
        r"\begin{tabular}{lrrrrrrl}",
        r"EXTNAME & EXTVER & Rows & Columns & Finite pixels & Missing pixels & Median pixel value & Unit \\",
        " & ".join(map(str, cells)) + r" \\",
        r"\end{tabular}",
        f"Measurement job: {artifact.task_id}; artifact: {artifact.id}.",
        f"FITS input SHA-256: {receipt['source_sha256']}.",
    ]
    return _source_proposal(source, offset, revision, lines)


def _orbit_proposal(record, source, offset, revision, lines):
    lines.extend((
        f"Recorded job: {record.job_id}; artifact: {record.artifact_id}.",
        f"Model SHA-256: {record.solution.model.source_sha256}.",
        f"Result file SHA-256: {record.file_sha256}.",
    ))
    return _source_proposal(source, offset, revision, lines)


def make_orbit_sample_preview(record: SavedOrbit, number: int, source: str, offset: int,
                              revision: int) -> SourcePreview:
    """Stage both stored states at the selected one-based sample number."""
    samples = record.solution.samples
    if type(number) is not int or not 1 <= number <= len(samples):
        raise Hold("manuscript_select_saved_sample")
    sample = samples[number - 1]
    frame = record.solution.model.declared_inputs()["frame"]
    lines = [
        r"\paragraph{Simulated orbit sample}",
        f"Sample {number}/{len(samples)} at normalized time $t={sample.time}$ in the {frame} frame.",
        "Positions are in normalized length units; velocities are in normalized length per normalized time.",
        r"\begin{tabular}{rrrrr}",
        r"Body & $x$ & $y$ & $v_x$ & $v_y$ \\",
    ]
    for body, state in enumerate(sample.states, 1):
        lines.append(" & ".join(map(str, (body, *state))) + r" \\")
    lines.append(r"\end{tabular}")
    return _orbit_proposal(record, source, offset, revision, lines)


def make_orbit_methods_preview(record: SavedOrbit, source: str, offset: int,
                               revision: int) -> SourcePreview:
    """Describe the read-verified whole run, independently of the sample slider."""
    solution = record.solution
    inputs = solution.model.declared_inputs()
    settings = solution.settings
    coarse, fine = settings.max_steps
    coarse_calls, fine_calls = solution.rhs_evaluations
    states = ["(" + ", ".join(values) + ")" for values in inputs["states"]]
    # Validated version strings can contain LaTeX's subscript character.
    scipy = solution.scipy_version.replace("_", r"\_")
    numpy = solution.numpy_version.replace("_", r"\_")
    lines = [
        r"\paragraph{Orbit simulation}",
        f"The saved {inputs['model']} simulation followed two noninteracting test particles "
        f"in the {inputs['frame']} frame, in {inputs['units']} units with $\\mu={inputs['mu']}$. "
        f"Integration covered time {inputs['epoch']} to {inputs['end_time']}. "
        f"The initial states $(x,y,v_x,v_y)$ were {states[0]} and {states[1]}, respectively.",
        f"The recorded solver was {settings.method} (SciPy {scipy}, NumPy {numpy}, float64). "
        f"The coarse and fine runs used maximum steps {coarse} and {fine}, respectively, "
        f"both with relative tolerance {settings.rtol} and absolute tolerance {settings.atol}. "
        f"They required {coarse_calls} and {fine_calls} right-hand-side evaluations, respectively "
        f"(combined limit {settings.max_rhs_total}).",
        f"At {len(solution.samples)} shared output times, the maximum Euclidean position difference "
        f"over both particles was {solution.max_position_difference} (acceptance threshold "
        f"{settings.position_tolerance}). The saved states are from the fine run.",
    ]
    return _orbit_proposal(record, source, offset, revision, lines)
