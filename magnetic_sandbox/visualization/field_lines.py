"""Viewport field-line preview drawing.

This module owns the Blender-facing part of the field-line preview:

- convert the current scene into a preview snapshot
- build a GPU batch from that snapshot
- draw the batch in the 3D View

It deliberately does *not* contain the field math itself. That logic stays in
the solver package so it can be tested outside Blender.
"""

from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter

import bpy

from ..constants import DEFAULT_FIELD_LINE_COLOR, DEFAULT_FIELD_LINE_WIDTH
from ..properties import ensure_scene_field_line_settings_migrated
from ..runtime import runtime_state
from ..scene_bridge import iter_scene_field_line_preview_sources
from ..solver.models import FieldLineSettings, IntegratorMode
from ..solver.preview_lines import (
    FieldLinePreviewParameters,
    FieldLineScenePreviewSettings,
    FieldLinePreviewRingStyle,
    build_cached_field_line_preview,
)
from ..solver.trace_backend import (
    AdaptiveFieldLineTraceBackend,
    CooperativeEpochCompactionCuPyFieldLineTraceProvider,
    CuPyFieldLineTraceProvider,
    DynamicOverlapFieldLineTraceBackend,
    EpochCompactionCuPyFieldLineTraceProvider,
    FieldLineTraceBackend,
    HybridPrefixFieldLineTraceBackend,
    ParallelFieldLineTraceBackend,
)

_DRAW_HANDLER = None
_LINE_SHADER = None


def register_visualization() -> None:
    """Install the draw handler used for field-line previews."""
    ensure_field_line_draw_handler()


def unregister_visualization() -> None:
    """Remove draw handlers and transient preview state."""
    global _LINE_SHADER
    remove_field_line_draw_handler()
    _LINE_SHADER = None
    runtime_state().clear_all()


def ensure_field_line_draw_handler() -> None:
    """Create the viewport draw handler once."""
    global _DRAW_HANDLER
    if _DRAW_HANDLER is not None:
        return

    _DRAW_HANDLER = bpy.types.SpaceView3D.draw_handler_add(
        _draw_field_lines,
        (),
        "WINDOW",
        "POST_VIEW",
    )


def remove_field_line_draw_handler() -> None:
    """Remove the viewport draw handler if present."""
    global _DRAW_HANDLER
    if _DRAW_HANDLER is None:
        return

    bpy.types.SpaceView3D.draw_handler_remove(_DRAW_HANDLER, "WINDOW")
    _DRAW_HANDLER = None


@dataclass(frozen=True)
class _SceneSettingsOverrideView:
    """Read-only overlay of temporary benchmark overrides on live scene settings."""

    base: object
    overrides: dict[str, object]

    def __getattr__(self, name: str):
        if name in self.overrides:
            return self.overrides[name]
        return getattr(self.base, name)


def _effective_scene_settings(scene_settings, overrides: dict[str, object] | None):
    """Return live scene settings or a temporary benchmark override view."""
    if not overrides:
        return scene_settings
    return _SceneSettingsOverrideView(base=scene_settings, overrides=dict(overrides))


