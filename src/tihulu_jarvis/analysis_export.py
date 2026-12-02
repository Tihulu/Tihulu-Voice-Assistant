# SPDX-License-Identifier: AGPL-3.0-only
"""Deterministic, local-only exports from trusted analysis artifacts."""
import csv
import hashlib
import io
import json
import os
import stat
from dataclasses import asdict
from uuid import uuid4

from .analysis_controller import Artifact, MeasurementOutput, OrbitArtifact
from .voice.m1 import Hold

MAX_EXPORT = 4 * 1024 * 1024
FORMATS = {
    "svg": ".svg", "png": ".png",
    "data": ".csv", "summary": ".csv", "orbit": ".json",
}


def summary_rows(series):
    return (
        ("count", series.count, "samples"),
        ("mean", series.mean_c, "degC"),
        ("minimum", series.minimum_c, "degC"),
        ("maximum", series.maximum_c, "degC"),
        ("change", series.delta_c, "degC"),
        ("duration", series.duration_s, "s"),
    )


def _csv(header, rows):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    return stream.getvalue().encode("utf-8")


def _bounded(data):
    if not data or len(data) > MAX_EXPORT:
        raise Hold("export_invalid_size")
    return data


def normalized_csv(series):
    return _bounded(_csv(("time_s", "temperature_c"), series.points))


def _orbit_json(artifact):
    if not isinstance(artifact, OrbitArtifact):
        raise Hold("export_invalid_artifact")
    solution = artifact.solution
    payload = {
        "schema": "tihulu-jarvis.orbit-result/1", "artifact_id": artifact.id, "job_id": artifact.task_id,
        "source_sha256": solution.model.source_sha256, "inputs": solution.model.declared_inputs(),
        "solver": asdict(solution.settings),
        "runtime": {"scipy": solution.scipy_version, "numpy": solution.numpy_version, "dtype": "float64",
                    "producer": "tihulu_jarvis.orbit_engine.integrate_orbits"},
        "rhs_evaluations": dict(zip(("coarse", "fine"), solution.rhs_evaluations)),
        "max_position_difference": solution.max_position_difference,
        "grid": "fine", "columns": ["time", "body_1", "body_2"], "state_columns": ["x", "y", "vx", "vy"],
        "samples": [[row.time, *row.states] for row in solution.samples],
    }

    def canonical(value):
        return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")

    digest = hashlib.sha256(canonical(payload)).hexdigest()
    return _bounded(canonical({"payload": payload, "payload_sha256": digest}) + b"\n")


def encode(artifact, kind, *, png=None):
    """Only internal artifacts and, for PNG, a trusted native encoder."""
    if kind == "orbit":
        return _orbit_json(artifact)
    if not isinstance(artifact, Artifact):
        raise Hold("export_invalid_artifact")
    if hashlib.sha256(artifact.svg).hexdigest() != artifact.svg_sha256:
        raise Hold("export_digest_mismatch")
    if not isinstance(kind, str) or kind not in FORMATS:
        raise Hold("export_invalid_format")
    if kind == "svg":
        data = artifact.svg
    elif kind == "data":
        output = artifact.measurement_output
        if output is None:  # Older, directly constructed export artifacts.
            return normalized_csv(artifact.series)
        if not isinstance(output, MeasurementOutput) or not output.matches(artifact):
            raise Hold("analysis_invalid_lineage")
        data = output.data_csv
        if type(data) is not bytes or hashlib.sha256(data).hexdigest() != output.data_sha256:
            raise Hold("export_digest_mismatch")
    elif kind == "summary":
        data = _csv(("metric", "value", "unit"), summary_rows(artifact.series))
    elif kind == "png":
        if not callable(png):
            raise Hold("export_png_unavailable")
        data = png(artifact.svg)
        if not isinstance(data, bytes) or not data.startswith(b"\x89PNG\r\n\x1a\n"):
            raise Hold("export_png_invalid")
    else:
        raise Hold("export_invalid_format")
    return _bounded(data)


def destination_parent(path):
    """Remember the identity of the directory accepted in the local save chooser."""
    try:
        info = os.stat(os.path.dirname(path), follow_symlinks=False)
    except OSError:
        raise Hold("export_invalid_destination") from None
    if not stat.S_ISDIR(info.st_mode):
        raise Hold("export_invalid_destination")
    return info.st_dev, info.st_ino


def write_new(path, kind, data, *, authorized, expected_parent=None):
    """Publish a new private file; never replace an existing entry.

    Linux directory-relative traversal rejects symlink components. A temporary
    file is written within the pinned destination directory and linked to the
    final name atomically, without replacement. Caller owns the authorization
    and must bind it to the exact destination and artifact. No directories are
    created. No claim of mount/namespace isolation or crash durability.
    """
    if authorized() is not True:
        raise Hold("export_not_authorized")
    if not isinstance(kind, str) or kind not in FORMATS:
        raise Hold("export_invalid_format")
    if not isinstance(path, str) or not path.startswith("/") or "\x00" in path:
        raise Hold("export_invalid_destination")
    parts = path.split("/")[1:]
    if not parts or any(p in ("", ".", "..") for p in parts):
        raise Hold("export_invalid_destination")
    if not parts[-1].lower().endswith(FORMATS[kind]):
        raise Hold("export_wrong_extension")
    if not isinstance(data, bytes) or not data or len(data) > MAX_EXPORT:
        raise Hold("export_invalid_size")
    if not all(hasattr(os, flag) for flag in ("O_NOFOLLOW", "O_DIRECTORY", "O_CLOEXEC")):
        raise Hold("export_secure_writer_unavailable")
    if not {os.open, os.link, os.unlink}.issubset(os.supports_dir_fd):
        raise Hold("export_secure_writer_unavailable")
    directory = None
    fd = None
    temp = None
    try:
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
        directory = os.open("/", flags)
        for part in parts[:-1]:
            if authorized() is not True:
                raise Hold("export_not_authorized")
            child = os.open(part, flags, dir_fd=directory)
            os.close(directory)
            directory = child
        if authorized() is not True:
            raise Hold("export_not_authorized")
        info = os.fstat(directory)
        if expected_parent is not None and (info.st_dev, info.st_ino) != expected_parent:
            raise Hold("export_destination_changed")
        if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) & 0o022:
            raise Hold("export_destination_not_private")
        name = ".jarvis-" + uuid4().hex + ".tmp"
        fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW |
                     os.O_CLOEXEC, 0o600, dir_fd=directory)
        temp = name
        os.fchmod(fd, 0o600)
        offset = 0
        while offset < len(data):
            if authorized() is not True:
                raise Hold("export_not_authorized")
            size = os.write(fd, data[offset:offset + 65536])
            if size <= 0:
                raise Hold("export_write_failed")
            offset += size
        os.fsync(fd)
        if authorized() is not True:
            raise Hold("export_not_authorized")
        if expected_parent is not None and destination_parent(path) != expected_parent:
            raise Hold("export_destination_changed")
        # No replace: even a symlink or directory at the target is refused.
        os.link(temp, parts[-1], src_dir_fd=directory, dst_dir_fd=directory,
                follow_symlinks=False)
    except FileExistsError:
        raise Hold("export_destination_exists") from None
    except OSError:
        raise Hold("export_write_failed") from None
    finally:
        if fd is not None:
            os.close(fd)
        try:
            if temp is not None:
                os.unlink(temp, dir_fd=directory)
        except OSError:
            raise Hold("export_cleanup_failed_check_destination") from None
        finally:
            if directory is not None:
                os.close(directory)
