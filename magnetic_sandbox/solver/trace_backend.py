"""Backend-neutral complete-trace API for field-line generation.

This module is intentionally separate from :mod:`magnetic_sandbox.solver.backend`.
That sampled-field seam remains useful for reusable non-tracing workloads such
as slices, probes, and future cache fills. Field-line acceleration has a
different shape: Blender should submit complete trace jobs and receive completed
polylines back.

The current implementation provides:

- a small trace-job request/result protocol
- a direct Python reference backend
- a parallel worker backend that traces complete seed batches in worker
  processes so it can use multiple CPU cores in CPython
"""

from __future__ import annotations

import math
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from typing import Protocol

from .backend import FieldEvaluationOptions
from .dipole import aggregate_dipole_field_at_point
from .field_lines import (
    FieldLineTraceStopReason,
    TraceSegmentTerminator,
    trace_field_line_detailed,
)
from .math import Vec3, add, dot, scale, subtract
from .models import FieldLineSettings, MagnetSource


@dataclass(frozen=True)
class FieldLineSink:
    """A spherical sink used by trace jobs for early termination."""

    center: Vec3
    radius: float
    source_name: str


@dataclass(frozen=True)
class FieldLineTraceSeed:
    """One seeded trace in a complete field-line job.

    ``sink_indices`` selects which request-level sinks are active for this
    trace. ``None`` means "use every sink in the request", while an empty tuple
    means "use no sinks".
    """

    seed: Vec3
    direction: int = 1
    sink_indices: tuple[int, ...] | None = None


@dataclass(frozen=True)
class FieldLineTraceRequest:
    """A complete backend-facing field-line trace request."""

    traces: tuple[FieldLineTraceSeed, ...]
    sources: tuple[MagnetSource, ...]
    settings: FieldLineSettings
    options: FieldEvaluationOptions = field(default_factory=FieldEvaluationOptions)
    sinks: tuple[FieldLineSink, ...] = ()

    @property
    def seeds(self) -> tuple[Vec3, ...]:
        """Compatibility view of the trace seeds without per-trace metadata."""
        return tuple(trace.seed for trace in self.traces)


@dataclass(frozen=True)
class FieldLineTraceResult:
    """Completed field-line polylines ordered to match the input seeds."""

    traces: tuple["FieldLineTraceRecord", ...]

    @property
    def polylines(self) -> tuple[tuple[Vec3, ...], ...]:
        """Compatibility view of the visible polylines only."""
        return tuple(trace.visible_points for trace in self.traces)


@dataclass(frozen=True)
class FieldLineTraceRecord:
    """One completed trace with raw and sink-clipped points."""

    raw_points: tuple[Vec3, ...]
    visible_points: tuple[Vec3, ...]
    stop_reason: FieldLineTraceStopReason

    @property
    def raw_step_count(self) -> int:
        """Return how many full integration steps were computed."""
        return max(0, len(self.raw_points) - 1)


@dataclass(frozen=True)
class FieldLineTraceStats:
    """Lightweight debug counters for one backend instance."""

    request_count: int = 0
    seed_count: int = 0
    completed_trace_count: int = 0
    worker_count: int = 1
    chunk_count: int = 0
    parallel_request_count: int = 0
    fallback_request_count: int = 0
    parallel_available: bool = True


class FieldLineTraceBackend(Protocol):
    """Protocol implemented by backends that trace complete field-line jobs."""

    def trace_field_lines(self, request: FieldLineTraceRequest) -> FieldLineTraceResult:
        """Return one completed polyline for each input seed."""


class DirectFieldLineTraceBackend:
    """Reference backend that traces complete lines in-process."""

    def __init__(self) -> None:
        self._stats = FieldLineTraceStats()

    def trace_field_lines(self, request: FieldLineTraceRequest) -> FieldLineTraceResult:
        self._record_request(seed_count=len(request.traces), chunk_count=1, parallel=False)
        return FieldLineTraceResult(
            traces=_trace_seed_batch(
                request.traces,
                request.sources,
                request.settings,
                request.options,
                request.sinks,
            )
        )

    def reset_debug_stats(self) -> None:
        self._stats = FieldLineTraceStats()

    def get_debug_stats(self) -> FieldLineTraceStats:
        return self._stats

    def _record_request(self, seed_count: int, chunk_count: int, parallel: bool) -> None:
        self._stats = FieldLineTraceStats(
            request_count=self._stats.request_count + 1,
            seed_count=self._stats.seed_count + seed_count,
            completed_trace_count=self._stats.completed_trace_count + seed_count,
            worker_count=1,
            chunk_count=self._stats.chunk_count + chunk_count,
            parallel_request_count=self._stats.parallel_request_count + (1 if parallel else 0),
            fallback_request_count=self._stats.fallback_request_count,
            parallel_available=True,
        )


