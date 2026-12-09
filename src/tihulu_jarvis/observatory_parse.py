# SPDX-License-Identifier: AGPL-3.0-only
"""Observatory parse stage: validate fetched bytes into a stated table schema.

This is the plan's `parse` stage: the bytes an approved fetch already returned
are checked against a named schema and either become a stated table or nothing
at all. Unknown shapes, ragged rows and non-numeric cells are refused with
names; a size estimate, a row estimate and a header guess are never invented.
The reduced measurement is the engine's job, not this validation's.
"""
import hashlib
import json
from dataclasses import dataclass

from .voice.m1 import Hold

MAX_FETCHED_BYTES = 8 * 1024 * 1024
MAX_ROWS = 20_000
SCHEMAS = ("csv-2col", "csv-ncol")

_A_NUMBER = "0123456789+-.eE"


@dataclass(frozen=True, slots=True, repr=False)
class Table:
    """One validated table: its shape and its columns, as plain data."""
    schema: str
    columns: tuple[str, ...]
    rows: int
    utf8: bool

    def digest(self):
        body = json.dumps({
            "schema": self.schema, "columns": list(self.columns),
            "rows": self.rows, "utf8": self.utf8,
        }, sort_keys=True, ensure_ascii=True).encode("utf-8")
        return hashlib.sha256(body).hexdigest()


def parse(source, schema):
    """Validate fetched bytes against one named schema, or refuse them.

    A `str` source is refused: a fetched payload is bytes, and a text guess
    would hide an encoding problem from the reduce stage.
    """
    if schema not in SCHEMAS:
        raise Hold("observatory_unknown_schema")
    if not isinstance(source, (bytes, bytearray)):
        raise Hold("observatory_payload_must_be_bytes")
    source = bytes(source)
    if not source:
        raise Hold("observatory_payload_empty")
    if len(source) > MAX_FETCHED_BYTES:
        raise Hold("observatory_payload_too_large")
    try:
        text = source.decode("utf-8")
    except UnicodeDecodeError:
        raise Hold("observatory_payload_not_utf8") from None
    lines = [line for line in text.split("\n") if line != ""]
    if not lines or not lines[0]:
        raise Hold("observatory_payload_empty")
    header = lines[0].split(",")
    if any(not name.strip() for name in header):
        raise Hold("observatory_schema_header_unnamed")
    if schema == "csv-2col" and len(header) != 2:
        raise Hold("observatory_schema_not_two_columns")
    rows = [line.split(",") for line in lines[1:]]
    if any(len(row) != len(header) for row in rows):
        raise Hold("observatory_schema_ragged_row")
    for row in rows:
        for cell in row:
            cell = cell.strip()
            if not cell or any(ch not in _A_NUMBER for ch in cell):
                raise Hold("observatory_schema_non_numeric")
            try:
                float(cell)
            except ValueError:
                raise Hold("observatory_schema_non_numeric") from None
    if len(rows) > MAX_ROWS:
        raise Hold("observatory_schema_too_many_rows")
    return Table(schema, tuple(name.strip() for name in header), len(rows), True)


def reach(entry):
    """Whether one fetched plan entry can be parsed at all, as a stated answer."""
    if not isinstance(entry, dict):
        raise Hold("observatory_stage_entry_required")
    if entry.get("stage") != "fetch":
        raise Hold("observatory_stage_not_fetched")
    return {"fetch": entry.get("after_sha256"), "schema": entry.get("schema")}