def rebuild_field_line_preview(
    scene,
    *,
    scene_settings_override: dict[str, object] | None = None,
) -> dict[str, object] | None:
    """Rebuild the current field-line preview snapshot.

    The snapshot is a compact, draw-ready record of the current preview state.
    Keeping it cached means the draw callback can stay small and only rebuild
    when something relevant changes.
    """
    scene_settings = getattr(scene, "magnetic_sandbox", None)
    if scene_settings is None or not scene_settings.enable_visualization:
        runtime_state().field_line_preview_snapshot = None
        runtime_state().clear_dirty()
        return None

    ensure_scene_field_line_settings_migrated(scene_settings)
    effective_scene_settings = _effective_scene_settings(scene_settings, scene_settings_override)
    state = runtime_state()
    rebuild_start = perf_counter()

    scene_extraction_start = perf_counter()
    preview_sources = iter_scene_field_line_preview_sources(scene)
    scene_extraction_ms = (perf_counter() - scene_extraction_start) * 1000.0

    settings_translation_start = perf_counter()
    settings = build_field_line_settings(effective_scene_settings)
    scene_preview_settings = build_field_line_scene_preview_settings(effective_scene_settings)
    settings_translation_ms = (perf_counter() - settings_translation_start) * 1000.0

    backend_selection_start = perf_counter()
    trace_backend = build_field_line_trace_backend(effective_scene_settings)
    backend_selection_ms = (perf_counter() - backend_selection_start) * 1000.0
    reset_debug_stats = getattr(trace_backend, "reset_debug_stats", None)
    if callable(reset_debug_stats):
        reset_debug_stats()
    previous_snapshot = state.field_line_preview_snapshot
    build_result = build_cached_field_line_preview(
        preview_sources,
        total_seed_count=(
            int(effective_scene_settings.field_line_global_seed_cap)
            if getattr(effective_scene_settings, "field_line_global_seed_cap_enabled", True)
            else None
        ),
        settings=settings,
        scene_preview_settings=scene_preview_settings,
        trace_backend=trace_backend,
        trace_cache=state.field_line_preview_trace_cache,
    )
    geometry = build_result.geometry
    state.field_line_preview_trace_cache = build_result.trace_cache
    trace_backend_stats = None
    trace_backend_name = type(trace_backend).__name__
    get_debug_stats = getattr(trace_backend, "get_debug_stats", None)
    if callable(get_debug_stats):
        stats = get_debug_stats()
        trace_backend_stats = {
            "request_count": stats.request_count,
            "seed_count": stats.seed_count,
            "completed_trace_count": stats.completed_trace_count,
            "worker_count": stats.worker_count,
            "chunk_count": stats.chunk_count,
            "parallel_request_count": stats.parallel_request_count,
            "fallback_request_count": stats.fallback_request_count,
            "parallel_available": stats.parallel_available,
        }
        trace_backend_name = getattr(stats, "backend_name", trace_backend_name)
        for optional_key in (
            "gpu_request_count",
            "cpu_request_count",
            "gpu_available",
            "gpu_unavailable_reason",
            "gpu_dispatch_reason",
            "provider_name",
            "total_trace_time_ms",
            "cpu_trace_time_ms",
            "gpu_trace_time_ms",
            "gpu_prefix_time_ms",
            "cpu_tail_time_ms",
            "gpu_finished_trace_count",
            "cpu_finished_trace_count",
            "gpu_sink_trace_count",
            "cpu_sink_trace_count",
            "gpu_completed_trace_count",
            "cpu_survivor_trace_count",
            "provider_metrics",
        ):
            optional_value = getattr(stats, optional_key, None)
            if optional_value is not None:
                trace_backend_stats[optional_key] = optional_value
    preview_build_stats = {
        "active_trace_count": build_result.build_stats.active_trace_count,
        "reused_trace_count": build_result.build_stats.reused_trace_count,
        "new_trace_count": build_result.build_stats.new_trace_count,
        "extended_trace_count": build_result.build_stats.extended_trace_count,
        "traced_seed_count": build_result.build_stats.traced_seed_count,
        "backend_request_count": build_result.build_stats.backend_request_count,
    }
    preview_trace_stats = {
        "total_raw_step_count": build_result.trace_stats.total_raw_step_count,
        "mean_raw_step_count": build_result.trace_stats.mean_raw_step_count,
        "p50_raw_step_count": build_result.trace_stats.p50_raw_step_count,
        "p95_raw_step_count": build_result.trace_stats.p95_raw_step_count,
        "sink_hit_trace_count": build_result.trace_stats.sink_hit_trace_count,
        "stop_reason_counts": {
            name: count
            for name, count in build_result.trace_stats.stop_reason_counts
        },
    }
    provider_metrics = {}
    if trace_backend_stats is not None:
        provider_metrics = dict(trace_backend_stats.get("provider_metrics", {}) or {})
    epoch_stats = {
        "epoch_count": int(provider_metrics.get("epoch_count", 0) or 0),
        "epoch_active_trace_counts": tuple(provider_metrics.get("epoch_active_trace_counts", ()) or ()),
        "epoch_survivor_trace_counts": tuple(provider_metrics.get("epoch_survivor_trace_counts", ()) or ()),
        "summation_provider_name": provider_metrics.get("summation_provider_name"),
        "prefix_step_count": provider_metrics.get("prefix_step_count"),
    }
    overlap_stats = {
        "checkpoint_count": int(provider_metrics.get("overlap_checkpoint_count", 0) or 0),
        "checkpoint_survivor_counts": tuple(provider_metrics.get("overlap_checkpoint_survivor_counts", ()) or ()),
        "warmup_trace_count": int(provider_metrics.get("overlap_warmup_trace_count", 0) or 0),
        "warmup_finished_trace_count": int(
            provider_metrics.get("overlap_warmup_finished_trace_count", 0) or 0
        ),
        "warmup_survivor_trace_count": int(
            provider_metrics.get("overlap_warmup_survivor_trace_count", 0) or 0
        ),
        "post_warmup_gpu_assignment_count": int(
            provider_metrics.get("overlap_post_warmup_gpu_assignment_count", 0) or 0
        ),
        "post_warmup_cpu_assignment_count": int(
            provider_metrics.get("overlap_post_warmup_cpu_assignment_count", 0) or 0
        ),
        "gpu_assignment_counts": tuple(provider_metrics.get("overlap_gpu_assignment_counts", ()) or ()),
        "cpu_assignment_counts": tuple(provider_metrics.get("overlap_cpu_assignment_counts", ()) or ()),
        "defer_assignment_counts": tuple(provider_metrics.get("overlap_defer_assignment_counts", ()) or ()),
        "gpu_finishing_assignment_counts": tuple(
            provider_metrics.get("overlap_gpu_finishing_assignment_counts", ()) or ()
        ),
        "gpu_dense_assignment_counts": tuple(
            provider_metrics.get("overlap_gpu_dense_assignment_counts", ()) or ()
        ),
        "cpu_candidate_counts": tuple(provider_metrics.get("overlap_cpu_candidate_counts", ()) or ()),
        "cpu_overflow_to_gpu_counts": tuple(
            provider_metrics.get("overlap_cpu_overflow_to_gpu_counts", ()) or ()
        ),
        "no_gpu_dense_bucket_flags": tuple(
            provider_metrics.get("overlap_no_gpu_dense_bucket_flags", ()) or ()
        ),
        "gpu_finished_counts": tuple(provider_metrics.get("overlap_gpu_finished_trace_counts", ()) or ()),
        "cpu_finished_counts": tuple(provider_metrics.get("overlap_cpu_finished_trace_counts", ()) or ()),
        "gpu_to_cpu_migration_counts": tuple(
            provider_metrics.get("overlap_gpu_to_cpu_migration_counts", ()) or ()
        ),
        "cpu_to_gpu_migration_counts": tuple(
            provider_metrics.get("overlap_cpu_to_gpu_migration_counts", ()) or ()
        ),
        "bucket_spread_values": tuple(provider_metrics.get("overlap_bucket_spread_values", ()) or ()),
        "bucket_mean_predicted_remaining": tuple(
            provider_metrics.get("overlap_bucket_mean_predicted_remaining", ()) or ()
        ),
        "bucket_coherence_scores": tuple(provider_metrics.get("overlap_bucket_coherence_scores", ()) or ()),
        "cpu_worker_cap": int(provider_metrics.get("overlap_cpu_worker_cap", 0) or 0),
        "cpu_assignment_multiplier": int(
            provider_metrics.get("overlap_cpu_assignment_multiplier", 0) or 0
        ),
        "neighbor_priors_enabled": bool(provider_metrics.get("overlap_neighbor_priors_enabled", False)),
        "cooperative_kernel_enabled": bool(provider_metrics.get("overlap_cooperative_kernel_enabled", False)),
        "cooperative_kernel_usage_count": int(provider_metrics.get("cooperative_kernel_usage_count", 0) or 0),
    }
    timings_ms = {
        "total_rebuild_ms": (perf_counter() - rebuild_start) * 1000.0,
        "scene_extraction_ms": scene_extraction_ms,
        "settings_translation_ms": settings_translation_ms,
        "backend_selection_ms": backend_selection_ms,
        "preview_total_ms": build_result.build_timings.total_build_ms,
        "seed_sink_generation_ms": build_result.build_timings.seed_sink_generation_ms,
        "pending_trace_construction_ms": build_result.build_timings.pending_trace_construction_ms,
        "preview_trace_backend_ms": build_result.build_timings.trace_backend_ms,
        "visibility_refresh_ms": build_result.build_timings.visibility_refresh_ms,
        "geometry_build_ms": build_result.build_timings.geometry_build_ms,
        "draw_group_build_ms": build_result.build_timings.draw_group_build_ms,
        "trace_backend_total_ms": float(trace_backend_stats.get("total_trace_time_ms", 0.0) if trace_backend_stats else 0.0),
        "trace_backend_cpu_ms": float(trace_backend_stats.get("cpu_trace_time_ms", 0.0) if trace_backend_stats else 0.0),
        "trace_backend_gpu_ms": float(trace_backend_stats.get("gpu_trace_time_ms", 0.0) if trace_backend_stats else 0.0),
        "trace_backend_gpu_prefix_ms": float(trace_backend_stats.get("gpu_prefix_time_ms", 0.0) if trace_backend_stats else 0.0),
        "trace_backend_cpu_tail_ms": float(trace_backend_stats.get("cpu_tail_time_ms", 0.0) if trace_backend_stats else 0.0),
    }
    trace_path = _resolve_trace_path(preview_build_stats, trace_backend_stats)
    build_record = state.append_field_line_build_record(
        scene_summary={
            "source_count": len(preview_sources),
            "source_names": tuple(preview_source.source.name for preview_source in preview_sources),
            "line_count": geometry.line_count,
            "seed_count": geometry.seed_count,
        },
        settings_summary={
            "quality_mode": effective_scene_settings.quality_mode,
            "acceleration_mode": getattr(effective_scene_settings, "field_line_acceleration_mode", "AUTO"),
            "gpu_strategy": getattr(effective_scene_settings, "field_line_gpu_strategy", "AUTO"),
            "worker_count": int(getattr(effective_scene_settings, "field_line_worker_count", 1)),
            "step_size": float(effective_scene_settings.field_line_step_size),
            "max_steps": int(effective_scene_settings.field_line_max_steps),
            "global_seed_cap_enabled": bool(
                getattr(effective_scene_settings, "field_line_global_seed_cap_enabled", True)
            ),
            "global_seed_cap": int(getattr(effective_scene_settings, "field_line_global_seed_cap", 48)),
            "min_gpu_traces": int(getattr(effective_scene_settings, "field_line_gpu_min_traces", 128)),
            "min_gpu_step_samples": int(getattr(effective_scene_settings, "field_line_gpu_min_step_samples", 8_192)),
            "max_gpu_point_buffer_mb": int(getattr(effective_scene_settings, "field_line_gpu_max_point_buffer_mb", 768)),
            "auto_epoch_trace_threshold": int(
                getattr(effective_scene_settings, "field_line_gpu_auto_epoch_trace_threshold", 512)
            ),
            "auto_epoch_step_budget_threshold": int(
                getattr(effective_scene_settings, "field_line_gpu_auto_epoch_step_budget_threshold", 32_768)
            ),
            "epoch_step_count": int(getattr(effective_scene_settings, "field_line_gpu_epoch_step_count", 8)),
            "summation_strategy": getattr(effective_scene_settings, "field_line_gpu_summation_strategy", "AUTO"),
            "tiled_magnet_threshold": int(
                getattr(effective_scene_settings, "field_line_gpu_tiled_magnet_threshold", 32)
            ),
            "tile_size": int(getattr(effective_scene_settings, "field_line_gpu_tile_size", 64)),
            "hybrid_prefix_step_count": int(
                getattr(effective_scene_settings, "field_line_gpu_hybrid_prefix_step_count", 16)
            ),
            "overlap_warmup_prefix_steps": int(
                getattr(effective_scene_settings, "field_line_gpu_overlap_warmup_prefix_steps", 8)
            ),
            "overlap_checkpoint_step_count": int(
                getattr(effective_scene_settings, "field_line_gpu_overlap_checkpoint_step_count", 16)
            ),
            "overlap_min_bucket_traces": int(
                getattr(effective_scene_settings, "field_line_gpu_overlap_min_bucket_traces", 128)
            ),
            "overlap_max_bucket_spread": float(
                getattr(effective_scene_settings, "field_line_gpu_overlap_max_bucket_spread", 0.45)
            ),
            "overlap_sink_finish_score_threshold": float(
                getattr(effective_scene_settings, "field_line_gpu_overlap_sink_finish_score_threshold", 0.75)
            ),
            "overlap_long_tail_checkpoint_limit": int(
                getattr(effective_scene_settings, "field_line_gpu_overlap_long_tail_checkpoint_limit", 4)
            ),
            "overlap_cpu_reserve_threads": int(
                getattr(effective_scene_settings, "field_line_gpu_overlap_cpu_reserve_threads", 2)
            ),
            "overlap_cpu_assignment_multiplier": int(
                getattr(effective_scene_settings, "field_line_gpu_overlap_cpu_assignment_multiplier", 2)
            ),
            "overlap_enable_neighbor_priors": bool(
                getattr(effective_scene_settings, "field_line_gpu_overlap_enable_neighbor_priors", True)
            ),
            "overlap_enable_cooperative_kernel": bool(
                getattr(effective_scene_settings, "field_line_gpu_overlap_enable_cooperative_kernel", True)
            ),
        },
        diagnostics={
            "trace_path": trace_path,
            "trace_backend": trace_backend_name,
            "provider_name": None if trace_backend_stats is None else trace_backend_stats.get("provider_name"),
            "gpu_available": None if trace_backend_stats is None else trace_backend_stats.get("gpu_available"),
            "gpu_unavailable_reason": None if trace_backend_stats is None else trace_backend_stats.get("gpu_unavailable_reason"),
            "gpu_dispatch_reason": None if trace_backend_stats is None else trace_backend_stats.get("gpu_dispatch_reason"),
            "fallback_request_count": 0 if trace_backend_stats is None else trace_backend_stats.get("fallback_request_count", 0),
        },
        timings_ms=timings_ms,
        preview_build_stats=preview_build_stats,
        trace_backend_stats=(trace_backend_stats or {}),
        trace_stats=preview_trace_stats,
        epoch_stats=epoch_stats,
        overlap_stats=overlap_stats,
    )

    snapshot = {
        "source_count": len(preview_sources),
        "source_names": tuple(preview_source.source.name for preview_source in preview_sources),
        "settings": settings,
        "trace_backend": trace_backend_name,
        "trace_backend_stats": trace_backend_stats,
        "preview_build_stats": preview_build_stats,
        "trace_stats": preview_trace_stats,
        "epoch_stats": epoch_stats,
        "overlap_stats": overlap_stats,
        "timings_ms": timings_ms,
        "build_record": build_record.as_dict(),
        "selected_build_id": build_record.build_id,
        "trace_path": trace_path,
        "coords": geometry.coords,
        "indices": geometry.indices,
        "draw_groups": build_result.draw_groups,
        "line_count": geometry.line_count,
        "seed_count": geometry.seed_count,
        "line_width": DEFAULT_FIELD_LINE_WIDTH,
        "geometry_ref": geometry,
        "batches": (
            previous_snapshot.get("batches")
            if previous_snapshot is not None and previous_snapshot.get("geometry_ref") is geometry
            and previous_snapshot.get("draw_groups") == build_result.draw_groups
            else None
        ),
    }

    state.field_line_preview_snapshot = snapshot
    state.clear_dirty()
    return snapshot


