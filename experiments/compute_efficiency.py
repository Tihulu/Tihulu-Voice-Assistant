# SPDX-License-Identifier: AGPL-3.0-only
"""Compare already measured, equivalent synthetic workload candidates.

No hardware probing, energy estimation or automatic execution. Unknown
energy cannot win an energy objective. Scientific error is a hard ceiling,
not a soft penalty; comparison requires the same workload and error metric.
"""
from dataclasses import dataclass
from remote_compute import digest, identity, integer
from gateway import Refused


@dataclass(frozen=True)
class Measurement:
    candidate: str
    workload_digest: str
    error_metric: str
    error_ppb: int
    elapsed_ms: int
    peak_memory_mib: int
    output_bytes: int
    energy_millijoules: int | None

    def checked(self):
        identity(self.candidate)
        digest(self.workload_digest)
        identity(self.error_metric)
        integer(self.error_ppb, 0, 10**12)
        integer(self.elapsed_ms, 1, 10**12)
        integer(self.peak_memory_mib, 1, 2**40)
        integer(self.output_bytes, 0, 2**50)
        if self.energy_millijoules is not None:
            integer(self.energy_millijoules, 1, 10**18)
        return self


def select(measurements, workload, metric, *, max_error_ppb, max_memory_mib,
           max_output_bytes, max_elapsed_ms, objective):
    digest(workload)
    identity(metric)
    integer(max_error_ppb, 0, 10**12)
    integer(max_memory_mib, 1, 2**40)
    integer(max_output_bytes, 0, 2**50)
    integer(max_elapsed_ms, 1, 10**12)
    if type(objective) is not str or objective not in ("energy", "latency", "memory"):
        raise Refused("invalid_efficiency_objective")
    if type(measurements) is not tuple or len(measurements) > 64:
        raise Refused("invalid_efficiency_measurements")
    accepted, excluded, seen = [], [], set()
    for m in measurements:
        if type(m) is not Measurement:
            raise Refused("invalid_efficiency_measurement")
        m.checked()
        if m.candidate in seen or m.workload_digest != workload or m.error_metric != metric:
            raise Refused("incomparable_efficiency_measurement")
        seen.add(m.candidate)
        if (m.error_ppb > max_error_ppb or m.peak_memory_mib > max_memory_mib
                or m.output_bytes > max_output_bytes or m.elapsed_ms > max_elapsed_ms):
            excluded.append((m.candidate, "constraint_exceeded"))
        elif objective == "energy" and m.energy_millijoules is None:
            excluded.append((m.candidate, "energy_unknown"))
        else:
            accepted.append(m)
    key = {"energy": lambda m: m.energy_millijoules,
           "latency": lambda m: m.elapsed_ms,
           "memory": lambda m: m.peak_memory_mib}[objective]
    accepted.sort(key=lambda m: (key(m), m.candidate))
    return (accepted[0] if accepted else None), tuple(excluded)