class ParallelFieldLineTraceBackend:
    """Trace complete field lines with a persistent worker pool.

    The Blender UI exposes a worker-thread count, but the Python implementation
    uses worker processes so trace-heavy jobs can actually scale across CPU
    cores despite the GIL.
    """

    def __init__(
        self,
        max_workers: int = 1,
        chunk_size: int | None = None,
    ) -> None:
        self.max_workers = max(1, max_workers)
        self.chunk_size = chunk_size
        self._executor: ProcessPoolExecutor | None = None
        self._parallel_unavailable = False
        self._stats = FieldLineTraceStats(worker_count=self.max_workers)

    def trace_field_lines(self, request: FieldLineTraceRequest) -> FieldLineTraceResult:
        seed_count = len(request.traces)
        if seed_count == 0:
            self._record_request(seed_count=0, chunk_count=0, parallel=False)
            return FieldLineTraceResult(traces=())

        if self.max_workers <= 1 or self._parallel_unavailable:
            self._record_request(seed_count=seed_count, chunk_count=1, parallel=False)
            if self._parallel_unavailable:
                self._record_fallback()
            return FieldLineTraceResult(
                traces=_trace_seed_batch(
                    request.traces,
                    request.sources,
                    request.settings,
                    request.options,
                    request.sinks,
                )
            )

        try:
            executor = self._ensure_executor()
        except (OSError, PermissionError):
            self._parallel_unavailable = True
            self._record_request(seed_count=seed_count, chunk_count=1, parallel=False)
            self._record_fallback()
            return FieldLineTraceResult(
                traces=_trace_seed_batch(
                    request.traces,
                    request.sources,
                    request.settings,
                    request.options,
                    request.sinks,
                )
            )

        resolved_chunk_size = self.chunk_size or _default_chunk_size(seed_count, self.max_workers)
        trace_chunks = tuple(_chunked(request.traces, resolved_chunk_size))
        self._record_request(seed_count=seed_count, chunk_count=len(trace_chunks), parallel=True)

        futures = [
            executor.submit(
                _trace_seed_batch,
                chunk,
                request.sources,
                request.settings,
                request.options,
                request.sinks,
            )
            for chunk in trace_chunks
        ]
        trace_records: list[FieldLineTraceRecord] = []
        try:
            for future in futures:
                trace_records.extend(future.result())
        except (OSError, PermissionError):
            self._parallel_unavailable = True
            self.shutdown()
            self._record_fallback()
            return FieldLineTraceResult(
                traces=_trace_seed_batch(
                    request.traces,
                    request.sources,
                    request.settings,
                    request.options,
                    request.sinks,
                )
            )

        return FieldLineTraceResult(traces=tuple(trace_records))

    def shutdown(self) -> None:
        """Shut down the worker pool if it exists."""
        if self._executor is not None:
            self._executor.shutdown(cancel_futures=True)
            self._executor = None

    def reset_debug_stats(self) -> None:
        self._stats = FieldLineTraceStats(
            worker_count=self.max_workers,
            parallel_available=not self._parallel_unavailable,
        )

    def get_debug_stats(self) -> FieldLineTraceStats:
        return self._stats

    def _ensure_executor(self) -> ProcessPoolExecutor:
        if self._executor is None:
            self._executor = ProcessPoolExecutor(max_workers=self.max_workers)
        return self._executor

    def _record_request(self, seed_count: int, chunk_count: int, parallel: bool) -> None:
        self._stats = FieldLineTraceStats(
            request_count=self._stats.request_count + 1,
            seed_count=self._stats.seed_count + seed_count,
            completed_trace_count=self._stats.completed_trace_count + seed_count,
            worker_count=self.max_workers,
            chunk_count=self._stats.chunk_count + chunk_count,
            parallel_request_count=self._stats.parallel_request_count + (1 if parallel else 0),
            fallback_request_count=self._stats.fallback_request_count,
            parallel_available=not self._parallel_unavailable,
        )

    def _record_fallback(self) -> None:
        self._stats = FieldLineTraceStats(
            request_count=self._stats.request_count,
            seed_count=self._stats.seed_count,
            completed_trace_count=self._stats.completed_trace_count,
            worker_count=self.max_workers,
            chunk_count=self._stats.chunk_count,
            parallel_request_count=self._stats.parallel_request_count,
            fallback_request_count=self._stats.fallback_request_count + 1,
            parallel_available=not self._parallel_unavailable,
        )


