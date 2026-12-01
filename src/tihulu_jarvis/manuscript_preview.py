# SPDX-License-Identifier: AGPL-3.0-only
"""In-memory source proposals for a controller-verified local measurement view."""
import hashlib
import io
import re
from dataclasses import dataclass

from .analysis_controller import PaperEvidence
from .analysis_export import encode
from .voice.m1 import Hold

MAX_SOURCE_BYTES = 256 * 1024
_NEWLINE = re.compile(r"\r\n?|\n")
# str.splitlines() boundaries other than the manuscript's physical CR/LF.
_DISPLAY_BREAKS = {
    ord(ch): f"<U+{ord(ch):04X}>" for ch in "\v\f\x1c\x1d\x1e\x85\u2028\u2029"
}


@dataclass(frozen=True, slots=True, repr=False)
class TablePreview:
    """Exact proposed manuscript bytes and their provenance; confers no authority."""
    revision: int
    offset: int
    base_sha256: str
    after_sha256: str
    replacement_bytes: bytes
    diff: str
    original_id: str
    original_task_id: str
    selected_id: str
    selected_task_id: str
    lineage: tuple[str, ...]
    input_sha256: str
    data_sha256: str
    selected_svg_sha256: str
    row_count: int


def _table_lines(evidence):
    if not isinstance(evidence, PaperEvidence):
        raise Hold("manuscript_select_verified_temperature_result")
    series = evidence.original.series
    data = evidence.data_csv
    # Compare canonical export bytes: float equality would miss a changed
    # sign on zero. Only verified numeric fields enter the table.
    if (hashlib.sha256(data).hexdigest() != evidence.data_sha256
            or evidence.selected.series is not series or data != encode(evidence.original, "data")):
        raise Hold("manuscript_review_evidence_again")

    lines = [r"\begin{tabular}{rr}", r"Time (s) & Temperature ($^\circ$C) \\"]
    # Float repr round-trips the verified values, including signed zero.
    lines.extend(fr"{time!r} & {temperature!r} \\" for time, temperature in series.points)
    lines.append(r"\end{tabular}")
    return lines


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


def _stage(source, offset, table_lines):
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

    table = newline.join(table_lines)
    if offset == start:
        # Prepend whole rows; at EOF keep the manuscript's final newline.
        insertion = table + (newline if source else "")
        diff = _source_diff(number, "", insertion)
    elif end and offset == end.start():
        # The line to the left retains its original terminator.
        insertion = newline + table
        diff = _source_diff(number + 1, "", table + newline)
    else:
        line_end = end.end() if end else len(source)
        insertion = newline + table + (newline if offset < len(source) else "")
        diff = _source_diff(number, source[start:line_end],
                            source[start:offset] + insertion + source[offset:line_end])
    return (source[:offset] + insertion + source[offset:]).encode("utf-8"), diff


def make_table_preview(evidence: PaperEvidence, source: str, offset: int,
                       revision: int) -> TablePreview:
    """Stage a table at a Unicode character offset; never change the draft.

    The caller obtains evidence from AnalysisController.paper_evidence and
    owns live access checks. Digests refer to exact bytes, without newline or
    Unicode normalization. The diff is plain display text, not an apply API.
    """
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

    staged, diff = _stage(source, offset, _table_lines(evidence))
    original, selected = evidence.original, evidence.selected
    return TablePreview(
        revision=revision, offset=offset, base_sha256=hashlib.sha256(base).hexdigest(),
        after_sha256=hashlib.sha256(staged).hexdigest(), replacement_bytes=staged, diff=diff,
        original_id=original.id, original_task_id=original.task_id, selected_id=selected.id,
        selected_task_id=selected.task_id, lineage=evidence.lineage,
        input_sha256=original.series.input_sha256, data_sha256=evidence.data_sha256,
        selected_svg_sha256=selected.svg_sha256, row_count=original.series.count,
    )