def _resolve_trace_path(
    preview_build_stats: dict[str, object],
    trace_backend_stats: dict[str, object] | None,
) -> str:
    """Return a compact label for how the last build actually traced."""
    trace_backend_stats = trace_backend_stats or {}
    backend_request_count = int(preview_build_stats.get("backend_request_count", 0) or 0)
    gpu_request_count = int(trace_backend_stats.get("gpu_request_count", 0) or 0)
    cpu_request_count = int(trace_backend_stats.get("cpu_request_count", 0) or 0)

    if backend_request_count <= 0:
        return "Cache reuse only"
    if gpu_request_count > 0 and cpu_request_count > 0:
        if str(trace_backend_stats.get("provider_name", "") or "").startswith("CuPyCUDA.Epoch[CuPyCUDA.Cooperative]"):
            return "Overlap Dynamic CPU/GPU"
        return "Hybrid CPU/GPU"
    if gpu_request_count > 0:
        provider_name = trace_backend_stats.get("provider_name")
        return str(provider_name or "GPU")
    return "CPU"


def build_field_line_settings(scene_settings) -> FieldLineSettings:
    """Translate scene properties into solver-facing field-line settings.

    The current mapping is intentionally simple:

    - ``FAST`` uses Euler tracing
    - other quality modes use RK2 tracing
    """
    integrator = IntegratorMode.EULER if scene_settings.quality_mode == "FAST" else IntegratorMode.RK2
    return FieldLineSettings(
        step_size=scene_settings.field_line_step_size,
        max_steps=scene_settings.field_line_max_steps,
        integrator=integrator,
    )


