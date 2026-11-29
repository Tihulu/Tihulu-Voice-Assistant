# SPDX-License-Identifier: AGPL-3.0-only
"""Opt-in Linux local CPU telemetry; not a scheduler, reservation or GPU probe.

The trusted owner must bind the selected open directory fd to Scope.storage,
and supply already-accounted residual capacity including cgroup/OS reserves.
This module only narrows that capacity; it cannot create capacity or grants.
"""
from dataclasses import dataclass, replace
import os
import re
import stat
import sys
import time

from gateway import Refused
from remote_compute import integer
from colibri_preflight import Scope, Plan, Observation, Resources, MAX_BYTES, MAX_AGE, preflight

_MAX_MEMINFO = 65536
_MEM_LINE = re.compile(rb"(MemTotal|MemAvailable):[ \t]+([0-9]{1,15})[ \t]+kB")


def parse_meminfo(body):
    if type(body) is not bytes or not 0 < len(body) <= _MAX_MEMINFO:
        raise Refused("invalid_meminfo_size")
    values = {}
    for line in body.splitlines():
        if line.startswith((b"MemTotal:", b"MemAvailable:")):
            match = _MEM_LINE.fullmatch(line)
            if match is None or match[1] in values:
                raise Refused("invalid_meminfo_field")
            value = int(match[2]) * 1024
            integer(value, 0, MAX_BYTES)
            values[match[1]] = value
    if set(values) != {b"MemTotal", b"MemAvailable"}:
        raise Refused("missing_meminfo_field")
    total, available = values[b"MemTotal"], values[b"MemAvailable"]
    if total == 0 or available > total:
        raise Refused("invalid_meminfo_capacity")
    return total, available


@dataclass(frozen=True)
class Sample:
    scope: Scope
    checked_at: int  # local monotonic seconds, same clock as owner observations
    ram_total: int
    ram_available: int
    disk_available: int
    affinity_threads: int

    def checked(self):
        if type(self.scope) is not Scope:
            raise Refused("invalid_probe_scope")
        self.scope.checked()
        integer(self.checked_at, 0, 2**53-1)
        integer(self.ram_total, 1, MAX_BYTES)
        integer(self.ram_available, 0, self.ram_total)
        integer(self.disk_available, 0, MAX_BYTES)
        integer(self.affinity_threads, 1, 1024)
        return self


def sample_local(scope, storage_fd, *, opted_in=False):
    """Read only /proc/meminfo, own CPU affinity, approved directory statvfs.

    No shell, external process, device scan, directory walk, network or writes.
    No raw paths, device serials, or GPU memory returned. Host memory and
    affinity are not cgroup residual memory or CPU quota. Unknown is refused.
    """
    if type(opted_in) is not bool:
        raise Refused("invalid_probe_opt_in")
    if not opted_in:
        return None
    if type(scope) is not Scope:
        raise Refused("invalid_probe_scope")
    scope.checked()
    if sys.platform != "linux" or type(storage_fd) is not int or storage_fd < 0:
        raise Refused("unsupported_local_probe")
    started = int(time.monotonic())
    try:
        if not stat.S_ISDIR(os.fstat(storage_fd).st_mode):
            raise Refused("storage_not_directory")
        with open("/proc/meminfo", "rb") as stream:
            total, available = parse_meminfo(stream.read(_MAX_MEMINFO + 1))
        threads = len(os.sched_getaffinity(0))
        filesystem = os.fstatvfs(storage_fd)
        if filesystem.f_frsize <= 0 or filesystem.f_bavail < 0:
            raise Refused("invalid_storage_capacity")
        disk = filesystem.f_frsize * filesystem.f_bavail
    except (OSError, AttributeError, OverflowError, ValueError):
        raise Refused("local_probe_unavailable") from None
    if int(time.monotonic()) - started > MAX_AGE:
        raise Refused("local_probe_expired")
    return Sample(scope, started, total, available, disk, threads).checked()


def review_local_cpu(plan, observed, sample, *, current_scope, current_generation,
                     now, opted_in=False, allow_streamed_chat=False):
    """Intersect trusted owner residual with fresh telemetry; CPU only.

    No cgroup/VRAM/SSD health inference. The owner still supplies its own
    verified limits and license, isolation, model and storage review.
    """
    if type(opted_in) is not bool or type(allow_streamed_chat) is not bool:
        raise Refused("invalid_probe_opt_in")
    if not opted_in:
        return "DISABLED"
    if (type(plan) is not Plan or type(observed) is not Observation
            or type(sample) is not Sample or type(current_scope) is not Scope
            or type(observed.available) is not Resources):
        raise Refused("invalid_local_review")
    sample.checked()
    if sample.scope != current_scope or plan.scope != current_scope:
        raise Refused("local_probe_scope_drift")
    integer(now, 0, 2**53-1)
    if sample.checked_at > now:
        raise Refused("future_local_probe")
    if now - sample.checked_at > MAX_AGE:
        return "REFRESH_REQUIRED"
    # Validate the full existing review contract even for an unsupported GPU.
    status = preflight(plan, observed, current_scope=current_scope,
                       current_generation=current_generation, now=now,
                       opted_in=True, allow_streamed_chat=allow_streamed_chat)
    if status != "REVIEW_ONLY":
        return status
    if plan.backend != "cpu":
        return "GPU_TELEMETRY_REQUIRED"
    residual = observed.available.checked()
    bounded = replace(observed, available=Resources(
        min(residual.ram, sample.ram_available), 0,
        min(residual.disk, sample.disk_available),
        min(residual.threads, sample.affinity_threads)))
    return preflight(plan, bounded, current_scope=current_scope,
                     current_generation=current_generation, now=now,
                     opted_in=True, allow_streamed_chat=allow_streamed_chat)
