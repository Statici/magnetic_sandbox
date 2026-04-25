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
- an optional adaptive backend that can route large uncached trace requests to
  a GPU provider while keeping CPU fallback and future provider portability
  across direct, tiled, and epoch-compacted CuPy strategies
"""

from __future__ import annotations

import math
import warnings
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from dataclasses import dataclass, field
from time import perf_counter
from typing import Any, Protocol

import numpy

from .backend import FieldEvaluationOptions
from .dipole import MU0_OVER_4PI, aggregate_dipole_field_at_point
from .field_lines import (
    FieldLineTraceStopReason,
    TraceSegmentTerminator,
    trace_field_line_detailed,
)
from .math import Vec3, add, dot, scale, subtract
from .models import FieldLineSettings, IntegratorMode, MagnetSource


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
    source_index: int | None = None
    pole: str | None = None
    ring_index: int | None = None
    seed_index: int | None = None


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
    gpu_request_count: int = 0
    cpu_request_count: int = 0
    gpu_available: bool = False
    gpu_unavailable_reason: str | None = None
    gpu_dispatch_reason: str | None = None
    provider_name: str | None = None
    total_trace_time_ms: float = 0.0
    cpu_trace_time_ms: float = 0.0
    gpu_trace_time_ms: float = 0.0
    gpu_prefix_time_ms: float = 0.0
    cpu_tail_time_ms: float = 0.0
    gpu_finished_trace_count: int = 0
    cpu_finished_trace_count: int = 0
    gpu_sink_trace_count: int = 0
    cpu_sink_trace_count: int = 0
    gpu_completed_trace_count: int = 0
    cpu_survivor_trace_count: int = 0
    provider_metrics: dict[str, Any] = field(default_factory=dict)
    backend_name: str = "FieldLineTraceBackend"


class FieldLineTraceBackend(Protocol):
    """Protocol implemented by backends that trace complete field-line jobs."""

    def trace_field_lines(self, request: FieldLineTraceRequest) -> FieldLineTraceResult:
        """Return one completed polyline for each input seed."""


class FieldLineTraceProvider(Protocol):
    """Protocol for optional accelerator providers used behind a trace backend."""

    provider_name: str

    def is_available(self) -> bool:
        """Return whether this provider can execute requests on the current host."""

    def trace_field_lines(self, request: FieldLineTraceRequest) -> FieldLineTraceResult:
        """Execute one complete-trace request through the provider."""


@dataclass(frozen=True)
class _PackedDipoleSources:
    """GPU-friendly structure-of-arrays source packing for dipole tracing."""

    position_x: object
    position_y: object
    position_z: object
    moment_x: object
    moment_y: object
    moment_z: object


@dataclass(frozen=True)
class _PackedSinkSet:
    """Flat sink arrays used by the CuPy trace provider."""

    center_x: object
    center_y: object
    center_z: object
    radius: object


@dataclass(frozen=True)
class _PartialFieldLineTraceRecord:
    """Internal partial trace record used by the hybrid GPU-prefix backend."""

    raw_points: tuple[Vec3, ...]
    visible_points: tuple[Vec3, ...]
    stop_reason: FieldLineTraceStopReason
    finished: bool


@dataclass(frozen=True)
class _OverlapTraceDescriptor:
    """Scheduling features derived from one partially traced survivor."""

    trace_index: int
    current_step_count: int
    remaining_step_budget: int
    mean_turn_angle: float
    turn_angle_variance: float
    field_magnitude: float
    field_magnitude_trend: float
    curvature_estimate: float
    sink_approach_score: float
    current_sink_distance: float
    predicted_remaining_steps: float
    source_index: int | None
    pole: str | None
    ring_index: int | None
    seed_index: int | None
    neighborhood_prior_steps: float | None
    neighborhood_span: int


@dataclass
class _DynamicOverlapTraceState:
    """Mutable per-trace state for the dynamic CPU/GPU overlap scheduler."""

    trace: FieldLineTraceSeed
    raw_points: tuple[Vec3, ...]
    visible_points: tuple[Vec3, ...]
    remaining_steps: int
    stop_reason: FieldLineTraceStopReason | None = None
    finished: bool = False
    poor_shrinkage_count: int = 0
    last_assignment: str | None = None
    checkpoint_count: int = 0

    @property
    def current_seed(self) -> Vec3:
        return self.raw_points[-1]

    @property
    def current_step_count(self) -> int:
        return max(0, len(self.raw_points) - 1)


@dataclass(frozen=True)
class _BucketedOverlapAssignments:
    """Partitioned survivors for one overlap checkpoint."""

    gpu_finishing: tuple[int, ...] = ()
    gpu_dense: tuple[int, ...] = ()
    cpu_sparse_long_tail: tuple[int, ...] = ()
    defer_rebucket: tuple[int, ...] = ()
    gpu_dense_spread: float = 0.0
    gpu_dense_mean_predicted_remaining: float = 0.0


@dataclass(frozen=True)
class _LimitedOverlapAssignments:
    """Checkpoint assignments after capping CPU long-tail handoff volume."""

    gpu_indices: tuple[int, ...] = ()
    cpu_indices: tuple[int, ...] = ()
    cpu_candidate_count: int = 0
    cpu_overflow_to_gpu_count: int = 0
    gpu_finishing_count: int = 0
    gpu_dense_count: int = 0
    no_gpu_dense_bucket: bool = False


_TRACE_STOP_REASON_MAX_STEPS = 0
_TRACE_STOP_REASON_SINK = 1

_CUDA_TRACE_KERNEL_THREADS = 256
_CUDA_COOPERATIVE_BLOCK_THREADS = 128
_CUDA_COOPERATIVE_WARP_SIZE = 32
_CUDA_COOPERATIVE_TRACES_PER_BLOCK = _CUDA_COOPERATIVE_BLOCK_THREADS // _CUDA_COOPERATIVE_WARP_SIZE
_CUDA_FIELD_KERNEL_CACHE: dict[tuple[str, str], Any] = {}
_CUDA_COOPERATIVE_FIELD_KERNEL_CACHE: dict[tuple[str, str, int], Any] = {}
_CUDA_SINK_KERNEL_CACHE: dict[tuple[str, str], Any] = {}


class DirectFieldLineTraceBackend:
    """Reference backend that traces complete lines in-process."""

    def __init__(self) -> None:
        self._stats = FieldLineTraceStats(backend_name=type(self).__name__)

    def trace_field_lines(self, request: FieldLineTraceRequest) -> FieldLineTraceResult:
        trace_start = perf_counter()
        trace_records = _trace_seed_batch(
            request.traces,
            request.sources,
            request.settings,
            request.options,
            request.sinks,
        )
        elapsed_ms = (perf_counter() - trace_start) * 1000.0
        self._record_request(
            seed_count=len(request.traces),
            chunk_count=1,
            parallel=False,
            trace_time_ms=elapsed_ms,
            cpu_time_ms=elapsed_ms,
            cpu_finished_trace_count=len(trace_records),
            cpu_sink_trace_count=_count_sink_traces(trace_records),
        )
        return FieldLineTraceResult(
            traces=trace_records
        )

    def reset_debug_stats(self) -> None:
        self._stats = FieldLineTraceStats(backend_name=type(self).__name__)

    def get_debug_stats(self) -> FieldLineTraceStats:
        return self._stats

    def _record_request(
        self,
        seed_count: int,
        chunk_count: int,
        parallel: bool,
        trace_time_ms: float,
        cpu_time_ms: float,
        cpu_finished_trace_count: int,
        cpu_sink_trace_count: int,
    ) -> None:
        self._stats = FieldLineTraceStats(
            request_count=self._stats.request_count + 1,
            seed_count=self._stats.seed_count + seed_count,
            completed_trace_count=self._stats.completed_trace_count + seed_count,
            worker_count=1,
            chunk_count=self._stats.chunk_count + chunk_count,
            parallel_request_count=self._stats.parallel_request_count + (1 if parallel else 0),
            fallback_request_count=self._stats.fallback_request_count,
            parallel_available=True,
            cpu_request_count=self._stats.cpu_request_count + 1,
            total_trace_time_ms=self._stats.total_trace_time_ms + trace_time_ms,
            cpu_trace_time_ms=self._stats.cpu_trace_time_ms + cpu_time_ms,
            cpu_finished_trace_count=self._stats.cpu_finished_trace_count + cpu_finished_trace_count,
            cpu_sink_trace_count=self._stats.cpu_sink_trace_count + cpu_sink_trace_count,
            backend_name=type(self).__name__,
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
        self._stats = FieldLineTraceStats(worker_count=self.max_workers, backend_name=type(self).__name__)

    def trace_field_lines(self, request: FieldLineTraceRequest) -> FieldLineTraceResult:
        seed_count = len(request.traces)
        if seed_count == 0:
            self._record_request(
                seed_count=0,
                chunk_count=0,
                parallel=False,
                trace_time_ms=0.0,
                cpu_time_ms=0.0,
                cpu_finished_trace_count=0,
                cpu_sink_trace_count=0,
            )
            return FieldLineTraceResult(traces=())

        if self.max_workers <= 1 or self._parallel_unavailable:
            trace_start = perf_counter()
            trace_records = _trace_seed_batch(
                request.traces,
                request.sources,
                request.settings,
                request.options,
                request.sinks,
            )
            elapsed_ms = (perf_counter() - trace_start) * 1000.0
            self._record_request(
                seed_count=seed_count,
                chunk_count=1,
                parallel=False,
                trace_time_ms=elapsed_ms,
                cpu_time_ms=elapsed_ms,
                cpu_finished_trace_count=len(trace_records),
                cpu_sink_trace_count=_count_sink_traces(trace_records),
            )
            if self._parallel_unavailable:
                self._record_fallback()
            return FieldLineTraceResult(traces=trace_records)

        try:
            executor = self._ensure_executor()
        except (OSError, PermissionError):
            self._parallel_unavailable = True
            trace_start = perf_counter()
            trace_records = _trace_seed_batch(
                request.traces,
                request.sources,
                request.settings,
                request.options,
                request.sinks,
            )
            elapsed_ms = (perf_counter() - trace_start) * 1000.0
            self._record_request(
                seed_count=seed_count,
                chunk_count=1,
                parallel=False,
                trace_time_ms=elapsed_ms,
                cpu_time_ms=elapsed_ms,
                cpu_finished_trace_count=len(trace_records),
                cpu_sink_trace_count=_count_sink_traces(trace_records),
            )
            self._record_fallback()
            return FieldLineTraceResult(traces=trace_records)

        resolved_chunk_size = self.chunk_size or _default_chunk_size(seed_count, self.max_workers)
        trace_chunks = tuple(_chunked(request.traces, resolved_chunk_size))
        trace_start = perf_counter()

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
            trace_start = perf_counter()
            fallback_records = _trace_seed_batch(
                request.traces,
                request.sources,
                request.settings,
                request.options,
                request.sinks,
            )
            elapsed_ms = (perf_counter() - trace_start) * 1000.0
            self._record_request(
                seed_count=seed_count,
                chunk_count=1,
                parallel=False,
                trace_time_ms=elapsed_ms,
                cpu_time_ms=elapsed_ms,
                cpu_finished_trace_count=len(fallback_records),
                cpu_sink_trace_count=_count_sink_traces(fallback_records),
            )
            self._record_fallback()
            return FieldLineTraceResult(traces=fallback_records)

        elapsed_ms = (perf_counter() - trace_start) * 1000.0
        self._record_request(
            seed_count=seed_count,
            chunk_count=len(trace_chunks),
            parallel=True,
            trace_time_ms=elapsed_ms,
            cpu_time_ms=elapsed_ms,
            cpu_finished_trace_count=len(trace_records),
            cpu_sink_trace_count=_count_sink_traces(trace_records),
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
            backend_name=type(self).__name__,
        )

    def get_debug_stats(self) -> FieldLineTraceStats:
        return self._stats

    def _ensure_executor(self) -> ProcessPoolExecutor:
        if self._executor is None:
            self._executor = ProcessPoolExecutor(max_workers=self.max_workers)
        return self._executor

    def _record_request(
        self,
        seed_count: int,
        chunk_count: int,
        parallel: bool,
        trace_time_ms: float,
        cpu_time_ms: float,
        cpu_finished_trace_count: int,
        cpu_sink_trace_count: int,
    ) -> None:
        self._stats = FieldLineTraceStats(
            request_count=self._stats.request_count + 1,
            seed_count=self._stats.seed_count + seed_count,
            completed_trace_count=self._stats.completed_trace_count + seed_count,
            worker_count=self.max_workers,
            chunk_count=self._stats.chunk_count + chunk_count,
            parallel_request_count=self._stats.parallel_request_count + (1 if parallel else 0),
            fallback_request_count=self._stats.fallback_request_count,
            parallel_available=not self._parallel_unavailable,
            cpu_request_count=self._stats.cpu_request_count + 1,
            total_trace_time_ms=self._stats.total_trace_time_ms + trace_time_ms,
            cpu_trace_time_ms=self._stats.cpu_trace_time_ms + cpu_time_ms,
            cpu_finished_trace_count=self._stats.cpu_finished_trace_count + cpu_finished_trace_count,
            cpu_sink_trace_count=self._stats.cpu_sink_trace_count + cpu_sink_trace_count,
            backend_name=type(self).__name__,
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
            cpu_request_count=self._stats.cpu_request_count,
            total_trace_time_ms=self._stats.total_trace_time_ms,
            cpu_trace_time_ms=self._stats.cpu_trace_time_ms,
            cpu_finished_trace_count=self._stats.cpu_finished_trace_count,
            cpu_sink_trace_count=self._stats.cpu_sink_trace_count,
            backend_name=type(self).__name__,
        )


class AdaptiveFieldLineTraceBackend:
    """Route complete-trace jobs between CPU and an optional GPU provider.

    This backend is intentionally conservative. The current GPU provider is a
    direct dipole sampler family with trace-parallel, tiled, and
    epoch-compacted strategies. It still works best when there are many
    uncached traces to advance; smaller jobs or requests that do not fit the
    current provider heuristics stay on the CPU backend.
    """

    def __init__(
        self,
        cpu_backend: FieldLineTraceBackend,
        gpu_provider: FieldLineTraceProvider | None = None,
        acceleration_mode: str = "AUTO",
        min_gpu_traces: int = 128,
        min_gpu_step_samples: int = 8_192,
        max_gpu_point_buffer_bytes: int = 768 * 1024 * 1024,
    ) -> None:
        self.cpu_backend = cpu_backend
        self.gpu_provider = gpu_provider
        self.acceleration_mode = acceleration_mode
        self.min_gpu_traces = max(1, int(min_gpu_traces))
        self.min_gpu_step_samples = max(1, int(min_gpu_step_samples))
        self.max_gpu_point_buffer_bytes = max(1, int(max_gpu_point_buffer_bytes))
        self._gpu_failed = False
        self._gpu_failure_reason: str | None = None
        self._gpu_dispatch_reason: str | None = None
        self._request_count = 0
        self._seed_count = 0
        self._completed_trace_count = 0
        self._gpu_request_count = 0
        self._cpu_request_count = 0
        self._fallback_request_count = 0
        self._total_trace_time_ms = 0.0
        self._cpu_trace_time_ms = 0.0
        self._gpu_trace_time_ms = 0.0
        self._gpu_prefix_time_ms = 0.0
        self._cpu_tail_time_ms = 0.0
        self._gpu_finished_trace_count = 0
        self._cpu_finished_trace_count = 0
        self._gpu_sink_trace_count = 0
        self._cpu_sink_trace_count = 0
        self._gpu_completed_trace_count = 0
        self._cpu_survivor_trace_count = 0
        self._provider_metrics: dict[str, Any] = {}

    @property
    def max_workers(self) -> int:
        return int(getattr(self.cpu_backend, "max_workers", 1))

    def trace_field_lines(self, request: FieldLineTraceRequest) -> FieldLineTraceResult:
        seed_count = len(request.traces)
        request_start = perf_counter()
        self._request_count += 1
        self._seed_count += seed_count

        if seed_count == 0:
            self._completed_trace_count += 0
            return FieldLineTraceResult(traces=())

        should_use_gpu, dispatch_reason = self._should_use_gpu(request)
        self._gpu_dispatch_reason = dispatch_reason
        if should_use_gpu:
            assert self.gpu_provider is not None
            try:
                gpu_start = perf_counter()
                result = self.gpu_provider.trace_field_lines(request)
                gpu_elapsed_ms = (perf_counter() - gpu_start) * 1000.0
                self._gpu_request_count += 1
                self._completed_trace_count += len(result.traces)
                self._gpu_trace_time_ms += gpu_elapsed_ms
                self._total_trace_time_ms += (perf_counter() - request_start) * 1000.0
                self._gpu_finished_trace_count += len(result.traces)
                self._gpu_sink_trace_count += _count_sink_traces(result.traces)
                self._gpu_completed_trace_count += len(result.traces)
                get_provider_metrics = getattr(self.gpu_provider, "get_last_trace_metrics", None)
                if callable(get_provider_metrics):
                    self._provider_metrics = _merge_provider_metrics(
                        self._provider_metrics,
                        dict(get_provider_metrics()),
                    )
                self._gpu_dispatch_reason = (
                    f"GPU selected: {getattr(self.gpu_provider, 'provider_name', 'GPU provider')}."
                )
                return result
            except Exception:
                self._gpu_failed = True
                self._gpu_failure_reason = _format_exception_message()
                self._gpu_dispatch_reason = f"GPU error; fell back to CPU. {self._gpu_failure_reason}"
                self._fallback_request_count += 1

        self._cpu_request_count += 1
        cpu_start = perf_counter()
        result = self.cpu_backend.trace_field_lines(request)
        cpu_elapsed_ms = (perf_counter() - cpu_start) * 1000.0
        self._completed_trace_count += len(result.traces)
        self._cpu_trace_time_ms += cpu_elapsed_ms
        self._cpu_finished_trace_count += len(result.traces)
        self._cpu_sink_trace_count += _count_sink_traces(result.traces)
        self._total_trace_time_ms += (perf_counter() - request_start) * 1000.0
        return result

    def shutdown(self) -> None:
        shutdown = getattr(self.cpu_backend, "shutdown", None)
        if callable(shutdown):
            shutdown()

    def reset_debug_stats(self) -> None:
        self._request_count = 0
        self._seed_count = 0
        self._completed_trace_count = 0
        self._gpu_request_count = 0
        self._cpu_request_count = 0
        self._fallback_request_count = 0
        self._total_trace_time_ms = 0.0
        self._cpu_trace_time_ms = 0.0
        self._gpu_trace_time_ms = 0.0
        self._gpu_prefix_time_ms = 0.0
        self._cpu_tail_time_ms = 0.0
        self._gpu_finished_trace_count = 0
        self._cpu_finished_trace_count = 0
        self._gpu_sink_trace_count = 0
        self._cpu_sink_trace_count = 0
        self._gpu_completed_trace_count = 0
        self._cpu_survivor_trace_count = 0
        self._provider_metrics = {}
        self._gpu_failure_reason = None
        self._gpu_dispatch_reason = None
        reset_cpu_stats = getattr(self.cpu_backend, "reset_debug_stats", None)
        if callable(reset_cpu_stats):
            reset_cpu_stats()

    def get_debug_stats(self) -> FieldLineTraceStats:
        cpu_stats = None
        get_cpu_stats = getattr(self.cpu_backend, "get_debug_stats", None)
        if callable(get_cpu_stats):
            cpu_stats = get_cpu_stats()

        provider_name = getattr(self.gpu_provider, "provider_name", None)
        gpu_available = False
        gpu_unavailable_reason = self._gpu_failure_reason
        if self.gpu_provider is not None and not self._gpu_failed:
            is_available = getattr(self.gpu_provider, "is_available", None)
            if callable(is_available):
                try:
                    gpu_available = bool(is_available())
                    if not gpu_available:
                        gpu_unavailable_reason = getattr(self.gpu_provider, "availability_error", None)
                except Exception:
                    gpu_available = False
                    gpu_unavailable_reason = _format_exception_message()

        return FieldLineTraceStats(
            request_count=self._request_count,
            seed_count=self._seed_count,
            completed_trace_count=self._completed_trace_count,
            worker_count=int(getattr(self.cpu_backend, "max_workers", 1)),
            chunk_count=0 if cpu_stats is None else cpu_stats.chunk_count,
            parallel_request_count=0 if cpu_stats is None else cpu_stats.parallel_request_count,
            fallback_request_count=self._fallback_request_count + (0 if cpu_stats is None else cpu_stats.fallback_request_count),
            parallel_available=True if cpu_stats is None else cpu_stats.parallel_available,
            gpu_request_count=self._gpu_request_count,
            cpu_request_count=self._cpu_request_count,
            gpu_available=gpu_available,
            gpu_unavailable_reason=gpu_unavailable_reason,
            gpu_dispatch_reason=self._gpu_dispatch_reason,
            provider_name=provider_name,
            total_trace_time_ms=self._total_trace_time_ms,
            cpu_trace_time_ms=self._cpu_trace_time_ms,
            gpu_trace_time_ms=self._gpu_trace_time_ms,
            gpu_prefix_time_ms=self._gpu_prefix_time_ms,
            cpu_tail_time_ms=self._cpu_tail_time_ms,
            gpu_finished_trace_count=self._gpu_finished_trace_count,
            cpu_finished_trace_count=self._cpu_finished_trace_count,
            gpu_sink_trace_count=self._gpu_sink_trace_count,
            cpu_sink_trace_count=self._cpu_sink_trace_count,
            gpu_completed_trace_count=self._gpu_completed_trace_count,
            cpu_survivor_trace_count=self._cpu_survivor_trace_count,
            provider_metrics=dict(self._provider_metrics),
            backend_name=type(self).__name__,
        )

    def _should_use_gpu(self, request: FieldLineTraceRequest) -> tuple[bool, str]:
        if self.acceleration_mode == "CPU_ONLY":
            return False, "Acceleration mode is CPU Only."
        if self.gpu_provider is None or self._gpu_failed:
            if self._gpu_failed and self._gpu_failure_reason:
                return False, f"GPU provider disabled after earlier error. {self._gpu_failure_reason}"
            return False, "No GPU provider is configured."
        if not self.gpu_provider.is_available():
            availability_error = getattr(self.gpu_provider, "availability_error", None)
            if availability_error:
                return False, f"GPU provider unavailable. {availability_error}"
            return False, "GPU provider unavailable."
        if not self._request_fits_gpu_memory_budget(request):
            return False, "Request exceeds the current GPU point-buffer budget."
        if self.acceleration_mode == "GPU_PREFERRED":
            return True, "Acceleration mode prefers GPU."

        seed_count = len(request.traces)
        integrator_multiplier = 2 if request.settings.integrator == IntegratorMode.RK2 else 1
        estimated_step_samples = seed_count * max(1, request.settings.max_steps) * integrator_multiplier
        if seed_count < self.min_gpu_traces:
            return False, f"AUTO kept the request on CPU because only {seed_count} traces were uncached."
        if estimated_step_samples < self.min_gpu_step_samples:
            return False, (
                "AUTO kept the request on CPU because the estimated uncached step-sample budget "
                f"({estimated_step_samples}) is below the GPU threshold."
            )
        return True, "AUTO selected GPU from uncached trace workload."

    def _request_fits_gpu_memory_budget(self, request: FieldLineTraceRequest) -> bool:
        trace_count = len(request.traces)
        point_buffer_bytes = trace_count * max(1, request.settings.max_steps + 1) * 3 * 8
        return point_buffer_bytes <= self.max_gpu_point_buffer_bytes


class HybridPrefixFieldLineTraceBackend(AdaptiveFieldLineTraceBackend):
    """Run a short GPU prefix first, then continue only surviving traces on CPU."""

    def __init__(
        self,
        cpu_backend: FieldLineTraceBackend,
        gpu_prefix_provider,
        acceleration_mode: str = "AUTO",
        min_gpu_traces: int = 128,
        min_gpu_step_samples: int = 8_192,
        max_gpu_point_buffer_bytes: int = 768 * 1024 * 1024,
        prefix_step_count: int = 16,
    ) -> None:
        super().__init__(
            cpu_backend=cpu_backend,
            gpu_provider=gpu_prefix_provider,
            acceleration_mode=acceleration_mode,
            min_gpu_traces=min_gpu_traces,
            min_gpu_step_samples=min_gpu_step_samples,
            max_gpu_point_buffer_bytes=max_gpu_point_buffer_bytes,
        )
        self.gpu_prefix_provider = gpu_prefix_provider
        self.prefix_step_count = max(1, int(prefix_step_count))

    def trace_field_lines(self, request: FieldLineTraceRequest) -> FieldLineTraceResult:
        seed_count = len(request.traces)
        request_start = perf_counter()
        self._request_count += 1
        self._seed_count += seed_count

        if seed_count == 0:
            return FieldLineTraceResult(traces=())

        should_use_gpu, dispatch_reason = self._should_use_gpu(request)
        self._gpu_dispatch_reason = dispatch_reason
        if should_use_gpu:
            try:
                gpu_prefix_start = perf_counter()
                prefix_records = self.gpu_prefix_provider.trace_field_lines_prefix(
                    request,
                    prefix_step_count=min(self.prefix_step_count, max(0, request.settings.max_steps)),
                )
                gpu_prefix_elapsed_ms = (perf_counter() - gpu_prefix_start) * 1000.0
                self._gpu_request_count += 1
                self._gpu_prefix_time_ms += gpu_prefix_elapsed_ms
                self._gpu_trace_time_ms += gpu_prefix_elapsed_ms
                get_provider_metrics = getattr(self.gpu_prefix_provider, "get_last_trace_metrics", None)
                if callable(get_provider_metrics):
                    self._provider_metrics = _merge_provider_metrics(
                        self._provider_metrics,
                        dict(get_provider_metrics()),
                    )
                completed_records: list[FieldLineTraceRecord | None] = [None] * len(request.traces)
                survivor_groups: dict[int, list[tuple[int, _PartialFieldLineTraceRecord, FieldLineTraceSeed]]] = {}
                gpu_completed_count = 0

                for trace_index, (trace, prefix_record) in enumerate(zip(request.traces, prefix_records, strict=True)):
                    if prefix_record.finished:
                        completed_records[trace_index] = FieldLineTraceRecord(
                            raw_points=prefix_record.raw_points,
                            visible_points=prefix_record.visible_points,
                            stop_reason=prefix_record.stop_reason,
                        )
                        gpu_completed_count += 1
                        continue

                    remaining_steps = max(0, request.settings.max_steps - max(0, len(prefix_record.raw_points) - 1))
                    if remaining_steps <= 0:
                        completed_records[trace_index] = FieldLineTraceRecord(
                            raw_points=prefix_record.raw_points,
                            visible_points=prefix_record.visible_points,
                            stop_reason=FieldLineTraceStopReason.MAX_STEPS,
                        )
                        gpu_completed_count += 1
                        continue

                    continuation_trace = FieldLineTraceSeed(
                        seed=prefix_record.raw_points[-1],
                        direction=trace.direction,
                        sink_indices=trace.sink_indices,
                    )
                    survivor_groups.setdefault(remaining_steps, []).append(
                        (trace_index, prefix_record, continuation_trace)
                    )

                cpu_survivor_count = sum(len(group) for group in survivor_groups.values())
                gpu_sink_count = sum(
                    1
                    for prefix_record in prefix_records
                    if prefix_record.finished and prefix_record.stop_reason == FieldLineTraceStopReason.SINK
                )
                self._gpu_completed_trace_count += gpu_completed_count
                self._gpu_finished_trace_count += gpu_completed_count
                self._gpu_sink_trace_count += gpu_sink_count
                self._cpu_survivor_trace_count += cpu_survivor_count

                for remaining_steps, group in survivor_groups.items():
                    self._cpu_request_count += 1
                    tail_settings = FieldLineSettings(
                        step_size=request.settings.step_size,
                        max_steps=remaining_steps,
                        min_field_strength=request.settings.min_field_strength,
                        integrator=request.settings.integrator,
                    )
                    tail_request = FieldLineTraceRequest(
                        traces=tuple(item[2] for item in group),
                        sources=request.sources,
                        settings=tail_settings,
                        options=request.options,
                        sinks=request.sinks,
                    )
                    cpu_tail_start = perf_counter()
                    tail_result = self.cpu_backend.trace_field_lines(tail_request)
                    cpu_tail_elapsed_ms = (perf_counter() - cpu_tail_start) * 1000.0
                    self._cpu_tail_time_ms += cpu_tail_elapsed_ms
                    self._cpu_trace_time_ms += cpu_tail_elapsed_ms
                    self._cpu_finished_trace_count += len(tail_result.traces)
                    self._cpu_sink_trace_count += _count_sink_traces(tail_result.traces)
                    for (trace_index, prefix_record, _continuation_trace), tail_record in zip(
                        group,
                        tail_result.traces,
                        strict=True,
                    ):
                        completed_records[trace_index] = _merge_prefix_and_tail_trace_records(
                            prefix_record,
                            tail_record,
                        )

                if any(record is None for record in completed_records):
                    raise RuntimeError("Hybrid trace backend failed to populate every trace result")

                self._completed_trace_count += len(completed_records)
                self._total_trace_time_ms += (perf_counter() - request_start) * 1000.0
                if cpu_survivor_count > 0:
                    self._gpu_dispatch_reason = (
                        "Hybrid used GPU prefix "
                        f"({min(self.prefix_step_count, max(0, request.settings.max_steps))} steps) to finish "
                        f"{gpu_completed_count} traces and handed {cpu_survivor_count} survivors to the CPU tail."
                    )
                else:
                    self._gpu_dispatch_reason = (
                        "Hybrid used GPU prefix "
                        f"({min(self.prefix_step_count, max(0, request.settings.max_steps))} steps) and finished every trace on GPU."
                    )
                return FieldLineTraceResult(traces=tuple(completed_records))  # type: ignore[arg-type]
            except Exception:
                self._gpu_failed = True
                self._gpu_failure_reason = _format_exception_message()
                self._gpu_dispatch_reason = f"GPU error; fell back to CPU. {self._gpu_failure_reason}"
                self._fallback_request_count += 1

        self._cpu_request_count += 1
        cpu_start = perf_counter()
        result = self.cpu_backend.trace_field_lines(request)
        cpu_elapsed_ms = (perf_counter() - cpu_start) * 1000.0
        self._completed_trace_count += len(result.traces)
        self._cpu_trace_time_ms += cpu_elapsed_ms
        self._cpu_finished_trace_count += len(result.traces)
        self._cpu_sink_trace_count += _count_sink_traces(result.traces)
        self._total_trace_time_ms += (perf_counter() - request_start) * 1000.0
        return result


class DynamicOverlapFieldLineTraceBackend(AdaptiveFieldLineTraceBackend):
    """Dynamically rebalance survivors between GPU checkpoints and CPU tails."""

    def __init__(
        self,
        cpu_backend: FieldLineTraceBackend,
        gpu_prefix_provider,
        acceleration_mode: str = "AUTO",
        min_gpu_traces: int = 128,
        min_gpu_step_samples: int = 8_192,
        max_gpu_point_buffer_bytes: int = 768 * 1024 * 1024,
        warmup_prefix_steps: int = 8,
        checkpoint_step_count: int = 16,
        gpu_overlap_min_bucket_traces: int = 128,
        gpu_overlap_max_bucket_spread: float = 0.45,
        gpu_overlap_sink_finish_score_threshold: float = 0.75,
        gpu_overlap_long_tail_checkpoint_limit: int = 4,
        gpu_overlap_cpu_reserve_threads: int = 2,
        gpu_overlap_cpu_assignment_multiplier: int = 2,
        gpu_overlap_enable_neighbor_priors: bool = True,
        gpu_overlap_enable_cooperative_kernel: bool = True,
        overlap_cpu_backend: FieldLineTraceBackend | None = None,
    ) -> None:
        super().__init__(
            cpu_backend=cpu_backend,
            gpu_provider=gpu_prefix_provider,
            acceleration_mode=acceleration_mode,
            min_gpu_traces=min_gpu_traces,
            min_gpu_step_samples=min_gpu_step_samples,
            max_gpu_point_buffer_bytes=max_gpu_point_buffer_bytes,
        )
        self.gpu_prefix_provider = gpu_prefix_provider
        self.warmup_prefix_steps = max(1, int(warmup_prefix_steps))
        self.checkpoint_step_count = max(1, int(checkpoint_step_count))
        self.gpu_overlap_min_bucket_traces = max(1, int(gpu_overlap_min_bucket_traces))
        self.gpu_overlap_max_bucket_spread = max(0.0, float(gpu_overlap_max_bucket_spread))
        self.gpu_overlap_sink_finish_score_threshold = float(gpu_overlap_sink_finish_score_threshold)
        self.gpu_overlap_long_tail_checkpoint_limit = max(1, int(gpu_overlap_long_tail_checkpoint_limit))
        self.gpu_overlap_cpu_reserve_threads = max(0, int(gpu_overlap_cpu_reserve_threads))
        self.gpu_overlap_cpu_assignment_multiplier = max(1, int(gpu_overlap_cpu_assignment_multiplier))
        self.gpu_overlap_enable_neighbor_priors = bool(gpu_overlap_enable_neighbor_priors)
        self.gpu_overlap_enable_cooperative_kernel = bool(gpu_overlap_enable_cooperative_kernel)
        self.overlap_cpu_backend = overlap_cpu_backend or self._derive_overlap_cpu_backend(
            cpu_backend=cpu_backend,
            reserve_threads=self.gpu_overlap_cpu_reserve_threads,
        )

    def shutdown(self) -> None:
        super().shutdown()
        if self.overlap_cpu_backend is self.cpu_backend:
            return
        shutdown = getattr(self.overlap_cpu_backend, "shutdown", None)
        if callable(shutdown):
            shutdown()

    def reset_debug_stats(self) -> None:
        super().reset_debug_stats()
        if self.overlap_cpu_backend is self.cpu_backend:
            return
        reset_overlap_stats = getattr(self.overlap_cpu_backend, "reset_debug_stats", None)
        if callable(reset_overlap_stats):
            reset_overlap_stats()

    def trace_field_lines(self, request: FieldLineTraceRequest) -> FieldLineTraceResult:
        seed_count = len(request.traces)
        request_start = perf_counter()
        self._request_count += 1
        self._seed_count += seed_count

        if seed_count == 0:
            return FieldLineTraceResult(traces=())

        should_use_gpu, dispatch_reason = self._should_use_gpu(request)
        self._gpu_dispatch_reason = dispatch_reason
        if should_use_gpu:
            try:
                result = self._trace_with_dynamic_overlap(request, request_start=request_start)
                self._completed_trace_count += len(result.traces)
                self._total_trace_time_ms += (perf_counter() - request_start) * 1000.0
                return result
            except Exception:
                self._gpu_failed = True
                self._gpu_failure_reason = _format_exception_message()
                self._gpu_dispatch_reason = f"GPU error; fell back to CPU. {self._gpu_failure_reason}"
                self._fallback_request_count += 1

        self._cpu_request_count += 1
        cpu_start = perf_counter()
        result = self.cpu_backend.trace_field_lines(request)
        cpu_elapsed_ms = (perf_counter() - cpu_start) * 1000.0
        self._cpu_trace_time_ms += cpu_elapsed_ms
        self._cpu_finished_trace_count += len(result.traces)
        self._cpu_sink_trace_count += _count_sink_traces(result.traces)
        self._completed_trace_count += len(result.traces)
        self._total_trace_time_ms += (perf_counter() - request_start) * 1000.0
        return result

    def _trace_with_dynamic_overlap(
        self,
        request: FieldLineTraceRequest,
        *,
        request_start: float,
    ) -> FieldLineTraceResult:
        warmup_prefix_steps = min(self.warmup_prefix_steps, max(0, request.settings.max_steps))
        overlap_metrics: dict[str, Any] = {
            "overlap_checkpoint_count": 0,
            "overlap_checkpoint_survivor_counts": (),
            "overlap_warmup_trace_count": len(request.traces),
            "overlap_warmup_finished_trace_count": 0,
            "overlap_warmup_survivor_trace_count": 0,
            "overlap_gpu_assignment_counts": (),
            "overlap_cpu_assignment_counts": (),
            "overlap_defer_assignment_counts": (),
            "overlap_gpu_finishing_assignment_counts": (),
            "overlap_gpu_dense_assignment_counts": (),
            "overlap_cpu_candidate_counts": (),
            "overlap_cpu_overflow_to_gpu_counts": (),
            "overlap_no_gpu_dense_bucket_flags": (),
            "overlap_post_warmup_gpu_assignment_count": 0,
            "overlap_post_warmup_cpu_assignment_count": 0,
            "overlap_gpu_finished_trace_counts": (),
            "overlap_cpu_finished_trace_counts": (),
            "overlap_gpu_to_cpu_migration_counts": (),
            "overlap_cpu_to_gpu_migration_counts": (),
            "overlap_bucket_spread_values": (),
            "overlap_bucket_mean_predicted_remaining": (),
            "overlap_bucket_coherence_scores": (),
            "overlap_cpu_worker_cap": int(self._overlap_cpu_worker_cap()),
            "overlap_cpu_assignment_multiplier": self.gpu_overlap_cpu_assignment_multiplier,
            "overlap_neighbor_priors_enabled": self.gpu_overlap_enable_neighbor_priors,
            "overlap_cooperative_kernel_enabled": self.gpu_overlap_enable_cooperative_kernel,
            "cooperative_kernel_usage_count": 0,
        }
        states: list[_DynamicOverlapTraceState | None] = [None] * len(request.traces)
        warmup_start = perf_counter()
        prefix_records = self.gpu_prefix_provider.trace_field_lines_prefix(
            request,
            prefix_step_count=warmup_prefix_steps,
        )
        warmup_elapsed_ms = (perf_counter() - warmup_start) * 1000.0
        self._gpu_request_count += 1
        self._gpu_trace_time_ms += warmup_elapsed_ms
        self._gpu_prefix_time_ms += warmup_elapsed_ms
        get_provider_metrics = getattr(self.gpu_prefix_provider, "get_last_trace_metrics", None)
        if callable(get_provider_metrics):
            latest_metrics = dict(get_provider_metrics())
            self._provider_metrics = _merge_provider_metrics(
                self._provider_metrics,
                latest_metrics,
            )
            overlap_metrics["cooperative_kernel_usage_count"] = int(
                overlap_metrics.get("cooperative_kernel_usage_count", 0)
            ) + int(latest_metrics.get("cooperative_kernel_usage_count", 0) or 0)

        for trace_index, (trace, prefix_record) in enumerate(zip(request.traces, prefix_records, strict=True)):
            if prefix_record.finished:
                final_record = FieldLineTraceRecord(
                    raw_points=prefix_record.raw_points,
                    visible_points=prefix_record.visible_points,
                    stop_reason=prefix_record.stop_reason,
                )
                states[trace_index] = _DynamicOverlapTraceState(
                    trace=trace,
                    raw_points=final_record.raw_points,
                    visible_points=final_record.visible_points,
                    remaining_steps=0,
                    stop_reason=final_record.stop_reason,
                    finished=True,
                    last_assignment="GPU_WARMUP",
                )
                self._gpu_finished_trace_count += 1
                if final_record.stop_reason == FieldLineTraceStopReason.SINK:
                    self._gpu_sink_trace_count += 1
                self._gpu_completed_trace_count += 1
                continue

            remaining_steps = max(0, request.settings.max_steps - max(0, len(prefix_record.raw_points) - 1))
            states[trace_index] = _DynamicOverlapTraceState(
                trace=trace,
                raw_points=prefix_record.raw_points,
                visible_points=prefix_record.visible_points,
                remaining_steps=remaining_steps,
                finished=False,
                last_assignment="GPU_WARMUP",
                checkpoint_count=1 if warmup_prefix_steps > 0 else 0,
            )

        survivor_indices = tuple(
            trace_index
            for trace_index, state in enumerate(states)
            if state is not None and not state.finished and state.remaining_steps > 0
        )
        overlap_metrics["overlap_checkpoint_survivor_counts"] = tuple(
            list(overlap_metrics["overlap_checkpoint_survivor_counts"]) + [len(survivor_indices)]
        )
        overlap_metrics["overlap_warmup_finished_trace_count"] = self._gpu_finished_trace_count
        overlap_metrics["overlap_warmup_survivor_trace_count"] = len(survivor_indices)
        checkpoint_index = 0

        while survivor_indices:
            checkpoint_index += 1
            descriptors = _build_overlap_descriptors(
                survivor_indices=survivor_indices,
                states=states,
                request=request,
                use_neighbor_priors=self.gpu_overlap_enable_neighbor_priors,
            )
            assignments = _bucket_overlap_descriptors(
                descriptors=descriptors,
                states=states,
                min_bucket_traces=self.gpu_overlap_min_bucket_traces,
                max_bucket_spread=self.gpu_overlap_max_bucket_spread,
                sink_finish_score_threshold=self.gpu_overlap_sink_finish_score_threshold,
                checkpoint_step_count=self.checkpoint_step_count,
                long_tail_checkpoint_limit=self.gpu_overlap_long_tail_checkpoint_limit,
            )
            limited_assignments = _limit_cpu_overlap_assignments(
                assignments=assignments,
                descriptors=descriptors,
                states=states,
                cpu_assignment_cap=self._overlap_cpu_assignment_cap(),
            )
            gpu_indices = limited_assignments.gpu_indices
            cpu_indices = limited_assignments.cpu_indices
            overlap_metrics["overlap_checkpoint_count"] = checkpoint_index
            overlap_metrics["overlap_gpu_assignment_counts"] = tuple(
                list(overlap_metrics["overlap_gpu_assignment_counts"]) + [len(gpu_indices)]
            )
            overlap_metrics["overlap_cpu_assignment_counts"] = tuple(
                list(overlap_metrics["overlap_cpu_assignment_counts"]) + [len(cpu_indices)]
            )
            overlap_metrics["overlap_defer_assignment_counts"] = tuple(
                list(overlap_metrics["overlap_defer_assignment_counts"]) + [len(assignments.defer_rebucket)]
            )
            overlap_metrics["overlap_gpu_finishing_assignment_counts"] = tuple(
                list(overlap_metrics["overlap_gpu_finishing_assignment_counts"])
                + [limited_assignments.gpu_finishing_count]
            )
            overlap_metrics["overlap_gpu_dense_assignment_counts"] = tuple(
                list(overlap_metrics["overlap_gpu_dense_assignment_counts"])
                + [limited_assignments.gpu_dense_count]
            )
            overlap_metrics["overlap_cpu_candidate_counts"] = tuple(
                list(overlap_metrics["overlap_cpu_candidate_counts"])
                + [limited_assignments.cpu_candidate_count]
            )
            overlap_metrics["overlap_cpu_overflow_to_gpu_counts"] = tuple(
                list(overlap_metrics["overlap_cpu_overflow_to_gpu_counts"])
                + [limited_assignments.cpu_overflow_to_gpu_count]
            )
            overlap_metrics["overlap_no_gpu_dense_bucket_flags"] = tuple(
                list(overlap_metrics["overlap_no_gpu_dense_bucket_flags"])
                + [1 if limited_assignments.no_gpu_dense_bucket else 0]
            )
            if checkpoint_index == 1:
                overlap_metrics["overlap_post_warmup_gpu_assignment_count"] = len(gpu_indices)
                overlap_metrics["overlap_post_warmup_cpu_assignment_count"] = len(cpu_indices)
            self._cpu_survivor_trace_count += len(cpu_indices)
            overlap_metrics["overlap_bucket_spread_values"] = tuple(
                list(overlap_metrics["overlap_bucket_spread_values"]) + [assignments.gpu_dense_spread]
            )
            overlap_metrics["overlap_bucket_mean_predicted_remaining"] = tuple(
                list(overlap_metrics["overlap_bucket_mean_predicted_remaining"])
                + [assignments.gpu_dense_mean_predicted_remaining]
            )
            coherence_score = 0.0 if assignments.gpu_dense_spread <= 0.0 else max(
                0.0,
                1.0 - min(1.0, assignments.gpu_dense_spread),
            )
            overlap_metrics["overlap_bucket_coherence_scores"] = tuple(
                list(overlap_metrics["overlap_bucket_coherence_scores"]) + [coherence_score]
            )

            gpu_to_cpu_migrations = 0
            cpu_to_gpu_migrations = 0
            for trace_index in cpu_indices:
                state = states[trace_index]
                assert state is not None
                if state.last_assignment and state.last_assignment.startswith("GPU"):
                    gpu_to_cpu_migrations += 1
            for trace_index in gpu_indices:
                state = states[trace_index]
                assert state is not None
                if state.last_assignment == "CPU":
                    cpu_to_gpu_migrations += 1
            overlap_metrics["overlap_gpu_to_cpu_migration_counts"] = tuple(
                list(overlap_metrics["overlap_gpu_to_cpu_migration_counts"]) + [gpu_to_cpu_migrations]
            )
            overlap_metrics["overlap_cpu_to_gpu_migration_counts"] = tuple(
                list(overlap_metrics["overlap_cpu_to_gpu_migration_counts"]) + [cpu_to_gpu_migrations]
            )

            cpu_future = None
            executor: ThreadPoolExecutor | None = None
            cpu_group: tuple[int, ...] = ()
            if cpu_indices:
                cpu_group = tuple(cpu_indices)
                grouped_cpu_indices = _group_overlap_indices_by_step_limit(
                    states,
                    cpu_group,
                    requested_step_limit=None,
                )
                self._cpu_request_count += len(grouped_cpu_indices)
                executor = ThreadPoolExecutor(max_workers=1)
                cpu_trace_start = perf_counter()
                cpu_future = executor.submit(
                    _trace_overlap_cpu_groups,
                    self.overlap_cpu_backend,
                    request,
                    states,
                    grouped_cpu_indices,
                )
            else:
                cpu_trace_start = 0.0

            gpu_finished_count = 0
            if gpu_indices:
                for step_limit, grouped_gpu_indices in _group_overlap_indices_by_step_limit(
                    states,
                    tuple(gpu_indices),
                    requested_step_limit=self.checkpoint_step_count,
                ).items():
                    gpu_request = _build_overlap_group_request(
                        request=request,
                        states=states,
                        trace_indices=grouped_gpu_indices,
                        step_limit=step_limit,
                    )
                    gpu_trace_start = perf_counter()
                    partial_gpu_result = self.gpu_prefix_provider.trace_field_lines_prefix(
                        gpu_request,
                        prefix_step_count=step_limit,
                    )
                    gpu_elapsed_ms = (perf_counter() - gpu_trace_start) * 1000.0
                    self._gpu_request_count += 1
                    self._gpu_trace_time_ms += gpu_elapsed_ms
                    self._gpu_prefix_time_ms += gpu_elapsed_ms
                    if callable(get_provider_metrics):
                        latest_metrics = dict(get_provider_metrics())
                        self._provider_metrics = _merge_provider_metrics(
                            self._provider_metrics,
                            latest_metrics,
                        )
                        overlap_metrics["cooperative_kernel_usage_count"] = int(
                            overlap_metrics.get("cooperative_kernel_usage_count", 0)
                        ) + int(latest_metrics.get("cooperative_kernel_usage_count", 0) or 0)
                    finished_in_group = _merge_overlap_gpu_prefix_records(
                        states=states,
                        trace_indices=grouped_gpu_indices,
                        partial_records=partial_gpu_result,
                        poor_shrinkage_limit=self.gpu_overlap_long_tail_checkpoint_limit,
                    )
                    gpu_finished_count += finished_in_group
                    self._gpu_finished_trace_count += finished_in_group
                    self._gpu_completed_trace_count += finished_in_group
                    self._gpu_sink_trace_count += sum(
                        1
                        for partial_record in partial_gpu_result
                        if partial_record.finished and partial_record.stop_reason == FieldLineTraceStopReason.SINK
                    )

            cpu_finished_count = 0
            if cpu_future is not None:
                assert executor is not None
                cpu_groups = cpu_future.result()
                cpu_elapsed_ms = (perf_counter() - cpu_trace_start) * 1000.0
                self._cpu_trace_time_ms += cpu_elapsed_ms
                self._cpu_tail_time_ms += cpu_elapsed_ms
                for grouped_cpu_indices, cpu_result in cpu_groups:
                    cpu_finished_in_group = _merge_overlap_cpu_results(
                        states=states,
                        trace_indices=grouped_cpu_indices,
                        cpu_result=cpu_result,
                    )
                    cpu_finished_count += cpu_finished_in_group
                    self._cpu_finished_trace_count += cpu_finished_in_group
                    self._cpu_sink_trace_count += _count_sink_traces(cpu_result.traces)
                executor.shutdown(wait=True)

            overlap_metrics["overlap_gpu_finished_trace_counts"] = tuple(
                list(overlap_metrics["overlap_gpu_finished_trace_counts"]) + [gpu_finished_count]
            )
            overlap_metrics["overlap_cpu_finished_trace_counts"] = tuple(
                list(overlap_metrics["overlap_cpu_finished_trace_counts"]) + [cpu_finished_count]
            )
            survivor_indices = tuple(
                trace_index
                for trace_index, state in enumerate(states)
                if state is not None and not state.finished and state.remaining_steps > 0
            )
            overlap_metrics["overlap_checkpoint_survivor_counts"] = tuple(
                list(overlap_metrics["overlap_checkpoint_survivor_counts"]) + [len(survivor_indices)]
            )

        self._provider_metrics = _merge_provider_metrics(self._provider_metrics, overlap_metrics)
        self._gpu_dispatch_reason = (
            "Dynamic overlap used GPU warmup/checkpoints and concurrent CPU tails for long-tail survivors."
        )
        final_records = tuple(
            _final_record_from_overlap_state(state)
            for state in states
            if state is not None
        )
        return FieldLineTraceResult(traces=final_records)

    def _derive_overlap_cpu_backend(
        self,
        *,
        cpu_backend: FieldLineTraceBackend,
        reserve_threads: int,
    ) -> FieldLineTraceBackend:
        if not isinstance(cpu_backend, ParallelFieldLineTraceBackend):
            return cpu_backend
        configured_workers = max(1, int(cpu_backend.max_workers))
        if configured_workers <= 2:
            overlap_workers = 1
        else:
            overlap_workers = max(1, configured_workers - max(0, reserve_threads))
        return ParallelFieldLineTraceBackend(
            max_workers=overlap_workers,
            chunk_size=cpu_backend.chunk_size,
        )

    def _overlap_cpu_worker_cap(self) -> int:
        return int(getattr(self.overlap_cpu_backend, "max_workers", 1))

    def _overlap_cpu_assignment_cap(self) -> int:
        return max(1, self._overlap_cpu_worker_cap() * self.gpu_overlap_cpu_assignment_multiplier)


class _BaseCuPyFieldLineTraceProvider:
    """Shared CuPy trace provider logic for different field-summation strategies.

    The first GPU milestone keeps Python in charge of request orchestration and
    result marshaling, but it evaluates whole active trace frontiers on the GPU
    step-by-step. Subclasses vary only in how they aggregate magnet
    contributions for each active frontier.
    """

    provider_name = "CuPyCUDA.Base"

    def __init__(self, dtype_name: str = "float32") -> None:
        self.dtype_name = dtype_name
        self._cupy = None
        self._cupyx = None
        self._availability_checked = False
        self._available = False
        self._availability_error: str | None = None
        self._last_trace_metrics: dict[str, Any] = {}

    def is_available(self) -> bool:
        if self._availability_checked:
            return self._available

        try:
            cupy = self._import_cupy()
            device_count = int(cupy.cuda.runtime.getDeviceCount())
            self._available = device_count > 0
            self._availability_error = None if self._available else "CuPy imported successfully, but no CUDA devices were reported."
        except Exception:
            self._available = False
            self._availability_error = _format_exception_message()
        self._availability_checked = True
        return self._available

    @property
    def availability_error(self) -> str | None:
        return self._availability_error

    def get_last_trace_metrics(self) -> dict[str, Any]:
        """Return the latest provider-side execution metrics."""
        return dict(self._last_trace_metrics)

    def _add_metric_value(self, key: str, value: float | int) -> None:
        """Accumulate one numeric provider metric."""
        existing = self._last_trace_metrics.get(key)
        if existing is None:
            self._last_trace_metrics[key] = value
            return
        self._last_trace_metrics[key] = existing + value

    def _increment_metric(self, key: str, amount: int = 1) -> None:
        """Increment one integer provider metric."""
        self._last_trace_metrics[key] = int(self._last_trace_metrics.get(key, 0) or 0) + int(amount)

    def _record_timed_stage(self, key: str, start: float) -> None:
        """Accumulate elapsed wall time for one provider-side stage."""
        self._add_metric_value(key, (perf_counter() - start) * 1000.0)

    def trace_field_lines(self, request: FieldLineTraceRequest) -> FieldLineTraceResult:
        trace_start = perf_counter()
        self._begin_execution_metrics(request=request)
        import_start = perf_counter()
        cupy = self._import_cupy()
        self._record_timed_stage("cupy_import_ms", import_start)
        dtype = getattr(cupy, self.dtype_name)
        packed_sources = self._pack_sources(cupy, request.sources, dtype=dtype)
        records_by_index: list[FieldLineTraceRecord | None] = [None] * len(request.traces)

        grouped_indices: dict[tuple[int, ...], list[int]] = {}
        for trace_index, trace in enumerate(request.traces):
            sink_key = tuple(range(len(request.sinks))) if trace.sink_indices is None else tuple(trace.sink_indices)
            grouped_indices.setdefault(sink_key, []).append(trace_index)

        for sink_key, trace_indices in grouped_indices.items():
            active_sinks = tuple(request.sinks[index] for index in sink_key)
            packed_sinks = self._pack_sinks(cupy, active_sinks, dtype=dtype)
            traces = tuple(request.traces[index] for index in trace_indices)
            group_records = self._trace_trace_group(
                cupy=cupy,
                traces=traces,
                packed_sources=packed_sources,
                packed_sinks=packed_sinks,
                settings=request.settings,
                soften_radius=request.options.soften_radius,
                dtype=dtype,
            )
            for trace_index, record in zip(trace_indices, group_records, strict=True):
                records_by_index[trace_index] = record

        if any(record is None for record in records_by_index):
            raise RuntimeError("CuPy trace provider failed to populate every trace result")
        self._finalize_execution_metrics(
            request=request,
            total_trace_time_ms=(perf_counter() - trace_start) * 1000.0,
            sink_group_count=len(grouped_indices),
        )
        return FieldLineTraceResult(traces=tuple(records_by_index))  # type: ignore[arg-type]

    def _begin_execution_metrics(
        self,
        *,
        request: FieldLineTraceRequest,
        prefix_step_count: int | None = None,
    ) -> None:
        self._last_trace_metrics = {
            "provider_name": self.provider_name,
            "trace_count": len(request.traces),
            "source_count": len(request.sources),
            "dtype_name": self.dtype_name,
            "executed_step_count": 0,
            "field_sample_call_count": 0,
            "sink_hit_test_count": 0,
            "device_sync_count": 0,
            "point_buffer_bytes": 0,
            "device_download_bytes": 0,
        }
        if prefix_step_count is not None:
            self._last_trace_metrics["prefix_step_count"] = int(prefix_step_count)

    def _finalize_execution_metrics(
        self,
        *,
        request: FieldLineTraceRequest,
        total_trace_time_ms: float,
        sink_group_count: int,
        prefix_step_count: int | None = None,
    ) -> None:
        self._last_trace_metrics.update(
            {
                "provider_name": self.provider_name,
                "trace_count": len(request.traces),
                "source_count": len(request.sources),
                "sink_group_count": int(sink_group_count),
                "total_trace_time_ms": float(total_trace_time_ms),
            }
        )
        if prefix_step_count is not None:
            self._last_trace_metrics["prefix_step_count"] = int(prefix_step_count)

    def _import_cupy(self):
        if self._cupy is not None:
            return self._cupy

        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", message="CUDA path could not be detected.*")
            import cupy

        self._cupy = cupy
        return cupy

    def _import_cupyx(self):
        if self._cupyx is not None:
            return self._cupyx

        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", message="CUDA path could not be detected.*")
            import cupyx

        self._cupyx = cupyx
        return cupyx

    def _pack_sources(self, cupy, sources: tuple[MagnetSource, ...], dtype) -> _PackedDipoleSources:
        pack_start = perf_counter()
        moments = tuple(source.estimated_dipole_moment() for source in sources)
        self._record_timed_stage("source_cpu_pack_ms", pack_start)
        upload_start = perf_counter()
        packed = _PackedDipoleSources(
            position_x=cupy.asarray([source.position[0] for source in sources], dtype=dtype),
            position_y=cupy.asarray([source.position[1] for source in sources], dtype=dtype),
            position_z=cupy.asarray([source.position[2] for source in sources], dtype=dtype),
            moment_x=cupy.asarray([moment[0] for moment in moments], dtype=dtype),
            moment_y=cupy.asarray([moment[1] for moment in moments], dtype=dtype),
            moment_z=cupy.asarray([moment[2] for moment in moments], dtype=dtype),
        )
        self._record_timed_stage("source_upload_ms", upload_start)
        return packed

    def _pack_sinks(self, cupy, sinks: tuple[FieldLineSink, ...], dtype) -> _PackedSinkSet | None:
        if not sinks:
            return None

        pack_start = perf_counter()
        center_x = [sink.center[0] for sink in sinks]
        center_y = [sink.center[1] for sink in sinks]
        center_z = [sink.center[2] for sink in sinks]
        radius = [sink.radius for sink in sinks]
        self._record_timed_stage("sink_cpu_pack_ms", pack_start)
        upload_start = perf_counter()
        packed = _PackedSinkSet(
            center_x=cupy.asarray(center_x, dtype=dtype),
            center_y=cupy.asarray(center_y, dtype=dtype),
            center_z=cupy.asarray(center_z, dtype=dtype),
            radius=cupy.asarray(radius, dtype=dtype),
        )
        self._record_timed_stage("sink_upload_ms", upload_start)
        return packed

    def _trace_trace_group(
        self,
        cupy,
        traces: tuple[FieldLineTraceSeed, ...],
        packed_sources: _PackedDipoleSources,
        packed_sinks: _PackedSinkSet | None,
        settings: FieldLineSettings,
        soften_radius: float,
        dtype,
    ) -> tuple[FieldLineTraceRecord, ...]:
        trace_count = len(traces)
        if trace_count == 0:
            return ()

        max_steps = max(0, settings.max_steps)
        allocation_start = perf_counter()
        positions = cupy.zeros((trace_count, max_steps + 1, 3), dtype=dtype)
        current_points = cupy.asarray([trace.seed for trace in traces], dtype=dtype)
        positions[:, 0, :] = current_points
        directions = cupy.asarray([1.0 if trace.direction >= 0 else -1.0 for trace in traces], dtype=dtype)
        alive = cupy.ones(trace_count, dtype=cupy.bool_)
        step_counts = cupy.zeros(trace_count, dtype=cupy.int32)
        stop_reasons = cupy.full(trace_count, _TRACE_STOP_REASON_MAX_STEPS, dtype=cupy.int8)
        sink_hit_points = cupy.zeros((trace_count, 3), dtype=dtype)
        sink_hit_mask = cupy.zeros(trace_count, dtype=cupy.bool_)
        self._record_timed_stage("device_allocation_ms", allocation_start)
        self._last_trace_metrics["point_buffer_bytes"] = max(
            int(self._last_trace_metrics.get("point_buffer_bytes", 0) or 0),
            int(getattr(positions, "nbytes", 0) or 0),
        )

        for step_index in range(max_steps):
            active_indices = cupy.where(alive)[0]
            if int(active_indices.size) == 0:
                break

            active_points = current_points[active_indices]
            field_start = perf_counter()
            field = self._sample_field(cupy, active_points, packed_sources, soften_radius, dtype=dtype)
            self._record_timed_stage("field_sample_ms", field_start)
            self._increment_metric("field_sample_call_count")
            normalize_start = perf_counter()
            direction_vectors = self._normalize_vectors(cupy, field, dtype=dtype)
            self._record_timed_stage("direction_normalize_ms", normalize_start)
            continuing_indices = active_indices
            continuing_points = current_points[continuing_indices]
            if settings.integrator == IntegratorMode.RK2:
                midpoint = continuing_points + direction_vectors * (
                    0.5 * settings.step_size * directions[continuing_indices][:, None]
                )
                midpoint_sample_start = perf_counter()
                midpoint_field = self._sample_field(cupy, midpoint, packed_sources, soften_radius, dtype=dtype)
                self._record_timed_stage("midpoint_field_sample_ms", midpoint_sample_start)
                self._increment_metric("field_sample_call_count")
                midpoint_normalize_start = perf_counter()
                direction_vectors = self._normalize_vectors(cupy, midpoint_field, dtype=dtype)
                self._record_timed_stage("midpoint_direction_normalize_ms", midpoint_normalize_start)

            integration_start = perf_counter()
            next_points = continuing_points + direction_vectors * (
                settings.step_size * directions[continuing_indices][:, None]
            )
            positions[continuing_indices, step_index + 1, :] = next_points
            step_counts[continuing_indices] = step_index + 1
            current_points[continuing_indices] = next_points
            self._record_timed_stage("integration_update_ms", integration_start)

            sink_test_start = perf_counter()
            hit_mask, hit_points = self._segment_sink_hits(
                cupy,
                start_points=continuing_points,
                end_points=next_points,
                packed_sinks=packed_sinks,
                dtype=dtype,
            )
            self._record_timed_stage("sink_hit_test_ms", sink_test_start)
            self._increment_metric("sink_hit_test_count")
            hit_indices = continuing_indices[hit_mask]
            alive[hit_indices] = False
            stop_reasons[hit_indices] = _TRACE_STOP_REASON_SINK
            sink_hit_mask[hit_indices] = True
            sink_hit_points[hit_indices] = hit_points[hit_mask]
            self._increment_metric("executed_step_count")

        download_start = perf_counter()
        positions_host = positions.get()
        step_counts_host = step_counts.get().tolist()
        stop_reason_codes = stop_reasons.get().tolist()
        sink_hit_mask_host = sink_hit_mask.get().tolist()
        sink_hit_points_host = sink_hit_points.get().tolist()
        self._record_timed_stage("device_download_ms", download_start)
        self._last_trace_metrics["device_download_bytes"] = int(
            self._last_trace_metrics.get("device_download_bytes", 0) or 0
        ) + sum(
            int(getattr(array, "nbytes", 0) or 0)
            for array in (positions, step_counts, stop_reasons, sink_hit_mask, sink_hit_points)
        )
        host_build_start = perf_counter()
        records = tuple(
            self._record_from_host_arrays(
                positions_host=positions_host,
                trace_index=trace_index,
                step_count=step_count,
                stop_reason_code=stop_reason_code,
                sink_hit=sink_hit,
                sink_hit_point=sink_hit_point,
            )
            for trace_index, (step_count, stop_reason_code, sink_hit, sink_hit_point) in enumerate(
                zip(step_counts_host, stop_reason_codes, sink_hit_mask_host, sink_hit_points_host, strict=True)
            )
        )
        self._record_timed_stage("host_record_build_ms", host_build_start)
        return records

    def _sample_field(self, cupy, points, packed_sources: _PackedDipoleSources, soften_radius: float, dtype):
        raise NotImplementedError

    def _normalize_vectors(self, cupy, vectors, dtype):
        magnitude_squared = cupy.sum(vectors * vectors, axis=1)
        epsilon = float(dtype(1.0e-34 if self.dtype_name == "float32" else 1.0e-17))
        safe_magnitude_squared = cupy.maximum(magnitude_squared, epsilon)
        if self.dtype_name == "float32":
            inverse_magnitude = cupy.where(
                magnitude_squared > epsilon,
                self._import_cupyx().rsqrt(safe_magnitude_squared),
                0.0,
            )
        else:
            inverse_magnitude = cupy.where(
                magnitude_squared > epsilon,
                1.0 / cupy.sqrt(safe_magnitude_squared),
                0.0,
            )
        return vectors * inverse_magnitude[:, None]

    def _segment_sink_hits(self, cupy, start_points, end_points, packed_sinks: _PackedSinkSet | None, dtype):
        trace_count = int(start_points.shape[0])
        if packed_sinks is None or int(packed_sinks.radius.size) == 0 or trace_count == 0:
            return cupy.zeros(trace_count, dtype=cupy.bool_), cupy.zeros((trace_count, 3), dtype=dtype)
        hit_mask = cupy.zeros(trace_count, dtype=cupy.bool_)
        hit_points = cupy.zeros((trace_count, 3), dtype=dtype)
        kernel = _segment_sink_hit_kernel(cupy, self.dtype_name)
        blocks = (trace_count + _CUDA_TRACE_KERNEL_THREADS - 1) // _CUDA_TRACE_KERNEL_THREADS
        trace_count_arg = numpy.int32(trace_count)
        sink_count_arg = numpy.int32(int(packed_sinks.radius.size))
        kernel(
            (blocks,),
            (_CUDA_TRACE_KERNEL_THREADS,),
            (
                start_points,
                end_points,
                trace_count_arg,
                packed_sinks.center_x,
                packed_sinks.center_y,
                packed_sinks.center_z,
                packed_sinks.radius,
                sink_count_arg,
                hit_mask,
                hit_points,
            ),
        )
        return hit_mask, hit_points

    def _record_from_host_arrays(
        self,
        positions_host,
        trace_index: int,
        step_count: int,
        stop_reason_code: int,
        sink_hit: bool,
        sink_hit_point: list[float],
    ) -> FieldLineTraceRecord:
        raw_points = tuple(
            tuple(float(component) for component in point)
            for point in positions_host[trace_index, : step_count + 1]
        )
        stop_reason = _stop_reason_from_code(stop_reason_code)
        if sink_hit and stop_reason == FieldLineTraceStopReason.SINK:
            visible_points = raw_points[:step_count] + (
                tuple(float(component) for component in sink_hit_point),
            )
        else:
            visible_points = raw_points
        return FieldLineTraceRecord(
            raw_points=raw_points,
            visible_points=visible_points,
            stop_reason=stop_reason,
        )


class TraceParallelCuPyFieldLineTraceProvider(_BaseCuPyFieldLineTraceProvider):
    """CuPy provider that sums every magnet against every active trace directly."""

    provider_name = "CuPyCUDA.TraceParallel"

    def _sample_field(self, cupy, points, packed_sources: _PackedDipoleSources, soften_radius: float, dtype):
        return _sample_field_trace_parallel_impl(
            cupy,
            points=points,
            packed_sources=packed_sources,
            soften_radius=soften_radius,
            dtype=dtype,
        )


class TiledCuPyFieldLineTraceProvider(_BaseCuPyFieldLineTraceProvider):
    """CuPy provider that accumulates magnet contributions in source tiles."""

    provider_name = "CuPyCUDA.Tiled"

    def __init__(self, dtype_name: str = "float32", tile_size: int = 64) -> None:
        super().__init__(dtype_name=dtype_name)
        self.tile_size = max(1, int(tile_size))

    def _sample_field(self, cupy, points, packed_sources: _PackedDipoleSources, soften_radius: float, dtype):
        return _sample_field_tiled_impl(
            cupy,
            points=points,
            packed_sources=packed_sources,
            soften_radius=soften_radius,
            dtype=dtype,
            tile_size=self.tile_size,
        )


class EpochCompactionCuPyFieldLineTraceProvider(_BaseCuPyFieldLineTraceProvider):
    """CuPy provider that compacts surviving traces between short GPU epochs."""

    def __init__(
        self,
        dtype_name: str = "float32",
        epoch_step_count: int = 8,
        summation_strategy: str = "AUTO",
        tiled_magnet_threshold: int = 32,
        tile_size: int = 64,
    ) -> None:
        super().__init__(dtype_name=dtype_name)
        self.epoch_step_count = max(1, int(epoch_step_count))
        self.summation_strategy = summation_strategy
        self.tiled_magnet_threshold = max(1, int(tiled_magnet_threshold))
        self.tile_size = max(1, int(tile_size))
        self._last_summation_provider_name = "CuPyCUDA.TraceParallel"
        self._current_epoch_active_trace_counts: list[int] = []
        self._current_epoch_survivor_trace_counts: list[int] = []

    @property
    def provider_name(self) -> str:
        return f"CuPyCUDA.Epoch[{self._last_summation_provider_name}]"

    def trace_field_lines_prefix(
        self,
        request: FieldLineTraceRequest,
        prefix_step_count: int,
    ) -> tuple[_PartialFieldLineTraceRecord, ...]:
        trace_start = perf_counter()
        self._begin_execution_metrics(request=request, prefix_step_count=prefix_step_count)
        import_start = perf_counter()
        cupy = self._import_cupy()
        self._record_timed_stage("cupy_import_ms", import_start)
        dtype = getattr(cupy, self.dtype_name)
        packed_sources = self._pack_sources(cupy, request.sources, dtype=dtype)
        records_by_index: list[_PartialFieldLineTraceRecord | None] = [None] * len(request.traces)

        grouped_indices: dict[tuple[int, ...], list[int]] = {}
        for trace_index, trace in enumerate(request.traces):
            sink_key = tuple(range(len(request.sinks))) if trace.sink_indices is None else tuple(trace.sink_indices)
            grouped_indices.setdefault(sink_key, []).append(trace_index)

        for sink_key, trace_indices in grouped_indices.items():
            active_sinks = tuple(request.sinks[index] for index in sink_key)
            packed_sinks = self._pack_sinks(cupy, active_sinks, dtype=dtype)
            traces = tuple(request.traces[index] for index in trace_indices)
            group_records = self._trace_trace_group_prefix(
                cupy=cupy,
                traces=traces,
                packed_sources=packed_sources,
                packed_sinks=packed_sinks,
                settings=request.settings,
                soften_radius=request.options.soften_radius,
                dtype=dtype,
                prefix_step_count=prefix_step_count,
            )
            for trace_index, record in zip(trace_indices, group_records, strict=True):
                records_by_index[trace_index] = record

        if any(record is None for record in records_by_index):
            raise RuntimeError("CuPy epoch provider failed to populate every partial trace result")
        self._finalize_execution_metrics(
            request=request,
            total_trace_time_ms=(perf_counter() - trace_start) * 1000.0,
            sink_group_count=len(grouped_indices),
            prefix_step_count=prefix_step_count,
        )
        return tuple(records_by_index)  # type: ignore[arg-type]

    def _begin_execution_metrics(
        self,
        *,
        request: FieldLineTraceRequest,
        prefix_step_count: int | None = None,
    ) -> None:
        super()._begin_execution_metrics(request=request, prefix_step_count=prefix_step_count)
        self._current_epoch_active_trace_counts = []
        self._current_epoch_survivor_trace_counts = []

    def _finalize_execution_metrics(
        self,
        *,
        request: FieldLineTraceRequest,
        total_trace_time_ms: float,
        sink_group_count: int,
        prefix_step_count: int | None = None,
    ) -> None:
        super()._finalize_execution_metrics(
            request=request,
            total_trace_time_ms=total_trace_time_ms,
            sink_group_count=sink_group_count,
            prefix_step_count=prefix_step_count,
        )
        self._last_trace_metrics.update(
            {
                "epoch_count": len(self._current_epoch_active_trace_counts),
                "epoch_active_trace_counts": tuple(self._current_epoch_active_trace_counts),
                "epoch_survivor_trace_counts": tuple(self._current_epoch_survivor_trace_counts),
                "summation_provider_name": self._last_summation_provider_name,
            }
        )

    def _sample_field(self, cupy, points, packed_sources: _PackedDipoleSources, soften_radius: float, dtype):
        source_count = int(packed_sources.position_x.size)
        if self.summation_strategy == "TILED":
            self._last_summation_provider_name = "CuPyCUDA.Tiled"
            return _sample_field_tiled_impl(
                cupy,
                points=points,
                packed_sources=packed_sources,
                soften_radius=soften_radius,
                dtype=dtype,
                tile_size=self.tile_size,
            )
        if self.summation_strategy == "TRACE_PARALLEL":
            self._last_summation_provider_name = "CuPyCUDA.TraceParallel"
            return _sample_field_trace_parallel_impl(
                cupy,
                points=points,
                packed_sources=packed_sources,
                soften_radius=soften_radius,
                dtype=dtype,
            )
        if source_count >= self.tiled_magnet_threshold:
            self._last_summation_provider_name = "CuPyCUDA.Tiled"
            return _sample_field_tiled_impl(
                cupy,
                points=points,
                packed_sources=packed_sources,
                soften_radius=soften_radius,
                dtype=dtype,
                tile_size=self.tile_size,
            )

        self._last_summation_provider_name = "CuPyCUDA.TraceParallel"
        return _sample_field_trace_parallel_impl(
            cupy,
            points=points,
            packed_sources=packed_sources,
            soften_radius=soften_radius,
            dtype=dtype,
        )

    def _trace_trace_group(
        self,
        cupy,
        traces: tuple[FieldLineTraceSeed, ...],
        packed_sources: _PackedDipoleSources,
        packed_sinks: _PackedSinkSet | None,
        settings: FieldLineSettings,
        soften_radius: float,
        dtype,
    ) -> tuple[FieldLineTraceRecord, ...]:
        trace_count = len(traces)
        if trace_count == 0:
            return ()

        max_steps = max(0, settings.max_steps)
        allocation_start = perf_counter()
        positions = cupy.zeros((trace_count, max_steps + 1, 3), dtype=dtype)
        seed_points = cupy.asarray([trace.seed for trace in traces], dtype=dtype)
        positions[:, 0, :] = seed_points
        step_counts = cupy.zeros(trace_count, dtype=cupy.int32)
        stop_reasons = cupy.full(trace_count, _TRACE_STOP_REASON_MAX_STEPS, dtype=cupy.int8)
        sink_hit_points = cupy.zeros((trace_count, 3), dtype=dtype)
        sink_hit_mask = cupy.zeros(trace_count, dtype=cupy.bool_)
        self._record_timed_stage("device_allocation_ms", allocation_start)
        self._last_trace_metrics["point_buffer_bytes"] = max(
            int(self._last_trace_metrics.get("point_buffer_bytes", 0) or 0),
            int(getattr(positions, "nbytes", 0) or 0),
        )

        active_trace_indices = cupy.arange(trace_count, dtype=cupy.int32)
        active_points = seed_points
        active_directions = cupy.asarray(
            [1.0 if trace.direction >= 0 else -1.0 for trace in traces],
            dtype=dtype,
        )
        current_step = 0

        while int(active_trace_indices.size) > 0 and current_step < max_steps:
            epoch_start_active = int(active_trace_indices.size)
            epoch_limit = min(max_steps, current_step + self.epoch_step_count)
            while int(active_trace_indices.size) > 0 and current_step < epoch_limit:
                field_start = perf_counter()
                field = self._sample_field(cupy, active_points, packed_sources, soften_radius, dtype=dtype)
                self._record_timed_stage("field_sample_ms", field_start)
                self._increment_metric("field_sample_call_count")
                normalize_start = perf_counter()
                direction_vectors = self._normalize_vectors(cupy, field, dtype=dtype)
                self._record_timed_stage("direction_normalize_ms", normalize_start)
                if settings.integrator == IntegratorMode.RK2:
                    midpoint = active_points + direction_vectors * (
                        0.5 * settings.step_size * active_directions[:, None]
                    )
                    midpoint_sample_start = perf_counter()
                    midpoint_field = self._sample_field(
                        cupy,
                        midpoint,
                        packed_sources,
                        soften_radius,
                        dtype=dtype,
                    )
                    self._record_timed_stage("midpoint_field_sample_ms", midpoint_sample_start)
                    self._increment_metric("field_sample_call_count")
                    midpoint_normalize_start = perf_counter()
                    direction_vectors = self._normalize_vectors(cupy, midpoint_field, dtype=dtype)
                    self._record_timed_stage("midpoint_direction_normalize_ms", midpoint_normalize_start)

                integration_start = perf_counter()
                next_points = active_points + direction_vectors * (
                    settings.step_size * active_directions[:, None]
                )
                positions[active_trace_indices, current_step + 1, :] = next_points
                step_counts[active_trace_indices] = current_step + 1
                self._record_timed_stage("integration_update_ms", integration_start)

                sink_test_start = perf_counter()
                hit_mask, hit_points = self._segment_sink_hits(
                    cupy,
                    start_points=active_points,
                    end_points=next_points,
                    packed_sinks=packed_sinks,
                    dtype=dtype,
                )
                self._record_timed_stage("sink_hit_test_ms", sink_test_start)
                self._increment_metric("sink_hit_test_count")
                hit_indices = active_trace_indices[hit_mask]
                stop_reasons[hit_indices] = _TRACE_STOP_REASON_SINK
                sink_hit_mask[hit_indices] = True
                sink_hit_points[hit_indices] = hit_points[hit_mask]

                survivors_mask = ~hit_mask
                active_trace_indices = active_trace_indices[survivors_mask]
                active_points = next_points[survivors_mask]
                active_directions = active_directions[survivors_mask]
                current_step += 1
                self._increment_metric("executed_step_count")
            self._current_epoch_active_trace_counts.append(epoch_start_active)
            self._current_epoch_survivor_trace_counts.append(int(active_trace_indices.size))

        download_start = perf_counter()
        positions_host = positions.get()
        step_counts_host = step_counts.get().tolist()
        stop_reason_codes = stop_reasons.get().tolist()
        sink_hit_mask_host = sink_hit_mask.get().tolist()
        sink_hit_points_host = sink_hit_points.get().tolist()
        self._record_timed_stage("device_download_ms", download_start)
        self._last_trace_metrics["device_download_bytes"] = int(
            self._last_trace_metrics.get("device_download_bytes", 0) or 0
        ) + sum(
            int(getattr(array, "nbytes", 0) or 0)
            for array in (positions, step_counts, stop_reasons, sink_hit_mask, sink_hit_points)
        )
        host_build_start = perf_counter()
        records = tuple(
            self._record_from_host_arrays(
                positions_host=positions_host,
                trace_index=trace_index,
                step_count=step_count,
                stop_reason_code=stop_reason_code,
                sink_hit=sink_hit,
                sink_hit_point=sink_hit_point,
            )
            for trace_index, (step_count, stop_reason_code, sink_hit, sink_hit_point) in enumerate(
                zip(step_counts_host, stop_reason_codes, sink_hit_mask_host, sink_hit_points_host, strict=True)
            )
        )
        self._record_timed_stage("host_record_build_ms", host_build_start)
        return records

    def _trace_trace_group_prefix(
        self,
        cupy,
        traces: tuple[FieldLineTraceSeed, ...],
        packed_sources: _PackedDipoleSources,
        packed_sinks: _PackedSinkSet | None,
        settings: FieldLineSettings,
        soften_radius: float,
        dtype,
        prefix_step_count: int,
    ) -> tuple[_PartialFieldLineTraceRecord, ...]:
        trace_count = len(traces)
        if trace_count == 0:
            return ()

        max_steps = max(0, settings.max_steps)
        step_limit = min(max_steps, max(0, int(prefix_step_count)))
        allocation_start = perf_counter()
        positions = cupy.zeros((trace_count, step_limit + 1, 3), dtype=dtype)
        seed_points = cupy.asarray([trace.seed for trace in traces], dtype=dtype)
        positions[:, 0, :] = seed_points
        step_counts = cupy.zeros(trace_count, dtype=cupy.int32)
        stop_reasons = cupy.full(trace_count, _TRACE_STOP_REASON_MAX_STEPS, dtype=cupy.int8)
        sink_hit_points = cupy.zeros((trace_count, 3), dtype=dtype)
        sink_hit_mask = cupy.zeros(trace_count, dtype=cupy.bool_)
        self._record_timed_stage("device_allocation_ms", allocation_start)
        self._last_trace_metrics["point_buffer_bytes"] = max(
            int(self._last_trace_metrics.get("point_buffer_bytes", 0) or 0),
            int(getattr(positions, "nbytes", 0) or 0),
        )

        active_trace_indices = cupy.arange(trace_count, dtype=cupy.int32)
        active_points = seed_points
        active_directions = cupy.asarray(
            [1.0 if trace.direction >= 0 else -1.0 for trace in traces],
            dtype=dtype,
        )
        current_step = 0

        while int(active_trace_indices.size) > 0 and current_step < step_limit:
            epoch_start_active = int(active_trace_indices.size)
            epoch_limit = min(step_limit, current_step + self.epoch_step_count)
            while int(active_trace_indices.size) > 0 and current_step < epoch_limit:
                field_start = perf_counter()
                field = self._sample_field(cupy, active_points, packed_sources, soften_radius, dtype=dtype)
                self._record_timed_stage("field_sample_ms", field_start)
                self._increment_metric("field_sample_call_count")
                normalize_start = perf_counter()
                direction_vectors = self._normalize_vectors(cupy, field, dtype=dtype)
                self._record_timed_stage("direction_normalize_ms", normalize_start)
                if settings.integrator == IntegratorMode.RK2:
                    midpoint = active_points + direction_vectors * (
                        0.5 * settings.step_size * active_directions[:, None]
                    )
                    midpoint_sample_start = perf_counter()
                    midpoint_field = self._sample_field(
                        cupy,
                        midpoint,
                        packed_sources,
                        soften_radius,
                        dtype=dtype,
                    )
                    self._record_timed_stage("midpoint_field_sample_ms", midpoint_sample_start)
                    self._increment_metric("field_sample_call_count")
                    midpoint_normalize_start = perf_counter()
                    direction_vectors = self._normalize_vectors(cupy, midpoint_field, dtype=dtype)
                    self._record_timed_stage("midpoint_direction_normalize_ms", midpoint_normalize_start)

                integration_start = perf_counter()
                next_points = active_points + direction_vectors * (
                    settings.step_size * active_directions[:, None]
                )
                positions[active_trace_indices, current_step + 1, :] = next_points
                step_counts[active_trace_indices] = current_step + 1
                self._record_timed_stage("integration_update_ms", integration_start)

                sink_test_start = perf_counter()
                hit_mask, hit_points = self._segment_sink_hits(
                    cupy,
                    start_points=active_points,
                    end_points=next_points,
                    packed_sinks=packed_sinks,
                    dtype=dtype,
                )
                self._record_timed_stage("sink_hit_test_ms", sink_test_start)
                self._increment_metric("sink_hit_test_count")
                hit_indices = active_trace_indices[hit_mask]
                stop_reasons[hit_indices] = _TRACE_STOP_REASON_SINK
                sink_hit_mask[hit_indices] = True
                sink_hit_points[hit_indices] = hit_points[hit_mask]

                survivors_mask = ~hit_mask
                active_trace_indices = active_trace_indices[survivors_mask]
                active_points = next_points[survivors_mask]
                active_directions = active_directions[survivors_mask]
                current_step += 1
                self._increment_metric("executed_step_count")
            self._current_epoch_active_trace_counts.append(epoch_start_active)
            self._current_epoch_survivor_trace_counts.append(int(active_trace_indices.size))

        unfinished_indices = set()
        if step_limit < max_steps:
            survivor_index_download_start = perf_counter()
            unfinished_indices = set(int(index) for index in active_trace_indices.get().tolist())
            self._record_timed_stage("device_download_ms", survivor_index_download_start)
            self._last_trace_metrics["device_download_bytes"] = int(
                self._last_trace_metrics.get("device_download_bytes", 0) or 0
            ) + int(getattr(active_trace_indices, "nbytes", 0) or 0)

        download_start = perf_counter()
        positions_host = positions.get()
        step_counts_host = step_counts.get().tolist()
        stop_reason_codes = stop_reasons.get().tolist()
        sink_hit_mask_host = sink_hit_mask.get().tolist()
        sink_hit_points_host = sink_hit_points.get().tolist()
        self._record_timed_stage("device_download_ms", download_start)
        self._last_trace_metrics["device_download_bytes"] = int(
            self._last_trace_metrics.get("device_download_bytes", 0) or 0
        ) + sum(
            int(getattr(array, "nbytes", 0) or 0)
            for array in (positions, step_counts, stop_reasons, sink_hit_mask, sink_hit_points)
        )
        host_build_start = perf_counter()
        records = tuple(
            self._partial_record_from_host_arrays(
                positions_host=positions_host,
                trace_index=trace_index,
                step_count=step_count,
                stop_reason_code=stop_reason_code,
                sink_hit=sink_hit,
                sink_hit_point=sink_hit_point,
                finished=(trace_index not in unfinished_indices),
            )
            for trace_index, (step_count, stop_reason_code, sink_hit, sink_hit_point) in enumerate(
                zip(step_counts_host, stop_reason_codes, sink_hit_mask_host, sink_hit_points_host, strict=True)
            )
        )
        self._record_timed_stage("host_record_build_ms", host_build_start)
        return records

    def _partial_record_from_host_arrays(
        self,
        positions_host,
        trace_index: int,
        step_count: int,
        stop_reason_code: int,
        sink_hit: bool,
        sink_hit_point: list[float],
        finished: bool,
    ) -> _PartialFieldLineTraceRecord:
        full_record = self._record_from_host_arrays(
            positions_host=positions_host,
            trace_index=trace_index,
            step_count=step_count,
            stop_reason_code=stop_reason_code,
            sink_hit=sink_hit,
            sink_hit_point=sink_hit_point,
        )
        return _PartialFieldLineTraceRecord(
            raw_points=full_record.raw_points,
            visible_points=full_record.visible_points,
            stop_reason=full_record.stop_reason,
            finished=finished,
        )


class CooperativeEpochCompactionCuPyFieldLineTraceProvider(EpochCompactionCuPyFieldLineTraceProvider):
    """Epoch provider that uses a warp-per-trace cooperative field kernel."""

    provider_name = "CuPyCUDA.Epoch[CuPyCUDA.Cooperative]"

    def _sample_field(self, cupy, points, packed_sources: _PackedDipoleSources, soften_radius: float, dtype):
        self._last_summation_provider_name = "CuPyCUDA.Cooperative"
        self._increment_metric("cooperative_kernel_usage_count")
        return _sample_field_cooperative_impl(
            cupy,
            points=points,
            packed_sources=packed_sources,
            soften_radius=soften_radius,
            dtype=dtype,
            tile_size=self.tile_size,
        )


class CuPyFieldLineTraceProvider:
    """Auto-select between the available CuPy GPU trace strategies."""

    def __init__(
        self,
        dtype_name: str = "float32",
        strategy_mode: str = "AUTO",
        summation_strategy: str = "AUTO",
        tiled_magnet_threshold: int = 32,
        epoch_trace_threshold: int = 512,
        epoch_step_budget_threshold: int = 32_768,
        epoch_step_count: int = 8,
        tile_size: int = 64,
        trace_parallel_provider: FieldLineTraceProvider | None = None,
        tiled_provider: FieldLineTraceProvider | None = None,
        epoch_provider: FieldLineTraceProvider | None = None,
    ) -> None:
        self.trace_parallel_provider = trace_parallel_provider or TraceParallelCuPyFieldLineTraceProvider(
            dtype_name=dtype_name
        )
        self.tiled_provider = tiled_provider or TiledCuPyFieldLineTraceProvider(
            dtype_name=dtype_name,
            tile_size=tile_size,
        )
        self.epoch_provider = epoch_provider or EpochCompactionCuPyFieldLineTraceProvider(
            dtype_name=dtype_name,
            epoch_step_count=epoch_step_count,
            summation_strategy=summation_strategy,
            tiled_magnet_threshold=tiled_magnet_threshold,
            tile_size=tile_size,
        )
        self.strategy_mode = strategy_mode
        self.summation_strategy = summation_strategy
        self.tiled_magnet_threshold = max(1, int(tiled_magnet_threshold))
        self.epoch_trace_threshold = max(1, int(epoch_trace_threshold))
        self.epoch_step_budget_threshold = max(1, int(epoch_step_budget_threshold))
        self._last_provider_name = getattr(self.trace_parallel_provider, "provider_name", "CuPyCUDA.TraceParallel")
        self._last_provider: FieldLineTraceProvider = self.trace_parallel_provider

    @property
    def provider_name(self) -> str:
        if self.strategy_mode == "TRACE_PARALLEL":
            return getattr(self.trace_parallel_provider, "provider_name", "CuPyCUDA.TraceParallel")
        if self.strategy_mode == "TILED":
            return getattr(self.tiled_provider, "provider_name", "CuPyCUDA.Tiled")
        if self.strategy_mode == "EPOCH":
            return getattr(self.epoch_provider, "provider_name", "CuPyCUDA.Epoch[CuPyCUDA.TraceParallel]")
        return f"CuPyCUDA.Auto[{self._last_provider_name}]"

    def is_available(self) -> bool:
        return bool(self._availability_provider().is_available())

    @property
    def availability_error(self) -> str | None:
        return getattr(self._availability_provider(), "availability_error", None)

    def get_last_trace_metrics(self) -> dict[str, Any]:
        """Return metrics from the most recently selected concrete provider."""
        get_metrics = getattr(self._last_provider, "get_last_trace_metrics", None)
        if callable(get_metrics):
            metrics = dict(get_metrics())
            metrics.setdefault("provider_name", self._last_provider_name)
            return metrics
        return {"provider_name": self._last_provider_name}

    def trace_field_lines(self, request: FieldLineTraceRequest) -> FieldLineTraceResult:
        provider = self._select_provider(request)
        self._last_provider = provider
        result = provider.trace_field_lines(request)
        self._last_provider_name = getattr(provider, "provider_name", self._last_provider_name)
        return result

    def _select_provider(self, request: FieldLineTraceRequest) -> FieldLineTraceProvider:
        if self.strategy_mode == "TRACE_PARALLEL":
            return self.trace_parallel_provider
        if self.strategy_mode == "TILED":
            return self.tiled_provider
        if self.strategy_mode == "EPOCH":
            return self.epoch_provider
        trace_count = len(request.traces)
        source_count = len(request.sources)
        max_steps = max(1, request.settings.max_steps)
        integrator_multiplier = 2 if request.settings.integrator == IntegratorMode.RK2 else 1
        estimated_step_samples = trace_count * max_steps * integrator_multiplier
        if self._should_prefer_epoch(
            trace_count=trace_count,
            source_count=source_count,
            max_steps=max_steps,
            estimated_step_samples=estimated_step_samples,
        ):
            return self.epoch_provider
        if self._should_prefer_tiled(trace_count=trace_count, source_count=source_count):
            return self.tiled_provider
        return self.trace_parallel_provider

    def _availability_provider(self) -> FieldLineTraceProvider:
        if self.strategy_mode == "TILED":
            return self.tiled_provider
        if self.strategy_mode == "EPOCH":
            return self.epoch_provider
        return self.trace_parallel_provider

    def _should_prefer_epoch(
        self,
        *,
        trace_count: int,
        source_count: int,
        max_steps: int,
        estimated_step_samples: int,
    ) -> bool:
        if trace_count < self.epoch_trace_threshold:
            return False
        if estimated_step_samples < self.epoch_step_budget_threshold:
            return False
        if not self._is_high_magnet_scene(source_count):
            return True

        # High-magnet scenes benchmarked in Blender behaved differently from
        # the earlier synthetic matrices: trace-parallel stayed best for many
        # wide frontiers, while epoch compaction helped most for deep mid-band
        # workloads and exact "square" requests where trace_count ~= max_steps.
        if max_steps < 1_024:
            return False
        if trace_count == max_steps:
            return True
        return source_count * 12 <= trace_count <= source_count * 15

    def _should_prefer_tiled(self, *, trace_count: int, source_count: int) -> bool:
        if source_count < self.tiled_magnet_threshold:
            return False
        if not self._is_high_magnet_scene(source_count):
            return True
        return trace_count <= source_count * 4

    def _is_high_magnet_scene(self, source_count: int) -> bool:
        return source_count >= max(64, self.tiled_magnet_threshold)


def _build_overlap_group_request(
    request: FieldLineTraceRequest,
    states: list[_DynamicOverlapTraceState | None],
    trace_indices: tuple[int, ...],
    *,
    step_limit: int,
) -> FieldLineTraceRequest:
    settings = FieldLineSettings(
        step_size=request.settings.step_size,
        max_steps=max(0, int(step_limit)),
        min_field_strength=request.settings.min_field_strength,
        integrator=request.settings.integrator,
    )
    traces = []
    for trace_index in trace_indices:
        state = states[trace_index]
        assert state is not None
        traces.append(
            FieldLineTraceSeed(
                seed=state.current_seed,
                direction=state.trace.direction,
                sink_indices=state.trace.sink_indices,
                source_index=state.trace.source_index,
                pole=state.trace.pole,
                ring_index=state.trace.ring_index,
                seed_index=state.trace.seed_index,
            )
        )
    return FieldLineTraceRequest(
        traces=tuple(traces),
        sources=request.sources,
        settings=settings,
        options=request.options,
        sinks=request.sinks,
    )


def _group_overlap_indices_by_step_limit(
    states: list[_DynamicOverlapTraceState | None],
    trace_indices: tuple[int, ...],
    *,
    requested_step_limit: int | None,
) -> dict[int, tuple[int, ...]]:
    grouped: dict[int, list[int]] = {}
    for trace_index in trace_indices:
        state = states[trace_index]
        assert state is not None
        step_limit = state.remaining_steps if requested_step_limit is None else min(state.remaining_steps, requested_step_limit)
        if step_limit <= 0:
            continue
        grouped.setdefault(int(step_limit), []).append(trace_index)
    return {step_limit: tuple(indices) for step_limit, indices in grouped.items()}


def _append_trace_points(
    existing_points: tuple[Vec3, ...],
    appended_points: tuple[Vec3, ...],
) -> tuple[Vec3, ...]:
    if not appended_points:
        return existing_points
    if not existing_points:
        return appended_points
    if len(appended_points) <= 1:
        return existing_points
    return existing_points + appended_points[1:]


def _merge_overlap_gpu_prefix_records(
    *,
    states: list[_DynamicOverlapTraceState | None],
    trace_indices: tuple[int, ...],
    partial_records: tuple[_PartialFieldLineTraceRecord, ...],
    poor_shrinkage_limit: int,
) -> int:
    survivor_count = 0
    finished_count = 0
    initial_count = max(1, len(trace_indices))
    for trace_index, partial_record in zip(trace_indices, partial_records, strict=True):
        state = states[trace_index]
        assert state is not None
        step_advance = max(0, len(partial_record.raw_points) - 1)
        state.raw_points = _append_trace_points(state.raw_points, partial_record.raw_points)
        state.visible_points = _append_trace_points(state.visible_points, partial_record.visible_points)
        state.remaining_steps = max(0, state.remaining_steps - step_advance)
        state.checkpoint_count += 1
        state.last_assignment = "GPU"
        if partial_record.finished or state.remaining_steps <= 0:
            state.finished = True
            state.stop_reason = (
                partial_record.stop_reason
                if partial_record.finished
                else FieldLineTraceStopReason.MAX_STEPS
            )
            finished_count += 1
            continue
        survivor_count += 1

    poor_shrinkage = survivor_count / float(initial_count) >= 0.85
    for trace_index in trace_indices:
        state = states[trace_index]
        assert state is not None
        if state.finished:
            continue
        if poor_shrinkage:
            state.poor_shrinkage_count = min(
                poor_shrinkage_limit,
                state.poor_shrinkage_count + 1,
            )
        else:
            state.poor_shrinkage_count = 0
    return finished_count


def _merge_overlap_cpu_results(
    *,
    states: list[_DynamicOverlapTraceState | None],
    trace_indices: tuple[int, ...],
    cpu_result: FieldLineTraceResult,
) -> int:
    finished_count = 0
    for trace_index, tail_record in zip(trace_indices, cpu_result.traces, strict=True):
        state = states[trace_index]
        assert state is not None
        prefix_record = _PartialFieldLineTraceRecord(
            raw_points=state.raw_points,
            visible_points=state.visible_points,
            stop_reason=FieldLineTraceStopReason.MAX_STEPS,
            finished=False,
        )
        merged_record = _merge_prefix_and_tail_trace_records(prefix_record, tail_record)
        state.raw_points = merged_record.raw_points
        state.visible_points = merged_record.visible_points
        state.remaining_steps = 0
        state.finished = True
        state.stop_reason = merged_record.stop_reason
        state.last_assignment = "CPU"
        finished_count += 1
    return finished_count


def _trace_overlap_cpu_groups(
    cpu_backend: FieldLineTraceBackend,
    request: FieldLineTraceRequest,
    states: list[_DynamicOverlapTraceState | None],
    grouped_indices: dict[int, tuple[int, ...]],
) -> tuple[tuple[tuple[int, ...], FieldLineTraceResult], ...]:
    results: list[tuple[tuple[int, ...], FieldLineTraceResult]] = []
    for step_limit, trace_indices in grouped_indices.items():
        cpu_request = _build_overlap_group_request(
            request=request,
            states=states,
            trace_indices=trace_indices,
            step_limit=step_limit,
        )
        results.append((trace_indices, cpu_backend.trace_field_lines(cpu_request)))
    return tuple(results)


def _final_record_from_overlap_state(state: _DynamicOverlapTraceState) -> FieldLineTraceRecord:
    return FieldLineTraceRecord(
        raw_points=state.raw_points,
        visible_points=state.visible_points,
        stop_reason=state.stop_reason or FieldLineTraceStopReason.MAX_STEPS,
    )


def _nearest_sink_distance(point: Vec3, sinks: tuple[FieldLineSink, ...]) -> float:
    if not sinks:
        return float("inf")
    best_distance = float("inf")
    for sink in sinks:
        offset = subtract(point, sink.center)
        distance = max(0.0, math.sqrt(dot(offset, offset)) - sink.radius)
        if distance < best_distance:
            best_distance = distance
    return best_distance


def _turn_angle_stats(raw_points: tuple[Vec3, ...], sample_window: int = 4) -> tuple[float, float]:
    if len(raw_points) < 3:
        return 0.0, 0.0
    segment_vectors = [
        subtract(end, start)
        for start, end in zip(raw_points[:-1], raw_points[1:], strict=True)
        if dot(subtract(end, start), subtract(end, start)) > 1.0e-18
    ]
    if len(segment_vectors) < 2:
        return 0.0, 0.0
    angles: list[float] = []
    recent_vectors = segment_vectors[-(sample_window + 1) :]
    for previous, current in zip(recent_vectors[:-1], recent_vectors[1:], strict=True):
        prev_length_sq = dot(previous, previous)
        curr_length_sq = dot(current, current)
        if prev_length_sq <= 1.0e-18 or curr_length_sq <= 1.0e-18:
            continue
        cosine = dot(previous, current) / math.sqrt(prev_length_sq * curr_length_sq)
        cosine = max(-1.0, min(1.0, cosine))
        angles.append(math.acos(cosine))
    if not angles:
        return 0.0, 0.0
    mean_angle = sum(angles) / len(angles)
    variance = sum((angle - mean_angle) ** 2 for angle in angles) / len(angles)
    return mean_angle, variance


def _neighborhood_prior_steps(
    *,
    states: list[_DynamicOverlapTraceState | None],
    state: _DynamicOverlapTraceState,
) -> tuple[float | None, int]:
    if state.trace.source_index is None or state.trace.pole is None or state.trace.ring_index is None or state.trace.seed_index is None:
        return None, 0
    prior_steps: list[float] = []
    neighbor_offsets = (-1, 1)
    for candidate in states:
        if candidate is None or not candidate.finished:
            continue
        if candidate.trace.source_index != state.trace.source_index:
            continue
        if candidate.trace.pole != state.trace.pole:
            continue
        if candidate.trace.ring_index != state.trace.ring_index:
            continue
        if candidate.trace.seed_index is None:
            continue
        if candidate.trace.seed_index - state.trace.seed_index not in neighbor_offsets:
            continue
        prior_steps.append(float(candidate.current_step_count))
    if not prior_steps:
        return None, 0
    return (sum(prior_steps) / len(prior_steps), len(prior_steps))


def _build_overlap_descriptors(
    *,
    survivor_indices: tuple[int, ...],
    states: list[_DynamicOverlapTraceState | None],
    request: FieldLineTraceRequest,
    use_neighbor_priors: bool,
) -> tuple[_OverlapTraceDescriptor, ...]:
    descriptors: list[_OverlapTraceDescriptor] = []
    soften_radius = request.options.soften_radius
    for trace_index in survivor_indices:
        state = states[trace_index]
        assert state is not None
        mean_turn_angle, turn_angle_variance = _turn_angle_stats(state.raw_points)
        recent_step_length = 0.0
        if len(state.raw_points) >= 2:
            last_segment = subtract(state.raw_points[-1], state.raw_points[-2])
            recent_step_length = max(1.0e-9, math.sqrt(dot(last_segment, last_segment)))
        curvature_estimate = 0.0 if recent_step_length <= 0.0 else mean_turn_angle / recent_step_length

        current_field = aggregate_dipole_field_at_point(
            state.current_seed,
            request.sources,
            soften_radius=soften_radius,
        )
        current_field_magnitude = math.sqrt(dot(current_field, current_field))
        previous_field_magnitude = current_field_magnitude
        if len(state.raw_points) >= 2:
            previous_field = aggregate_dipole_field_at_point(
                state.raw_points[-2],
                request.sources,
                soften_radius=soften_radius,
            )
            previous_field_magnitude = math.sqrt(dot(previous_field, previous_field))
        field_magnitude_trend = current_field_magnitude - previous_field_magnitude

        active_sinks = _resolve_trace_sinks(request.sinks, state.trace.sink_indices)
        current_sink_distance = _nearest_sink_distance(state.current_seed, active_sinks)
        previous_sink_distance = current_sink_distance
        if len(state.raw_points) >= 2:
            previous_sink_distance = _nearest_sink_distance(state.raw_points[-2], active_sinks)
        sink_approach_score = 0.0
        if math.isfinite(current_sink_distance) and recent_step_length > 1.0e-9:
            sink_approach_score = max(
                -1.0,
                min(1.0, (previous_sink_distance - current_sink_distance) / recent_step_length),
            )

        neighborhood_prior_steps = None
        neighborhood_span = 0
        if use_neighbor_priors:
            neighborhood_prior_steps, neighborhood_span = _neighborhood_prior_steps(
                states=states,
                state=state,
            )

        predicted_remaining_steps = max(1.0, min(float(state.remaining_steps), float(state.remaining_steps) * 0.55))
        if sink_approach_score > 0.0:
            predicted_remaining_steps *= max(0.2, 1.0 - 0.65 * sink_approach_score)
        if curvature_estimate > 0.1:
            predicted_remaining_steps *= max(0.25, 1.0 - min(0.75, curvature_estimate))
        if field_magnitude_trend > 0.0:
            predicted_remaining_steps *= 0.9
        if neighborhood_prior_steps is not None:
            predicted_remaining_steps = (
                0.65 * predicted_remaining_steps
                + 0.35 * max(1.0, neighborhood_prior_steps - state.current_step_count)
            )

        descriptors.append(
            _OverlapTraceDescriptor(
                trace_index=trace_index,
                current_step_count=state.current_step_count,
                remaining_step_budget=state.remaining_steps,
                mean_turn_angle=mean_turn_angle,
                turn_angle_variance=turn_angle_variance,
                field_magnitude=current_field_magnitude,
                field_magnitude_trend=field_magnitude_trend,
                curvature_estimate=curvature_estimate,
                sink_approach_score=sink_approach_score,
                current_sink_distance=current_sink_distance,
                predicted_remaining_steps=min(float(state.remaining_steps), predicted_remaining_steps),
                source_index=state.trace.source_index,
                pole=state.trace.pole,
                ring_index=state.trace.ring_index,
                seed_index=state.trace.seed_index,
                neighborhood_prior_steps=neighborhood_prior_steps,
                neighborhood_span=neighborhood_span,
            )
        )
    return tuple(descriptors)


def _bucket_overlap_descriptors(
    *,
    descriptors: tuple[_OverlapTraceDescriptor, ...],
    states: list[_DynamicOverlapTraceState | None],
    min_bucket_traces: int,
    max_bucket_spread: float,
    sink_finish_score_threshold: float,
    checkpoint_step_count: int,
    long_tail_checkpoint_limit: int,
) -> _BucketedOverlapAssignments:
    if not descriptors:
        return _BucketedOverlapAssignments()

    gpu_finishing: list[int] = []
    cpu_sparse_long_tail: list[int] = []
    remaining: list[_OverlapTraceDescriptor] = []
    for descriptor in descriptors:
        finishing_score = (
            descriptor.sink_approach_score * 1.35
            + min(1.0, descriptor.curvature_estimate) * 0.6
            + (0.25 if descriptor.field_magnitude_trend > 0.0 else 0.0)
            + (0.15 if descriptor.neighborhood_prior_steps is not None else 0.0)
        )
        state = states[descriptor.trace_index]
        assert state is not None
        if (
            finishing_score >= sink_finish_score_threshold
            and descriptor.predicted_remaining_steps <= checkpoint_step_count * 2
        ):
            gpu_finishing.append(descriptor.trace_index)
            continue
        if (
            state.poor_shrinkage_count >= long_tail_checkpoint_limit
            or (
                descriptor.predicted_remaining_steps >= checkpoint_step_count * 4
                and (
                    descriptor.turn_angle_variance > 0.18
                    or descriptor.mean_turn_angle < 0.05
                    or len(descriptors) < min_bucket_traces
                )
            )
        ):
            cpu_sparse_long_tail.append(descriptor.trace_index)
            continue
        remaining.append(descriptor)

    gpu_dense: list[int] = []
    defer_rebucket: list[int] = []
    gpu_dense_spread = 0.0
    gpu_dense_mean_predicted_remaining = 0.0
    if remaining:
        if len(remaining) < min_bucket_traces:
            defer_rebucket = [descriptor.trace_index for descriptor in remaining]
        else:
            sorted_remaining = sorted(remaining, key=lambda descriptor: descriptor.predicted_remaining_steps)
            median_predicted = sorted_remaining[len(sorted_remaining) // 2].predicted_remaining_steps
            dense_candidates = [
                descriptor
                for descriptor in sorted_remaining
                if abs(descriptor.predicted_remaining_steps - median_predicted)
                / max(1.0, median_predicted)
                <= max_bucket_spread
            ]
            if len(dense_candidates) >= min_bucket_traces:
                gpu_dense = [descriptor.trace_index for descriptor in dense_candidates]
                predicted_values = [descriptor.predicted_remaining_steps for descriptor in dense_candidates]
                gpu_dense_mean_predicted_remaining = sum(predicted_values) / len(predicted_values)
                gpu_dense_spread = (
                    (max(predicted_values) - min(predicted_values))
                    / max(1.0, gpu_dense_mean_predicted_remaining)
                )
                dense_trace_ids = set(gpu_dense)
                defer_rebucket = [
                    descriptor.trace_index
                    for descriptor in sorted_remaining
                    if descriptor.trace_index not in dense_trace_ids
                ]
            else:
                defer_rebucket = [descriptor.trace_index for descriptor in sorted_remaining]

    return _BucketedOverlapAssignments(
        gpu_finishing=tuple(gpu_finishing),
        gpu_dense=tuple(gpu_dense),
        cpu_sparse_long_tail=tuple(cpu_sparse_long_tail),
        defer_rebucket=tuple(defer_rebucket),
        gpu_dense_spread=gpu_dense_spread,
        gpu_dense_mean_predicted_remaining=gpu_dense_mean_predicted_remaining,
    )


def _limit_cpu_overlap_assignments(
    *,
    assignments: _BucketedOverlapAssignments,
    descriptors: tuple[_OverlapTraceDescriptor, ...],
    states: list[_DynamicOverlapTraceState | None],
    cpu_assignment_cap: int,
) -> _LimitedOverlapAssignments:
    """Cap CPU long-tail handoff volume and send overflow back through the GPU side for now."""

    cpu_candidates = tuple(assignments.cpu_sparse_long_tail)
    if cpu_assignment_cap <= 0 or len(cpu_candidates) <= cpu_assignment_cap:
        return _LimitedOverlapAssignments(
            gpu_indices=assignments.gpu_finishing + assignments.gpu_dense + assignments.defer_rebucket,
            cpu_indices=cpu_candidates,
            cpu_candidate_count=len(cpu_candidates),
            cpu_overflow_to_gpu_count=0,
            gpu_finishing_count=len(assignments.gpu_finishing),
            gpu_dense_count=len(assignments.gpu_dense),
            no_gpu_dense_bucket=(len(assignments.gpu_dense) == 0),
        )

    descriptor_map = {descriptor.trace_index: descriptor for descriptor in descriptors}

    def cpu_priority(trace_index: int) -> tuple[float, float, float, int]:
        descriptor = descriptor_map[trace_index]
        state = states[trace_index]
        assert state is not None
        return (
            float(state.poor_shrinkage_count),
            float(descriptor.predicted_remaining_steps),
            float(descriptor.turn_angle_variance),
            -trace_index,
        )

    sorted_candidates = sorted(cpu_candidates, key=cpu_priority, reverse=True)
    kept_cpu = tuple(sorted_candidates[:cpu_assignment_cap])
    overflow_to_gpu = tuple(sorted_candidates[cpu_assignment_cap:])
    return _LimitedOverlapAssignments(
        gpu_indices=(
            assignments.gpu_finishing
            + assignments.gpu_dense
            + assignments.defer_rebucket
            + overflow_to_gpu
        ),
        cpu_indices=kept_cpu,
        cpu_candidate_count=len(cpu_candidates),
        cpu_overflow_to_gpu_count=len(overflow_to_gpu),
        gpu_finishing_count=len(assignments.gpu_finishing),
        gpu_dense_count=len(assignments.gpu_dense),
        no_gpu_dense_bucket=(len(assignments.gpu_dense) == 0),
    )


def _sample_field_trace_parallel_impl(
    cupy,
    points,
    packed_sources: _PackedDipoleSources,
    soften_radius: float,
    dtype,
):
    return _sample_field_raw_impl(
        cupy,
        points=points,
        packed_sources=packed_sources,
        soften_radius=soften_radius,
        dtype=dtype,
    )


def _sample_field_tiled_impl(
    cupy,
    points,
    packed_sources: _PackedDipoleSources,
    soften_radius: float,
    dtype,
    tile_size: int,
):
    point_count = int(points.shape[0])
    source_count = int(packed_sources.position_x.size)
    if point_count == 0 or source_count == 0:
        return cupy.zeros((point_count, 3), dtype=dtype)

    total = cupy.zeros((point_count, 3), dtype=dtype)
    tile_size = max(1, int(tile_size))
    for start in range(0, source_count, tile_size):
        stop = min(source_count, start + tile_size)
        tile_sources = _PackedDipoleSources(
            position_x=packed_sources.position_x[start:stop],
            position_y=packed_sources.position_y[start:stop],
            position_z=packed_sources.position_z[start:stop],
            moment_x=packed_sources.moment_x[start:stop],
            moment_y=packed_sources.moment_y[start:stop],
            moment_z=packed_sources.moment_z[start:stop],
        )
        _sample_field_raw_impl(
            cupy,
            points=points,
            packed_sources=tile_sources,
            soften_radius=soften_radius,
            dtype=dtype,
            out=total,
        )
    return total


def _sample_field_cooperative_impl(
    cupy,
    *,
    points,
    packed_sources: _PackedDipoleSources,
    soften_radius: float,
    dtype,
    tile_size: int,
):
    point_count = int(points.shape[0])
    source_count = int(packed_sources.position_x.size)
    if point_count == 0 or source_count == 0:
        return cupy.zeros((point_count, 3), dtype=dtype)

    out = cupy.zeros((point_count, 3), dtype=dtype)
    kernel = _dipole_field_cooperative_kernel(
        cupy,
        getattr(dtype, "__name__", str(dtype)),
        max(32, int(tile_size)),
    )
    blocks = (point_count + _CUDA_COOPERATIVE_TRACES_PER_BLOCK - 1) // _CUDA_COOPERATIVE_TRACES_PER_BLOCK
    point_count_arg = numpy.int32(point_count)
    source_count_arg = numpy.int32(source_count)
    tile_size_arg = numpy.int32(max(32, int(tile_size)))
    soften_radius_squared = float(soften_radius * soften_radius)
    soften_radius_arg = (
        numpy.float32(soften_radius_squared)
        if getattr(dtype, "__name__", str(dtype)) == "float32"
        else numpy.float64(soften_radius_squared)
    )
    kernel(
        (blocks,),
        (_CUDA_COOPERATIVE_BLOCK_THREADS,),
        (
            points,
            point_count_arg,
            packed_sources.position_x,
            packed_sources.position_y,
            packed_sources.position_z,
            packed_sources.moment_x,
            packed_sources.moment_y,
            packed_sources.moment_z,
            source_count_arg,
            tile_size_arg,
            soften_radius_arg,
            out,
        ),
    )
    return out


def _sample_field_raw_impl(
    cupy,
    *,
    points,
    packed_sources: _PackedDipoleSources,
    soften_radius: float,
    dtype,
    out=None,
):
    point_count = int(points.shape[0])
    source_count = int(packed_sources.position_x.size)
    if out is None:
        out = cupy.zeros((point_count, 3), dtype=dtype)
    if point_count == 0 or source_count == 0:
        return out

    kernel = _dipole_field_kernel(cupy, getattr(dtype, "__name__", str(dtype)))
    blocks = (point_count + _CUDA_TRACE_KERNEL_THREADS - 1) // _CUDA_TRACE_KERNEL_THREADS
    point_count_arg = numpy.int32(point_count)
    source_count_arg = numpy.int32(source_count)
    soften_radius_squared = float(soften_radius * soften_radius)
    soften_radius_arg = (
        numpy.float32(soften_radius_squared)
        if getattr(dtype, "__name__", str(dtype)) == "float32"
        else numpy.float64(soften_radius_squared)
    )
    kernel(
        (blocks,),
        (_CUDA_TRACE_KERNEL_THREADS,),
        (
            points,
            point_count_arg,
            packed_sources.position_x,
            packed_sources.position_y,
            packed_sources.position_z,
            packed_sources.moment_x,
            packed_sources.moment_y,
            packed_sources.moment_z,
            source_count_arg,
            soften_radius_arg,
            out,
        ),
    )
    return out


def _dipole_field_kernel(cupy, dtype_name: str):
    cache_key = (dtype_name, cupy.__name__)
    kernel = _CUDA_FIELD_KERNEL_CACHE.get(cache_key)
    if kernel is not None:
        return kernel

    scalar = "float" if dtype_name == "float32" else "double"
    scalar_suffix = "f" if scalar == "float" else ""
    rsqrt_expr = "rsqrtf(radius_squared)" if scalar == "float" else "(1.0 / sqrt(radius_squared))"
    kernel_name = f"dipole_field_accumulate_{dtype_name}"
    code = f"""
    extern "C" __global__
    void {kernel_name}(
        const {scalar}* points,
        const int point_count,
        const {scalar}* position_x,
        const {scalar}* position_y,
        const {scalar}* position_z,
        const {scalar}* moment_x,
        const {scalar}* moment_y,
        const {scalar}* moment_z,
        const int source_count,
        const {scalar} soften_radius_squared,
        {scalar}* out
    ) {{
        const int point_index = blockDim.x * blockIdx.x + threadIdx.x;
        if (point_index >= point_count) {{
            return;
        }}

        const {scalar} point_x = points[point_index * 3];
        const {scalar} point_y = points[point_index * 3 + 1];
        const {scalar} point_z = points[point_index * 3 + 2];
        {scalar} total_x = out[point_index * 3];
        {scalar} total_y = out[point_index * 3 + 1];
        {scalar} total_z = out[point_index * 3 + 2];

        for (int source_index = 0; source_index < source_count; ++source_index) {{
            const {scalar} dx = point_x - position_x[source_index];
            const {scalar} dy = point_y - position_y[source_index];
            const {scalar} dz = point_z - position_z[source_index];
            {scalar} radius_squared = dx * dx + dy * dy + dz * dz;
            radius_squared = radius_squared > soften_radius_squared ? radius_squared : soften_radius_squared;
            const {scalar} inv_radius = {rsqrt_expr};
            const {scalar} inv_radius_squared = inv_radius * inv_radius;
            const {scalar} inv_radius_cubed = inv_radius * inv_radius_squared;
            const {scalar} inv_radius_fifth = inv_radius_cubed * inv_radius_squared;
            const {scalar} moment_dot_radius =
                moment_x[source_index] * dx +
                moment_y[source_index] * dy +
                moment_z[source_index] * dz;
            const {scalar} common = ({scalar})3.0{scalar_suffix} * moment_dot_radius * inv_radius_fifth;
            total_x += ({scalar}){MU0_OVER_4PI}{scalar_suffix} * (common * dx - moment_x[source_index] * inv_radius_cubed);
            total_y += ({scalar}){MU0_OVER_4PI}{scalar_suffix} * (common * dy - moment_y[source_index] * inv_radius_cubed);
            total_z += ({scalar}){MU0_OVER_4PI}{scalar_suffix} * (common * dz - moment_z[source_index] * inv_radius_cubed);
        }}

        out[point_index * 3] = total_x;
        out[point_index * 3 + 1] = total_y;
        out[point_index * 3 + 2] = total_z;
    }}
    """
    options = ("--std=c++11",)
    if scalar == "float":
        options = ("--std=c++11", "--use_fast_math")
    kernel = cupy.RawKernel(code, kernel_name, options=options)
    _CUDA_FIELD_KERNEL_CACHE[cache_key] = kernel
    return kernel


def _dipole_field_cooperative_kernel(cupy, dtype_name: str, tile_size: int):
    cache_key = (dtype_name, cupy.__name__, tile_size)
    kernel = _CUDA_COOPERATIVE_FIELD_KERNEL_CACHE.get(cache_key)
    if kernel is not None:
        return kernel

    scalar = "float" if dtype_name == "float32" else "double"
    scalar_suffix = "f" if scalar == "float" else ""
    rsqrt_expr = "rsqrtf(radius_squared)" if scalar == "float" else "(1.0 / sqrt(radius_squared))"
    kernel_name = f"dipole_field_cooperative_{dtype_name}_{tile_size}"
    code = f"""
    extern "C" __global__
    void {kernel_name}(
        const {scalar}* points,
        const int point_count,
        const {scalar}* position_x,
        const {scalar}* position_y,
        const {scalar}* position_z,
        const {scalar}* moment_x,
        const {scalar}* moment_y,
        const {scalar}* moment_z,
        const int source_count,
        const int tile_size,
        const {scalar} soften_radius_squared,
        {scalar}* out
    ) {{
        const int warp_index = threadIdx.x / {_CUDA_COOPERATIVE_WARP_SIZE};
        const int lane_index = threadIdx.x & ({_CUDA_COOPERATIVE_WARP_SIZE} - 1);
        const int point_index = blockIdx.x * {_CUDA_COOPERATIVE_TRACES_PER_BLOCK} + warp_index;
        if (point_index >= point_count) {{
            return;
        }}

        __shared__ {scalar} shared_pos_x[{tile_size}];
        __shared__ {scalar} shared_pos_y[{tile_size}];
        __shared__ {scalar} shared_pos_z[{tile_size}];
        __shared__ {scalar} shared_moment_x[{tile_size}];
        __shared__ {scalar} shared_moment_y[{tile_size}];
        __shared__ {scalar} shared_moment_z[{tile_size}];

        const {scalar} point_x = points[point_index * 3];
        const {scalar} point_y = points[point_index * 3 + 1];
        const {scalar} point_z = points[point_index * 3 + 2];
        {scalar} total_x = ({scalar})0.0{scalar_suffix};
        {scalar} total_y = ({scalar})0.0{scalar_suffix};
        {scalar} total_z = ({scalar})0.0{scalar_suffix};

        for (int tile_start = 0; tile_start < source_count; tile_start += tile_size) {{
            const int active_tile_size = min(tile_size, source_count - tile_start);
            for (int load_index = threadIdx.x; load_index < active_tile_size; load_index += blockDim.x) {{
                shared_pos_x[load_index] = position_x[tile_start + load_index];
                shared_pos_y[load_index] = position_y[tile_start + load_index];
                shared_pos_z[load_index] = position_z[tile_start + load_index];
                shared_moment_x[load_index] = moment_x[tile_start + load_index];
                shared_moment_y[load_index] = moment_y[tile_start + load_index];
                shared_moment_z[load_index] = moment_z[tile_start + load_index];
            }}
            __syncthreads();

            {scalar} partial_x = ({scalar})0.0{scalar_suffix};
            {scalar} partial_y = ({scalar})0.0{scalar_suffix};
            {scalar} partial_z = ({scalar})0.0{scalar_suffix};
            for (int source_local_index = lane_index; source_local_index < active_tile_size; source_local_index += {_CUDA_COOPERATIVE_WARP_SIZE}) {{
                const {scalar} dx = point_x - shared_pos_x[source_local_index];
                const {scalar} dy = point_y - shared_pos_y[source_local_index];
                const {scalar} dz = point_z - shared_pos_z[source_local_index];
                {scalar} radius_squared = dx * dx + dy * dy + dz * dz;
                radius_squared = radius_squared > soften_radius_squared ? radius_squared : soften_radius_squared;
                const {scalar} inv_radius = {rsqrt_expr};
                const {scalar} inv_radius_squared = inv_radius * inv_radius;
                const {scalar} inv_radius_cubed = inv_radius * inv_radius_squared;
                const {scalar} inv_radius_fifth = inv_radius_cubed * inv_radius_squared;
                const {scalar} moment_dot_radius =
                    shared_moment_x[source_local_index] * dx +
                    shared_moment_y[source_local_index] * dy +
                    shared_moment_z[source_local_index] * dz;
                const {scalar} common = ({scalar})3.0{scalar_suffix} * moment_dot_radius * inv_radius_fifth;
                partial_x += ({scalar}){MU0_OVER_4PI}{scalar_suffix} * (
                    common * dx - shared_moment_x[source_local_index] * inv_radius_cubed
                );
                partial_y += ({scalar}){MU0_OVER_4PI}{scalar_suffix} * (
                    common * dy - shared_moment_y[source_local_index] * inv_radius_cubed
                );
                partial_z += ({scalar}){MU0_OVER_4PI}{scalar_suffix} * (
                    common * dz - shared_moment_z[source_local_index] * inv_radius_cubed
                );
            }}

            for (int offset = {_CUDA_COOPERATIVE_WARP_SIZE} / 2; offset > 0; offset >>= 1) {{
                partial_x += __shfl_down_sync(0xffffffff, partial_x, offset);
                partial_y += __shfl_down_sync(0xffffffff, partial_y, offset);
                partial_z += __shfl_down_sync(0xffffffff, partial_z, offset);
            }}
            if (lane_index == 0) {{
                total_x += partial_x;
                total_y += partial_y;
                total_z += partial_z;
            }}
            __syncthreads();
        }}

        if (lane_index == 0) {{
            out[point_index * 3] = total_x;
            out[point_index * 3 + 1] = total_y;
            out[point_index * 3 + 2] = total_z;
        }}
    }}
    """
    options = ("--std=c++11",)
    if scalar == "float":
        options = ("--std=c++11", "--use_fast_math")
    kernel = cupy.RawKernel(code, kernel_name, options=options)
    _CUDA_COOPERATIVE_FIELD_KERNEL_CACHE[cache_key] = kernel
    return kernel


def _segment_sink_hit_kernel(cupy, dtype_name: str):
    cache_key = (dtype_name, cupy.__name__)
    kernel = _CUDA_SINK_KERNEL_CACHE.get(cache_key)
    if kernel is not None:
        return kernel

    scalar = "float" if dtype_name == "float32" else "double"
    scalar_suffix = "f" if scalar == "float" else ""
    sqrt_expr = "sqrtf(discriminant)" if scalar == "float" else "sqrt(discriminant)"
    inf_literal = "1.0e30f" if scalar == "float" else "1.0e300"
    kernel_name = f"segment_sink_hits_{dtype_name}"
    code = f"""
    extern "C" __global__
    void {kernel_name}(
        const {scalar}* start_points,
        const {scalar}* end_points,
        const int trace_count,
        const {scalar}* center_x,
        const {scalar}* center_y,
        const {scalar}* center_z,
        const {scalar}* radius,
        const int sink_count,
        bool* hit_mask,
        {scalar}* hit_points
    ) {{
        const int trace_index = blockDim.x * blockIdx.x + threadIdx.x;
        if (trace_index >= trace_count) {{
            return;
        }}

        const {scalar} start_x = start_points[trace_index * 3];
        const {scalar} start_y = start_points[trace_index * 3 + 1];
        const {scalar} start_z = start_points[trace_index * 3 + 2];
        const {scalar} end_x = end_points[trace_index * 3];
        const {scalar} end_y = end_points[trace_index * 3 + 1];
        const {scalar} end_z = end_points[trace_index * 3 + 2];

        const {scalar} seg_x = end_x - start_x;
        const {scalar} seg_y = end_y - start_y;
        const {scalar} seg_z = end_z - start_z;
        const {scalar} a = seg_x * seg_x + seg_y * seg_y + seg_z * seg_z;

        bool hit = false;
        {scalar} best_t = ({scalar}){inf_literal};

        if (a > ({scalar})1.0e-12{scalar_suffix}) {{
            const {scalar} inverse_denominator = ({scalar})0.5{scalar_suffix} / a;
            for (int sink_index = 0; sink_index < sink_count; ++sink_index) {{
                const {scalar} offset_x = start_x - center_x[sink_index];
                const {scalar} offset_y = start_y - center_y[sink_index];
                const {scalar} offset_z = start_z - center_z[sink_index];
                const {scalar} b = ({scalar})2.0{scalar_suffix} * (
                    offset_x * seg_x +
                    offset_y * seg_y +
                    offset_z * seg_z
                );
                const {scalar} sink_radius = radius[sink_index];
                const {scalar} c =
                    offset_x * offset_x +
                    offset_y * offset_y +
                    offset_z * offset_z -
                    sink_radius * sink_radius;
                const {scalar} discriminant = b * b - ({scalar})4.0{scalar_suffix} * a * c;
                if (discriminant < ({scalar})0.0{scalar_suffix}) {{
                    continue;
                }}
                const {scalar} sqrt_discriminant = {sqrt_expr};
                const {scalar} t_a = (-b - sqrt_discriminant) * inverse_denominator;
                const {scalar} t_b = (-b + sqrt_discriminant) * inverse_denominator;
                if (t_a >= ({scalar})0.0{scalar_suffix} && t_a <= ({scalar})1.0{scalar_suffix} && t_a < best_t) {{
                    best_t = t_a;
                    hit = true;
                }}
                if (t_b >= ({scalar})0.0{scalar_suffix} && t_b <= ({scalar})1.0{scalar_suffix} && t_b < best_t) {{
                    best_t = t_b;
                    hit = true;
                }}
            }}
        }}

        hit_mask[trace_index] = hit;
        if (hit) {{
            hit_points[trace_index * 3] = start_x + seg_x * best_t;
            hit_points[trace_index * 3 + 1] = start_y + seg_y * best_t;
            hit_points[trace_index * 3 + 2] = start_z + seg_z * best_t;
        }} else {{
            hit_points[trace_index * 3] = end_x;
            hit_points[trace_index * 3 + 1] = end_y;
            hit_points[trace_index * 3 + 2] = end_z;
        }}
    }}
    """
    options = ("--std=c++11",)
    if scalar == "float":
        options = ("--std=c++11", "--use_fast_math")
    kernel = cupy.RawKernel(code, kernel_name, options=options)
    _CUDA_SINK_KERNEL_CACHE[cache_key] = kernel
    return kernel


def _merge_prefix_and_tail_trace_records(
    prefix_record: _PartialFieldLineTraceRecord,
    tail_record: FieldLineTraceRecord,
) -> FieldLineTraceRecord:
    merged_raw_points = prefix_record.raw_points + tail_record.raw_points[1:]
    merged_visible_points = prefix_record.visible_points + tail_record.visible_points[1:]
    return FieldLineTraceRecord(
        raw_points=merged_raw_points,
        visible_points=merged_visible_points,
        stop_reason=tail_record.stop_reason,
    )


def _count_sink_traces(records: tuple[FieldLineTraceRecord, ...] | list[FieldLineTraceRecord]) -> int:
    """Return how many completed trace records stopped because they hit a sink."""
    return sum(1 for record in records if record.stop_reason == FieldLineTraceStopReason.SINK)


def _stop_reason_from_code(stop_reason_code: int) -> FieldLineTraceStopReason:
    if stop_reason_code == _TRACE_STOP_REASON_SINK:
        return FieldLineTraceStopReason.SINK
    return FieldLineTraceStopReason.MAX_STEPS


def _merge_provider_metrics(existing: dict[str, Any], update: dict[str, Any]) -> dict[str, Any]:
    """Merge two provider-metric dictionaries into one aggregate view."""
    if not existing:
        return dict(update)
    if not update:
        return dict(existing)

    merged = dict(existing)
    for key, value in update.items():
        if value is None:
            continue
        if key in ("provider_name", "summation_provider_name", "source_count", "prefix_step_count", "dtype_name"):
            merged[key] = value
            continue
        if key in ("epoch_active_trace_counts", "epoch_survivor_trace_counts"):
            merged[key] = tuple(merged.get(key, ()) or ()) + tuple(value or ())
            continue
        if key.endswith("_ms"):
            merged[key] = float(merged.get(key, 0.0) or 0.0) + float(value or 0.0)
            continue
        if key.endswith("_count"):
            merged[key] = int(merged.get(key, 0) or 0) + int(value or 0)
            continue
        if key.endswith("_bytes"):
            merged[key] = max(int(merged.get(key, 0) or 0), int(value or 0))
            continue
        if key not in merged:
            merged[key] = value
    return merged


def _format_exception_message() -> str:
    import sys

    exc_type, exc_value, _ = sys.exc_info()
    if exc_type is None:
        return "Unknown error."
    if exc_value is None or not str(exc_value):
        return exc_type.__name__
    return f"{exc_type.__name__}: {exc_value}"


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