def build_field_line_scene_preview_settings(scene_settings) -> FieldLineScenePreviewSettings:
    """Translate scene properties into scene-global preview settings."""
    return FieldLineScenePreviewSettings(
        global_seed_cap_enabled=bool(
            getattr(scene_settings, "field_line_global_seed_cap_enabled", True)
        ),
        global_seed_cap=max(0, int(getattr(scene_settings, "field_line_global_seed_cap", 48))),
        default_max_steps=max(0, int(getattr(scene_settings, "field_line_max_steps", 96))),
    )


def build_field_line_preview_parameters(scene_settings) -> FieldLinePreviewParameters:
    """Translate scene properties into preview-placement heuristics.

    These parameters control where seeds and sinks are placed relative to each
    source. They are intentionally separated from :class:`FieldLineSettings`
    because they affect preview layout rather than the tracer itself.
    """
    return FieldLinePreviewParameters(
        seed_count_mode=scene_settings.field_line_seed_count_mode,
        trace_poles=scene_settings.field_line_trace_poles,
        seed_offset_scale=scene_settings.field_line_seed_offset_scale,
        seed_radius_start_scale=scene_settings.field_line_seed_radius_start_scale,
        seed_radius_end_scale=scene_settings.field_line_seed_radius_end_scale,
        north_seed_angle=scene_settings.field_line_north_seed_angle,
        south_seed_angle=scene_settings.field_line_south_seed_angle,
        seed_ring_mode=scene_settings.field_line_seed_ring_mode,
        max_seeds_per_ring=scene_settings.field_line_max_seeds_per_ring,
        seed_ring_count=scene_settings.field_line_seed_ring_count,
        ring_styles=tuple(
            FieldLinePreviewRingStyle(
                pole=item.pole.lower(),
                ring_index=int(item.ring_index),
                color=(item.color[0], item.color[1], item.color[2], DEFAULT_FIELD_LINE_COLOR[3]),
                max_seed_count=(None if int(item.max_seed_count) <= 0 else int(item.max_seed_count)),
            )
            for item in scene_settings.field_line_ring_styles
        ),
        sink_offset_scale=scene_settings.field_line_sink_offset_scale,
        sink_radius_scale=scene_settings.field_line_sink_radius_scale,
    )


