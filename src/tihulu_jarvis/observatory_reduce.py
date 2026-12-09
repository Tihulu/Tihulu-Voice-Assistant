# SPDX-License-Identifier: AGPL-3.0-only
"""Observatory reduce stage: hand a parsed table to a measured engine.

This is the plan's `reduce` stage, attached to the engine that already exists
rather than a second one. A validated two-column table is rewritten in the
temperature engine's own header and row order, with a digest over the exact
bytes the engine will read. The engine then validates and measures: this stage
checks only what the engine cannot check for itself — the shape and its
monotone first column — and refuses the rest by name.
"""
import hashlib

from .observatory_parse import Table
from .voice.m1 import Hold

ENGINE_HEADER = ("time_s", "temperature_c")


def bridge(table, rows):
    """Rewrite one parsed table into the engine's normalized bytes.

    `rows` are the table's own cell rows as text, in order. The first column
    must be strictly increasing — the engine's own time rule, checked here so a
    refusal names the reduce stage instead of a CSV error deep inside a run.
    """
    if not isinstance(table, Table):
        raise Hold("reduce_table_required")
    if table.schema != "csv-2col" or table.columns != ENGINE_HEADER:
        raise Hold("reduce_schema_not_engine_columns")
    if not isinstance(rows, (list, tuple)) or not rows:
        raise Hold("reduce_empty_table")
    if len(rows) != table.rows:
        raise Hold("reduce_row_count_changed")
    normalized = [",".join(ENGINE_HEADER)]
    previous = None
    for row in rows:
        if not isinstance(row, (list, tuple)) or len(row) != 2:
            raise Hold("reduce_row_shape")
        time_cell = str(row[0]).strip()
        try:
            moment = float(time_cell)
        except ValueError:
            raise Hold("reduce_invalid_time") from None
        if previous is not None and moment <= previous:
            raise Hold("reduce_time_not_increasing")
        previous = moment
        normalized.append("%s,%s" % (time_cell, str(row[1]).strip()))
    data = ("\n".join(normalized) + "\n").encode("utf-8")
    return {"data_sha256": hashlib.sha256(data).hexdigest(), "bytes": data,
            "rows": len(rows)}