def trace_field_lines(
    seeds: tuple[Vec3, ...],
    sources: tuple[MagnetSource, ...],
    settings: FieldLineSettings,
    options: FieldEvaluationOptions | None = None,
    sinks: tuple[FieldLineSink, ...] = (),
    direction: int = 1,
    backend: FieldLineTraceBackend | None = None,
) -> tuple[tuple[Vec3, ...], ...]:
    """Convenience wrapper for one-off complete-trace requests."""

    default_sink_indices: tuple[int, ...] | None = None if not sinks else tuple(range(len(sinks)))
    request = FieldLineTraceRequest(
        traces=tuple(
            FieldLineTraceSeed(
                seed=seed,
                direction=direction,
                sink_indices=default_sink_indices,
            )
            for seed in seeds
        ),
        sources=sources,
        settings=settings,
        options=options or FieldEvaluationOptions(),
        sinks=sinks,
    )
    backend = backend or DirectFieldLineTraceBackend()
    return backend.trace_field_lines(request).polylines


def build_sink_terminator(sinks: tuple[FieldLineSink, ...]) -> TraceSegmentTerminator | None:
    """Return a segment terminator that stops lines when they enter a sink."""
    if not sinks:
        return None

    def terminate(start: Vec3, end: Vec3) -> Vec3 | None:
        earliest_hit_t: float | None = None
        earliest_hit_point: Vec3 | None = None

        for sink in sinks:
            hit = _segment_sphere_intersection(start, end, sink.center, sink.radius)
            if hit is None:
                continue

            hit_t, hit_point = hit
            if earliest_hit_t is None or hit_t < earliest_hit_t:
                earliest_hit_t = hit_t
                earliest_hit_point = hit_point

        return earliest_hit_point

    return terminate


def _trace_seed_batch(
    traces: tuple[FieldLineTraceSeed, ...],
    sources: tuple[MagnetSource, ...],
    settings: FieldLineSettings,
    options: FieldEvaluationOptions,
    sinks: tuple[FieldLineSink, ...],
) -> tuple[FieldLineTraceRecord, ...]:
    """Trace a seed batch start-to-finish inside one backend worker."""
    sample_field = _build_direct_field_sampler(sources, options)
    terminator_cache: dict[tuple[int, ...] | None, TraceSegmentTerminator | None] = {}
    trace_records: list[FieldLineTraceRecord] = []

    for trace in traces:
        sink_key = trace.sink_indices
        segment_terminator = terminator_cache.get(sink_key)
        if sink_key not in terminator_cache:
            segment_terminator = build_sink_terminator(_resolve_trace_sinks(sinks, trace.sink_indices))
            terminator_cache[sink_key] = segment_terminator

        detailed_trace = trace_field_line_detailed(
            trace.seed,
            sample_field,
            settings,
            direction=trace.direction,
            segment_terminator=segment_terminator,
        )
        trace_records.append(
            FieldLineTraceRecord(
                raw_points=detailed_trace.raw_points,
                visible_points=detailed_trace.visible_points,
                stop_reason=detailed_trace.stop_reason,
            )
        )

    return tuple(trace_records)


def _build_direct_field_sampler(
    sources: tuple[MagnetSource, ...],
    options: FieldEvaluationOptions,
):
    def sample_field(point: Vec3) -> Vec3:
        return aggregate_dipole_field_at_point(point, sources, soften_radius=options.soften_radius)

    return sample_field


def _chunked(items: tuple[FieldLineTraceSeed, ...], chunk_size: int) -> tuple[tuple[FieldLineTraceSeed, ...], ...]:
    return tuple(items[index : index + chunk_size] for index in range(0, len(items), chunk_size))


def _default_chunk_size(seed_count: int, max_workers: int) -> int:
    """Choose a chunk size that keeps a little load-balancing headroom."""
    return max(1, math.ceil(seed_count / max(max_workers * 2, 1)))


def _segment_sphere_intersection(
    start: Vec3,
    end: Vec3,
    center: Vec3,
    radius: float,
) -> tuple[float, Vec3] | None:
    """Return the first intersection between a line segment and a sphere."""
    direction = subtract(end, start)
    offset = subtract(start, center)
    a = dot(direction, direction)
    if a <= 1.0e-12:
        return None

    b = 2.0 * dot(offset, direction)
    c = dot(offset, offset) - radius * radius
    discriminant = b * b - 4.0 * a * c
    if discriminant < 0.0:
        return None

    sqrt_discriminant = math.sqrt(discriminant)
    candidates = [
        (-b - sqrt_discriminant) / (2.0 * a),
        (-b + sqrt_discriminant) / (2.0 * a),
    ]
    valid_candidates = [candidate for candidate in candidates if 0.0 <= candidate <= 1.0]
    if not valid_candidates:
        return None

    hit_t = min(valid_candidates)
    hit_point = add(start, scale(direction, hit_t))
    return hit_t, hit_point


def _resolve_trace_sinks(
    sinks: tuple[FieldLineSink, ...],
    sink_indices: tuple[int, ...] | None,
) -> tuple[FieldLineSink, ...]:
    """Return the sinks active for one trace."""
    if sink_indices is None:
        return sinks

    return tuple(sinks[index] for index in sink_indices)