def build_field_line_trace_backend(scene_settings) -> FieldLineTraceBackend:
    """Return the trace backend used by the current preview."""
    state = runtime_state()
    desired_worker_count = max(1, int(scene_settings.field_line_worker_count))
    acceleration_mode = getattr(scene_settings, "field_line_acceleration_mode", "AUTO")
    gpu_strategy = getattr(scene_settings, "field_line_gpu_strategy", "AUTO")
    backend_config = {
        "worker_count": desired_worker_count,
        "acceleration_mode": acceleration_mode,
        "gpu_strategy": gpu_strategy,
        "min_gpu_traces": max(1, int(getattr(scene_settings, "field_line_gpu_min_traces", 128))),
        "min_gpu_step_samples": max(1, int(getattr(scene_settings, "field_line_gpu_min_step_samples", 8_192))),
        "max_gpu_point_buffer_bytes": max(
            1,
            int(getattr(scene_settings, "field_line_gpu_max_point_buffer_mb", 768)) * 1024 * 1024,
        ),
        "auto_epoch_trace_threshold": max(
            1,
            int(getattr(scene_settings, "field_line_gpu_auto_epoch_trace_threshold", 512)),
        ),
        "auto_epoch_step_budget_threshold": max(
            1,
            int(getattr(scene_settings, "field_line_gpu_auto_epoch_step_budget_threshold", 32_768)),
        ),
        "epoch_step_count": max(1, int(getattr(scene_settings, "field_line_gpu_epoch_step_count", 8))),
        "summation_strategy": getattr(scene_settings, "field_line_gpu_summation_strategy", "AUTO"),
        "tiled_magnet_threshold": max(
            1,
            int(getattr(scene_settings, "field_line_gpu_tiled_magnet_threshold", 32)),
        ),
        "tile_size": max(1, int(getattr(scene_settings, "field_line_gpu_tile_size", 64))),
        "hybrid_prefix_step_count": max(
            1,
            int(getattr(scene_settings, "field_line_gpu_hybrid_prefix_step_count", 16)),
        ),
        "overlap_warmup_prefix_steps": max(
            1,
            int(getattr(scene_settings, "field_line_gpu_overlap_warmup_prefix_steps", 8)),
        ),
        "overlap_checkpoint_step_count": max(
            1,
            int(getattr(scene_settings, "field_line_gpu_overlap_checkpoint_step_count", 16)),
        ),
        "overlap_min_bucket_traces": max(
            1,
            int(getattr(scene_settings, "field_line_gpu_overlap_min_bucket_traces", 128)),
        ),
        "overlap_max_bucket_spread": max(
            0.0,
            float(getattr(scene_settings, "field_line_gpu_overlap_max_bucket_spread", 0.45)),
        ),
        "overlap_sink_finish_score_threshold": float(
            getattr(scene_settings, "field_line_gpu_overlap_sink_finish_score_threshold", 0.75)
        ),
        "overlap_long_tail_checkpoint_limit": max(
            1,
            int(getattr(scene_settings, "field_line_gpu_overlap_long_tail_checkpoint_limit", 4)),
        ),
        "overlap_cpu_reserve_threads": max(
            0,
            int(getattr(scene_settings, "field_line_gpu_overlap_cpu_reserve_threads", 2)),
        ),
        "overlap_cpu_assignment_multiplier": max(
            1,
            int(getattr(scene_settings, "field_line_gpu_overlap_cpu_assignment_multiplier", 2)),
        ),
        "overlap_enable_neighbor_priors": bool(
            getattr(scene_settings, "field_line_gpu_overlap_enable_neighbor_priors", True)
        ),
        "overlap_enable_cooperative_kernel": bool(
            getattr(scene_settings, "field_line_gpu_overlap_enable_cooperative_kernel", True)
        ),
    }
    backend = state.field_line_trace_backend
    if backend is not None and getattr(backend, "_scene_config", None) == backend_config:
        return backend

    if backend is not None:
        shutdown = getattr(backend, "shutdown", None)
        if callable(shutdown):
            shutdown()

    cpu_backend = ParallelFieldLineTraceBackend(max_workers=desired_worker_count)
    if acceleration_mode == "CPU_ONLY":
        backend = cpu_backend
    elif gpu_strategy == "HYBRID":
        backend = HybridPrefixFieldLineTraceBackend(
            cpu_backend=cpu_backend,
            gpu_prefix_provider=EpochCompactionCuPyFieldLineTraceProvider(
                epoch_step_count=backend_config["epoch_step_count"],
                summation_strategy=backend_config["summation_strategy"],
                tiled_magnet_threshold=backend_config["tiled_magnet_threshold"],
                tile_size=backend_config["tile_size"],
            ),
            acceleration_mode=acceleration_mode,
            min_gpu_traces=backend_config["min_gpu_traces"],
            min_gpu_step_samples=backend_config["min_gpu_step_samples"],
            max_gpu_point_buffer_bytes=backend_config["max_gpu_point_buffer_bytes"],
            prefix_step_count=backend_config["hybrid_prefix_step_count"],
        )
    elif gpu_strategy == "OVERLAP_DYNAMIC":
        overlap_gpu_provider: EpochCompactionCuPyFieldLineTraceProvider
        if backend_config["overlap_enable_cooperative_kernel"]:
            overlap_gpu_provider = CooperativeEpochCompactionCuPyFieldLineTraceProvider(
                epoch_step_count=backend_config["epoch_step_count"],
                tile_size=backend_config["tile_size"],
            )
        else:
            overlap_gpu_provider = EpochCompactionCuPyFieldLineTraceProvider(
                epoch_step_count=backend_config["epoch_step_count"],
                summation_strategy=backend_config["summation_strategy"],
                tiled_magnet_threshold=backend_config["tiled_magnet_threshold"],
                tile_size=backend_config["tile_size"],
            )
        backend = DynamicOverlapFieldLineTraceBackend(
            cpu_backend=cpu_backend,
            gpu_prefix_provider=overlap_gpu_provider,
            acceleration_mode=acceleration_mode,
            min_gpu_traces=backend_config["min_gpu_traces"],
            min_gpu_step_samples=backend_config["min_gpu_step_samples"],
            max_gpu_point_buffer_bytes=backend_config["max_gpu_point_buffer_bytes"],
            warmup_prefix_steps=backend_config["overlap_warmup_prefix_steps"],
            checkpoint_step_count=backend_config["overlap_checkpoint_step_count"],
            gpu_overlap_min_bucket_traces=backend_config["overlap_min_bucket_traces"],
            gpu_overlap_max_bucket_spread=backend_config["overlap_max_bucket_spread"],
            gpu_overlap_sink_finish_score_threshold=backend_config["overlap_sink_finish_score_threshold"],
            gpu_overlap_long_tail_checkpoint_limit=backend_config["overlap_long_tail_checkpoint_limit"],
            gpu_overlap_cpu_reserve_threads=backend_config["overlap_cpu_reserve_threads"],
            gpu_overlap_cpu_assignment_multiplier=backend_config["overlap_cpu_assignment_multiplier"],
            gpu_overlap_enable_neighbor_priors=backend_config["overlap_enable_neighbor_priors"],
            gpu_overlap_enable_cooperative_kernel=backend_config["overlap_enable_cooperative_kernel"],
        )
    else:
        backend = AdaptiveFieldLineTraceBackend(
            cpu_backend=cpu_backend,
            gpu_provider=CuPyFieldLineTraceProvider(
                strategy_mode=gpu_strategy,
                summation_strategy=backend_config["summation_strategy"],
                tiled_magnet_threshold=backend_config["tiled_magnet_threshold"],
                epoch_trace_threshold=backend_config["auto_epoch_trace_threshold"],
                epoch_step_budget_threshold=backend_config["auto_epoch_step_budget_threshold"],
                epoch_step_count=backend_config["epoch_step_count"],
                tile_size=backend_config["tile_size"],
            ),
            acceleration_mode=acceleration_mode,
            min_gpu_traces=backend_config["min_gpu_traces"],
            min_gpu_step_samples=backend_config["min_gpu_step_samples"],
            max_gpu_point_buffer_bytes=backend_config["max_gpu_point_buffer_bytes"],
        )
    setattr(backend, "_scene_config", backend_config)
    state.field_line_trace_backend = backend
    return backend


def request_field_line_redraw(context: bpy.types.Context | None = None) -> None:
    """Tag every 3D Viewport for redraw."""
    context = context or bpy.context
    window_manager = getattr(context, "window_manager", None)
    if window_manager is None:
        return

    for window in window_manager.windows:
        screen = window.screen
        if screen is None:
            continue

        for area in screen.areas:
            if area.type == "VIEW_3D":
                area.tag_redraw()


def _draw_field_lines() -> None:
    """Refresh and draw the cached field-line preview."""
    scene = getattr(bpy.context, "scene", None)
    if scene is None:
        return

    scene_settings = getattr(scene, "magnetic_sandbox", None)
    if scene_settings is None or not scene_settings.enable_visualization:
        return

    state = runtime_state()
    if state.is_dirty and scene_settings.update_policy == "AUTO":
        rebuild_field_line_preview(scene)

    snapshot = state.field_line_preview_snapshot
    if not snapshot or not snapshot["draw_groups"]:
        return

    _draw_snapshot(snapshot)


def _draw_snapshot(snapshot: dict[str, object]) -> None:
    """Draw the current field-line snapshot as GPU polylines.

    The batch is cached inside the snapshot so we do not rebuild GPU geometry on
    every frame unless the underlying preview changes.
    """
    import gpu
    from gpu_extras.batch import batch_for_shader

    shader = _get_line_shader()
    batches = snapshot["batches"]
    if batches is None:
        batches = tuple(
            (
                draw_group.color,
                batch_for_shader(
                    shader,
                    "LINES",
                    {"pos": snapshot["coords"]},
                    indices=draw_group.indices,
                ),
            )
            for draw_group in snapshot["draw_groups"]
            if draw_group.indices
        )
        snapshot["batches"] = batches

    previous_blend = gpu.state.blend_get()
    previous_depth_test = gpu.state.depth_test_get()

    try:
        gpu.state.blend_set("ALPHA")
        gpu.state.depth_test_set("LESS_EQUAL")
        # ``POLYLINE_UNIFORM_COLOR`` expects the viewport size and line width as
        # uniforms so it can keep line thickness visually consistent on screen.
        shader.uniform_float("viewportSize", gpu.state.viewport_get()[2:])
        shader.uniform_float("lineWidth", snapshot["line_width"])
        for color, batch in batches:
            shader.uniform_float("color", color)
            batch.draw(shader)
    finally:
        gpu.state.depth_test_set(previous_depth_test)
        gpu.state.blend_set(previous_blend)


def _get_line_shader():
    """Lazily create the shader used for field-line drawing."""
    global _LINE_SHADER
    if _LINE_SHADER is None:
        import gpu

        _LINE_SHADER = gpu.shader.from_builtin("POLYLINE_UNIFORM_COLOR")

    return _LINE_SHADER
