"""Operators for tagging magnets and refreshing viewport previews.

These are the user actions exposed in Blender's UI. The operators are small on
purpose: they mostly update Blender-side state, mark the runtime preview dirty,
and delegate the expensive work to the visualization layer.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

import bpy
from bpy.props import StringProperty
from bpy.types import Operator
from bpy_extras.io_utils import ExportHelper

from .benchmark_sweep import build_benchmark_sweep_cases, parse_benchmark_sweep_config
from .runtime import runtime_state, serialize_field_line_export_payload
from .simulation_playback import schedule_live_simulation_tick
from .visualization import rebuild_field_line_preview, request_field_line_redraw

LIVE_SIMULATION_TIMER_INTERVAL = 1.0 / 60.0
LIVE_SIMULATION_MAX_STEPS_PER_TICK = 64


METRIC_TOOLTIPS = {
    "timestamp_utc": "UTC timestamp recorded when this preview build finished.",
    "revision": "Runtime revision counter at the time this build record was captured. It increments when preview-affecting changes mark the field dirty.",
    "trace_path": "Which backend path actually did the uncached tracing work for this build: cache reuse only, CPU, GPU, or a mixed CPU/GPU path.",
    "trace_backend": "The high-level trace backend class that handled this build request.",
    "gpu_provider": "The concrete GPU provider or provider family selected for this build, when GPU work was used.",
    "gpu_available": "Whether the currently configured GPU provider reported that it could execute trace work on this machine.",
    "gpu_reason": "Why the GPU provider was unavailable for this build, if it reported a failure or missing dependency.",
    "dispatch_reason": "The backend's explanation for why it stayed on CPU, chose GPU, or fell back after an error.",
    "quality_mode": "Viewport tracing quality preset. Fast uses Euler integration; the other modes currently use RK2 integration.",
    "worker_count": "Number of CPU worker processes configured for complete trace jobs.",
    "acceleration_mode": "Top-level CPU/GPU policy for uncached trace work.",
    "gpu_strategy": "Selected GPU backend family or GPU selection mode.",
    "backend_request_count": "How many complete trace requests the preview builder sent to the trace backend during this rebuild.",
    "traced_seed_count": "How many traces actually required backend work during this rebuild instead of being reused from cache.",
    "gpu_request_count": "How many complete trace requests were executed through a GPU provider during this build.",
    "cpu_request_count": "How many complete trace requests were executed on CPU during this build.",
    "fallback_request_count": "How many requests fell back from a preferred path to CPU after a runtime failure.",
    "new_trace_count": "How many active traces were brand-new and had to be traced from their original seeds.",
    "extended_trace_count": "How many cached traces had to be continued because the requested max-step budget increased.",
    "reused_trace_count": "How many active traces were fully reused from cache without new backend tracing.",
    "total_rebuild_ms": "End-to-end wall-clock time for rebuilding the current preview snapshot.",
    "scene_extraction_ms": "Time spent reading the current Blender scene and converting tagged objects into solver-facing sources.",
    "settings_translation_ms": "Time spent translating Blender UI settings into solver preview parameters and field-line settings.",
    "backend_selection_ms": "Time spent configuring or reusing the cached trace backend from the current scene settings.",
    "preview_total_ms": "Time spent inside the incremental preview builder itself, excluding the outer scene extraction and backend-selection steps.",
    "seed_sink_generation_ms": "Time spent generating seeds, sinks, and sink signatures for the current preview request.",
    "pending_trace_construction_ms": "Time spent constructing the requested active trace set before sending uncached work to the backend.",
    "preview_trace_backend_ms": "Time the preview builder spent waiting on direct trace backend calls for new or extended traces.",
    "visibility_refresh_ms": "Time spent reclipping cached raw traces to the current sink/max-step visibility rules.",
    "geometry_build_ms": "Time spent flattening visible polylines into draw-ready line geometry.",
    "draw_group_build_ms": "Time spent regrouping flattened trace segments into color-specific draw groups.",
    "trace_backend_total_ms": "Total wall-clock time reported by the trace backend across all CPU and GPU execution used for this build.",
    "trace_backend_cpu_ms": "Portion of trace backend time spent on CPU execution.",
    "trace_backend_gpu_ms": "End-to-end wall-clock time spent inside GPU provider calls. This includes provider-side preparation, uploads, device allocations, kernel work, downloads, and host-side marshaling done inside that call.",
    "trace_backend_gpu_prefix_ms": "Time spent in the GPU prefix pass of the hybrid backend.",
    "trace_backend_cpu_tail_ms": "Time spent in the CPU tail of the hybrid backend after a GPU prefix pass.",
    "source_count": "Number of magnetic sources included in this preview build.",
    "line_count": "Number of visible field-line polylines emitted into the final preview geometry.",
    "seed_count": "Number of active trace seeds represented by the final preview geometry.",
    "total_raw_step_count": "Total number of full integration steps stored across the active traces represented by this build.",
    "mean_raw_step_count": "Average raw integration-step count across the active traces in this build.",
    "p50_raw_step_count": "Median raw step count. Half of the active traces have this many raw steps or fewer.",
    "p95_raw_step_count": "95th-percentile raw step count. About 95% of the active traces have this many raw steps or fewer.",
    "sink_hit_trace_count": "How many active cached traces currently terminate at a sink after visibility clipping.",
    "gpu_sink_trace_count": "How many traces executed on the GPU ended because they reached a sink.",
    "cpu_sink_trace_count": "How many traces executed on the CPU ended because they reached a sink.",
    "gpu_finished_trace_count": "How many traces were fully finished by GPU work, including sink hits and max-step completion.",
    "cpu_finished_trace_count": "How many traces were fully finished by CPU work, including sink hits and max-step completion.",
    "stop_max_steps_count": "How many active traces currently stop because they exhausted their allowed step budget.",
    "stop_sink_count": "How many active traces currently stop because they entered a sink.",
    "epoch_count": "How many GPU epochs were recorded for this build's epoch-based tracing work.",
    "summation_provider_name": "Which GPU field-summation strategy was used inside the epoch provider for this build.",
    "prefix_step_count": "Configured GPU prefix-step budget used by a hybrid build or prefix-only epoch trace.",
    "epoch_active_trace_counts": "Number of active traces at the start of each recorded GPU epoch.",
    "epoch_survivor_trace_counts": "Number of traces still alive after each recorded GPU epoch.",
    "provider_name": "Concrete GPU provider that produced the recorded provider-side metrics.",
    "dtype_name": "Numeric dtype used inside the current CuPy provider. The GPU path now defaults to float32 because it is much faster and lighter on memory bandwidth on this class of hardware.",
    "provider_source_count": "Number of magnetic sources packed into the current GPU provider request.",
    "provider_trace_count": "Number of traces handled by the current GPU provider request.",
    "sink_group_count": "How many distinct sink-selection groups the provider split this request into before tracing.",
    "executed_step_count": "How many actual integration steps the GPU provider executed across its active frontier updates.",
    "field_sample_call_count": "How many aggregate-field sampling calls the GPU provider launched. RK2 traces usually need more than one sample per executed step.",
    "sink_hit_test_count": "How many segment-vs-sink intersection test batches the GPU provider executed.",
    "device_sync_count": "How many explicit host/device synchronization points were hit while orchestrating the current provider request.",
    "point_buffer_bytes": "Largest device-side point buffer allocated for this provider request. This currently scales with trace count and the buffered step budget, not with the number of steps that were actually used.",
    "device_download_bytes": "Approximate byte count downloaded from device memory back to Python host arrays for this provider request.",
    "cupy_import_ms": "Time spent entering the CuPy import/context path for this provider call. After the first successful import this should mostly collapse to cache/context overhead rather than a fresh import.",
    "source_cpu_pack_ms": "CPU time spent computing per-source dipole moments and building Python-side source arrays before GPU upload.",
    "source_upload_ms": "Time spent uploading packed source arrays from Python/NumPy-style host data into CuPy device arrays.",
    "sink_cpu_pack_ms": "CPU time spent building Python-side sink arrays before GPU upload.",
    "sink_upload_ms": "Time spent uploading sink arrays from host data into CuPy device arrays.",
    "device_allocation_ms": "Time spent allocating the main device buffers for positions, stop reasons, sink hits, and other provider working data.",
    "field_sample_ms": "Host-side wall time spent launching the provider's main aggregate-field sampling work. With the newer sync-light kernels this mostly reflects dispatch overhead unless another stage forces synchronization later.",
    "direction_normalize_ms": "Host-side wall time spent normalizing sampled field vectors into step directions for the current provider request.",
    "midpoint_field_sample_ms": "Extra field-sampling time spent on RK2 midpoint evaluations.",
    "midpoint_direction_normalize_ms": "Host-side wall time spent normalizing RK2 midpoint field samples into step directions.",
    "integration_update_ms": "Time spent advancing positions and writing the next-step buffers on device after the direction vectors have already been normalized.",
    "sink_hit_test_ms": "Time spent checking traced segments against sink geometry on the device side.",
    "device_sync_ms": "Time spent waiting on explicit synchronization points. After the sync-removal pass this should stay near zero unless another provider stage forces a host/device barrier.",
    "device_download_ms": "Time spent copying device-side trace buffers back to host-side arrays after GPU tracing finished.",
    "host_record_build_ms": "CPU time spent rebuilding Python trace-record tuples from the downloaded host arrays after GPU work completed.",
    "overlap_checkpoint_count": "How many dynamic overlap checkpoints were executed after the initial GPU warmup prefix.",
    "overlap_checkpoint_survivor_counts": "How many unfinished traces remained after each dynamic overlap checkpoint.",
    "overlap_warmup_trace_count": "How many traces entered the initial GPU warmup prefix before any rebucketing happened.",
    "overlap_warmup_finished_trace_count": "How many traces finished during the initial GPU warmup prefix before post-warmup ownership was decided.",
    "overlap_warmup_survivor_trace_count": "How many traces survived the GPU warmup prefix and still needed a checkpoint ownership decision.",
    "overlap_post_warmup_gpu_assignment_count": "How many survivors stayed on the GPU side immediately after the first warmup rebucketing pass.",
    "overlap_post_warmup_cpu_assignment_count": "How many survivors were handed to the CPU side immediately after the first warmup rebucketing pass.",
    "overlap_gpu_assignment_counts": "How many survivors the overlap scheduler assigned to GPU work at each checkpoint.",
    "overlap_cpu_assignment_counts": "How many survivors the overlap scheduler assigned to CPU long-tail completion at each checkpoint.",
    "overlap_defer_assignment_counts": "How many survivors were left in the defer/rebucket group at each checkpoint because neither CPU nor dense-GPU assignment was clearly better.",
    "overlap_gpu_finishing_assignment_counts": "How many traces the overlap scheduler classified as likely-to-finish-soon GPU work at each checkpoint.",
    "overlap_gpu_dense_assignment_counts": "How many traces were placed into the dense coherent GPU bucket at each checkpoint.",
    "overlap_cpu_candidate_counts": "How many traces were initially classified as CPU long-tail candidates before the CPU handoff cap was applied.",
    "overlap_cpu_overflow_to_gpu_counts": "How many CPU long-tail candidates were pushed back to the GPU side because the per-checkpoint CPU handoff cap was reached.",
    "overlap_no_gpu_dense_bucket_flags": "Per-checkpoint 1/0 flags indicating whether no dense GPU bucket was formed at all for that checkpoint.",
    "overlap_gpu_finished_trace_counts": "How many traces finished on the GPU during each overlap checkpoint.",
    "overlap_cpu_finished_trace_counts": "How many traces finished on the CPU during each overlap checkpoint.",
    "overlap_gpu_to_cpu_migration_counts": "How many traces migrated from GPU ownership to CPU ownership at each overlap checkpoint.",
    "overlap_cpu_to_gpu_migration_counts": "How many traces migrated from CPU ownership back to GPU ownership at each overlap checkpoint.",
    "overlap_bucket_spread_values": "Normalized spread of predicted remaining work inside the dense GPU overlap bucket for each checkpoint.",
    "overlap_bucket_mean_predicted_remaining": "Average predicted remaining-step budget inside the dense GPU overlap bucket for each checkpoint.",
    "overlap_bucket_coherence_scores": "Coarse coherence score derived from the dense GPU bucket's predicted-work spread; higher is more coherent.",
    "overlap_cpu_worker_cap": "How many CPU worker slots the overlap scheduler actually allowed itself to use while the GPU was active.",
    "overlap_cpu_assignment_multiplier": "How many traces per overlap CPU worker may be handed to the CPU at a checkpoint before overflow stays on the GPU side.",
    "overlap_neighbor_priors_enabled": "Whether the overlap scheduler used nearby completed traces from the same source/pole/ring neighborhood as soft priors.",
    "overlap_cooperative_kernel_enabled": "Whether the overlap scheduler used the warp-per-trace cooperative GPU field kernel.",
    "cooperative_kernel_usage_count": "How many GPU field-sample batches were executed through the cooperative warp-per-trace kernel.",
}


def _request_preview_refresh(context: bpy.types.Context, reason: str) -> None:
    """Mark the preview dirty and optionally rebuild immediately."""
    state = runtime_state()
    state.mark_dirty(reason)

    scene_settings = context.scene.magnetic_sandbox
    if scene_settings.update_policy == "AUTO":
        # Auto mode keeps the viewport feeling live while still routing all
        # heavy work through one preview builder.
        rebuild_field_line_preview(context.scene)

    request_field_line_redraw(context)


def _benchmark_raw_values(scene_settings) -> dict[str, str]:
    """Return the raw benchmark CSV fields from the current scene settings."""
    return {
        "quality_modes": getattr(scene_settings, "field_line_benchmark_quality_modes_csv", ""),
        "max_seed_counts": getattr(scene_settings, "field_line_benchmark_max_seed_counts_csv", ""),
        "max_steps": getattr(scene_settings, "field_line_benchmark_max_steps_csv", ""),
        "step_sizes": getattr(scene_settings, "field_line_benchmark_step_sizes_csv", ""),
        "acceleration_modes": getattr(scene_settings, "field_line_benchmark_acceleration_modes_csv", ""),
        "gpu_strategies": getattr(scene_settings, "field_line_benchmark_gpu_strategies_csv", ""),
        "worker_counts": getattr(scene_settings, "field_line_benchmark_worker_counts_csv", ""),
        "min_gpu_traces": getattr(scene_settings, "field_line_benchmark_min_gpu_traces_csv", ""),
        "min_gpu_step_samples": getattr(scene_settings, "field_line_benchmark_min_gpu_step_samples_csv", ""),
        "max_gpu_point_buffer_mb": getattr(scene_settings, "field_line_benchmark_max_gpu_point_buffer_mb_csv", ""),
        "auto_epoch_trace_thresholds": getattr(
            scene_settings,
            "field_line_benchmark_auto_epoch_trace_threshold_csv",
            "",
        ),
        "auto_epoch_step_budget_thresholds": getattr(
            scene_settings,
            "field_line_benchmark_auto_epoch_step_budget_threshold_csv",
            "",
        ),
        "epoch_step_counts": getattr(scene_settings, "field_line_benchmark_epoch_step_counts_csv", ""),
        "summation_strategies": getattr(scene_settings, "field_line_benchmark_summation_strategies_csv", ""),
        "tiled_magnet_thresholds": getattr(
            scene_settings,
            "field_line_benchmark_tiled_magnet_thresholds_csv",
            "",
        ),
        "tile_sizes": getattr(scene_settings, "field_line_benchmark_tile_sizes_csv", ""),
        "hybrid_prefix_step_counts": getattr(
            scene_settings,
            "field_line_benchmark_hybrid_prefix_step_counts_csv",
            "",
        ),
        "overlap_warmup_prefix_steps": getattr(
            scene_settings,
            "field_line_benchmark_overlap_warmup_prefix_steps_csv",
            "",
        ),
        "overlap_checkpoint_step_counts": getattr(
            scene_settings,
            "field_line_benchmark_overlap_checkpoint_step_counts_csv",
            "",
        ),
        "overlap_min_bucket_traces": getattr(
            scene_settings,
            "field_line_benchmark_overlap_min_bucket_traces_csv",
            "",
        ),
        "overlap_max_bucket_spread": getattr(
            scene_settings,
            "field_line_benchmark_overlap_max_bucket_spread_csv",
            "",
        ),
        "overlap_sink_finish_thresholds": getattr(
            scene_settings,
            "field_line_benchmark_overlap_sink_finish_thresholds_csv",
            "",
        ),
        "overlap_long_tail_limits": getattr(
            scene_settings,
            "field_line_benchmark_overlap_long_tail_limits_csv",
            "",
        ),
        "overlap_cpu_reserve_threads": getattr(
            scene_settings,
            "field_line_benchmark_overlap_cpu_reserve_threads_csv",
            "",
        ),
        "overlap_cpu_assignment_multipliers": getattr(
            scene_settings,
            "field_line_benchmark_overlap_cpu_assignment_multipliers_csv",
            "",
        ),
        "overlap_enable_neighbor_priors": getattr(
            scene_settings,
            "field_line_benchmark_overlap_enable_neighbor_priors_csv",
            "",
        ),
        "overlap_enable_cooperative_kernel": getattr(
            scene_settings,
            "field_line_benchmark_overlap_enable_cooperative_kernel_csv",
            "",
        ),
    }


def _benchmark_baseline_values(scene_settings) -> dict[str, object]:
    """Capture the current performance-setting baseline for one benchmark sweep."""
    return {
        "quality_mode": getattr(scene_settings, "quality_mode", "BALANCED"),
        "field_line_global_seed_cap_enabled": bool(
            getattr(scene_settings, "field_line_global_seed_cap_enabled", True)
        ),
        "field_line_global_seed_cap": int(getattr(scene_settings, "field_line_global_seed_cap", 48)),
        "field_line_max_steps": int(getattr(scene_settings, "field_line_max_steps", 96)),
        "field_line_step_size": float(getattr(scene_settings, "field_line_step_size", 0.25)),
        "field_line_worker_count": int(getattr(scene_settings, "field_line_worker_count", 1)),
        "field_line_acceleration_mode": getattr(scene_settings, "field_line_acceleration_mode", "AUTO"),
        "field_line_gpu_strategy": getattr(scene_settings, "field_line_gpu_strategy", "AUTO"),
        "field_line_gpu_min_traces": int(getattr(scene_settings, "field_line_gpu_min_traces", 128)),
        "field_line_gpu_min_step_samples": int(getattr(scene_settings, "field_line_gpu_min_step_samples", 8_192)),
        "field_line_gpu_max_point_buffer_mb": int(getattr(scene_settings, "field_line_gpu_max_point_buffer_mb", 768)),
        "field_line_gpu_auto_epoch_trace_threshold": int(
            getattr(scene_settings, "field_line_gpu_auto_epoch_trace_threshold", 512)
        ),
        "field_line_gpu_auto_epoch_step_budget_threshold": int(
            getattr(scene_settings, "field_line_gpu_auto_epoch_step_budget_threshold", 32_768)
        ),
        "field_line_gpu_epoch_step_count": int(getattr(scene_settings, "field_line_gpu_epoch_step_count", 8)),
        "field_line_gpu_summation_strategy": getattr(scene_settings, "field_line_gpu_summation_strategy", "AUTO"),
        "field_line_gpu_tiled_magnet_threshold": int(
            getattr(scene_settings, "field_line_gpu_tiled_magnet_threshold", 32)
        ),
        "field_line_gpu_tile_size": int(getattr(scene_settings, "field_line_gpu_tile_size", 64)),
        "field_line_gpu_hybrid_prefix_step_count": int(
            getattr(scene_settings, "field_line_gpu_hybrid_prefix_step_count", 16)
        ),
        "field_line_gpu_overlap_warmup_prefix_steps": int(
            getattr(scene_settings, "field_line_gpu_overlap_warmup_prefix_steps", 8)
        ),
        "field_line_gpu_overlap_checkpoint_step_count": int(
            getattr(scene_settings, "field_line_gpu_overlap_checkpoint_step_count", 16)
        ),
        "field_line_gpu_overlap_min_bucket_traces": int(
            getattr(scene_settings, "field_line_gpu_overlap_min_bucket_traces", 128)
        ),
        "field_line_gpu_overlap_max_bucket_spread": float(
            getattr(scene_settings, "field_line_gpu_overlap_max_bucket_spread", 0.45)
        ),
        "field_line_gpu_overlap_sink_finish_score_threshold": float(
            getattr(scene_settings, "field_line_gpu_overlap_sink_finish_score_threshold", 0.75)
        ),
        "field_line_gpu_overlap_long_tail_checkpoint_limit": int(
            getattr(scene_settings, "field_line_gpu_overlap_long_tail_checkpoint_limit", 4)
        ),
        "field_line_gpu_overlap_cpu_reserve_threads": int(
            getattr(scene_settings, "field_line_gpu_overlap_cpu_reserve_threads", 2)
        ),
        "field_line_gpu_overlap_cpu_assignment_multiplier": int(
            getattr(scene_settings, "field_line_gpu_overlap_cpu_assignment_multiplier", 2)
        ),
        "field_line_gpu_overlap_enable_neighbor_priors": bool(
            getattr(scene_settings, "field_line_gpu_overlap_enable_neighbor_priors", True)
        ),
        "field_line_gpu_overlap_enable_cooperative_kernel": bool(
            getattr(scene_settings, "field_line_gpu_overlap_enable_cooperative_kernel", True)
        ),
    }


class MAGNETIC_SANDBOX_OT_mark_active_as_magnet(Operator):
    """Tag the active object as an analytic magnet source."""

    bl_idname = "magnetic_sandbox.mark_active_as_magnet"
    bl_label = "Mark Active Object as Magnet"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        return context.active_object is not None

    def execute(self, context: bpy.types.Context) -> set[str]:
        obj = context.active_object
        obj.magnetic_sandbox.is_source = True
        _request_preview_refresh(context, f"marked:{obj.name}")
        self.report({"INFO"}, f"{obj.name} is now a magnet source.")
        return {"FINISHED"}


class MAGNETIC_SANDBOX_OT_unmark_active_as_magnet(Operator):
    """Remove magnetic-source tagging from the active object."""

    bl_idname = "magnetic_sandbox.unmark_active_as_magnet"
    bl_label = "Remove Magnet Tag"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        return context.active_object is not None

    def execute(self, context: bpy.types.Context) -> set[str]:
        obj = context.active_object
        obj.magnetic_sandbox.is_source = False
        _request_preview_refresh(context, f"unmarked:{obj.name}")
        self.report({"INFO"}, f"{obj.name} is no longer a magnet source.")
        return {"FINISHED"}


class MAGNETIC_SANDBOX_OT_refresh_field(Operator):
    """Manually rebuild the current field-line preview snapshot from scratch.

    This is useful when the scene is in manual update mode or when the user
    simply wants an explicit cold rebuild while debugging or comparing
    performance settings.
    """

    bl_idname = "magnetic_sandbox.refresh_field"
    bl_label = "Refresh Build"

    def execute(self, context: bpy.types.Context) -> set[str]:
        state = runtime_state()
        state.invalidate_field_line_preview_cache()
        state.mark_dirty("manual:refresh_build")
        rebuild_field_line_preview(context.scene)
        request_field_line_redraw(context)
        self.report({"INFO"}, "Magnetic preview rebuilt from a cold trace cache.")
        return {"FINISHED"}


class MAGNETIC_SANDBOX_OT_step_magnetic_simulation(Operator):
    """Advance MagSim-owned magnetic bodies by one configured step."""

    bl_idname = "magnetic_sandbox.step_magnetic_simulation"
    bl_label = "Step Magnetic Simulation"

    def execute(self, context: bpy.types.Context) -> set[str]:
        from .simulation_bridge import step_scene_magnetic_simulation

        scene = context.scene
        result = step_scene_magnetic_simulation(scene)
        runtime_state().mark_dirty("simulation:step")
        if scene.magnetic_sandbox.update_policy == "AUTO":
            rebuild_field_line_preview(scene)
        request_field_line_redraw(context)
        self.report({"INFO"}, f"Stepped {result.body_count} magnetic body/bodies using {result.backend_name}.")
        return {"FINISHED"}


class MAGNETIC_SANDBOX_OT_toggle_magnetic_simulation_playback(Operator):
    """Run MagSim-owned magnetic bodies continuously from a viewport timer."""

    bl_idname = "magnetic_sandbox.toggle_magnetic_simulation_playback"
    bl_label = "Run Magnetic Simulation"

    _timer = None
    _last_tick_seconds = 0.0
    _accumulated_sim_seconds = 0.0
    _step_total = 0

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        scene = getattr(context, "scene", None)
        return scene is not None and getattr(scene, "magnetic_sandbox", None) is not None

    def execute(self, context: bpy.types.Context) -> set[str]:
        scene_settings = context.scene.magnetic_sandbox
        if bool(getattr(scene_settings, "simulation_live_running", False)):
            scene_settings.simulation_live_running = False
            runtime_state().clear_magnetic_simulation_session()
            request_field_line_redraw(context)
            self.report({"INFO"}, "Stopping live magnetic simulation.")
            return {"FINISHED"}

        if not bool(getattr(scene_settings, "simulation_enabled", False)):
            self.report({"WARNING"}, "Enable Magnetic Simulation before running live playback.")
            return {"CANCELLED"}

        window_manager = context.window_manager
        self._timer = window_manager.event_timer_add(
            LIVE_SIMULATION_TIMER_INTERVAL,
            window=getattr(context, "window", None),
        )
        self._last_tick_seconds = perf_counter()
        self._accumulated_sim_seconds = 0.0
        self._step_total = 0
        runtime_state().clear_magnetic_simulation_session()
        scene_settings.simulation_live_running = True
        window_manager.modal_handler_add(self)
        self.report({"INFO"}, "Live magnetic simulation started.")
        return {"RUNNING_MODAL"}

    def modal(self, context: bpy.types.Context, event) -> set[str]:
        scene = getattr(context, "scene", None)
        scene_settings = getattr(scene, "magnetic_sandbox", None) if scene is not None else None
        if event.type == "ESC":
            return self._finish(context, scene_settings, cancelled=True)
        if scene_settings is None or not bool(getattr(scene_settings, "simulation_live_running", False)):
            return self._finish(context, scene_settings)
        if not bool(getattr(scene_settings, "simulation_enabled", False)):
            return self._finish(context, scene_settings)
        if event.type != "TIMER":
            return {"PASS_THROUGH"}

        now = perf_counter()
        elapsed = min(max(now - self._last_tick_seconds, 0.0), 0.25)
        self._last_tick_seconds = now
        tick = schedule_live_simulation_tick(
            accumulated_seconds=self._accumulated_sim_seconds,
            elapsed_real_seconds=elapsed,
            speed_multiplier=float(getattr(scene_settings, "simulation_live_speed_multiplier", 1.0)),
            fixed_timestep=float(getattr(scene_settings, "simulation_fixed_timestep", 1.0 / 120.0)),
            max_steps_per_tick=LIVE_SIMULATION_MAX_STEPS_PER_TICK,
        )
        self._accumulated_sim_seconds = tick.accumulated_seconds
        if tick.step_count <= 0:
            return {"RUNNING_MODAL"}

        from .simulation_bridge import step_scene_magnetic_simulation

        result = None
        for _step_index in range(tick.step_count):
            result = step_scene_magnetic_simulation(
                scene,
                use_cached_session=True,
                update_debug_readouts=False,
            )
        self._step_total += tick.step_count
        if result is not None and result.body_count <= 0:
            return self._finish(context, scene_settings)

        if bool(getattr(scene_settings, "simulation_bake_field_lines", False)):
            runtime_state().mark_dirty(f"simulation:live:{self._step_total}")
        request_field_line_redraw(context)
        return {"RUNNING_MODAL"}

    def _finish(self, context: bpy.types.Context, scene_settings, *, cancelled: bool = False) -> set[str]:
        if scene_settings is not None:
            scene_settings.simulation_live_running = False
        runtime_state().clear_magnetic_simulation_session()
        if self._timer is not None:
            context.window_manager.event_timer_remove(self._timer)
            self._timer = None
        request_field_line_redraw(context)
        if cancelled:
            self.report({"INFO"}, "Live magnetic simulation cancelled.")
            return {"CANCELLED"}
        self.report({"INFO"}, f"Live magnetic simulation stopped after {self._step_total} step(s).")
        return {"FINISHED"}


class MAGNETIC_SANDBOX_OT_reset_magnetic_simulation(Operator):
    """Clear transient MagSim velocities so the next step starts from object defaults."""

    bl_idname = "magnetic_sandbox.reset_magnetic_simulation"
    bl_label = "Reset Magnetic Simulation"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context: bpy.types.Context) -> set[str]:
        context.scene.magnetic_sandbox.simulation_live_running = False
        runtime_state().clear_magnetic_simulation_state()
        runtime_state().mark_dirty("simulation:reset")
        request_field_line_redraw(context)
        self.report({"INFO"}, "Magnetic simulation live velocities reset to object initial values.")
        return {"FINISHED"}


class MAGNETIC_SANDBOX_OT_sample_magnetic_forces(Operator):
    """Evaluate force/torque debug values without advancing transforms."""

    bl_idname = "magnetic_sandbox.sample_magnetic_forces"
    bl_label = "Sample Magnetic Forces"

    def execute(self, context: bpy.types.Context) -> set[str]:
        from .simulation_bridge import evaluate_scene_force_torque

        results, backend_name, _native_status = evaluate_scene_force_torque(context.scene)
        request_field_line_redraw(context)
        self.report({"INFO"}, f"Sampled {len(results)} magnetic force/torque result(s) using {backend_name}.")
        return {"FINISHED"}


class MAGNETIC_SANDBOX_OT_bake_magnetic_simulation(Operator):
    """Bake magnetic simulation steps into object transform keyframes."""

    bl_idname = "magnetic_sandbox.bake_magnetic_simulation"
    bl_label = "Bake Magnetic Simulation"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context: bpy.types.Context) -> set[str]:
        from .simulation_bridge import bake_scene_magnetic_simulation

        scene = context.scene
        scene.magnetic_sandbox.simulation_live_running = False
        frame_count = int(getattr(scene.magnetic_sandbox, "simulation_bake_frame_count", 120))
        refresh_field_lines = bool(getattr(scene.magnetic_sandbox, "simulation_bake_field_lines", False))
        result = bake_scene_magnetic_simulation(
            scene,
            frame_count=frame_count,
            refresh_field_lines=refresh_field_lines,
        )
        runtime_state().mark_dirty("simulation:bake")
        request_field_line_redraw(context)
        self.report(
            {"INFO"},
            f"Baked {frame_count} magnetic simulation frame(s) for {result.body_count} body/bodies using {result.backend_name}.",
        )
        return {"FINISHED"}


class MAGNETIC_SANDBOX_OT_metric_help(Operator):
    """No-op operator used to attach hover help to metric rows."""

    bl_idname = "magnetic_sandbox.metric_help"
    bl_label = "Metric Help"
    bl_options = {"INTERNAL"}

    metric_key: StringProperty(options={"HIDDEN"})

    @classmethod
    def description(cls, _context: bpy.types.Context, properties) -> str:
        return METRIC_TOOLTIPS.get(
            getattr(properties, "metric_key", ""),
            "Metric description not yet documented.",
        )

    def execute(self, _context: bpy.types.Context) -> set[str]:
        return {"FINISHED"}


class MAGNETIC_SANDBOX_OT_select_previous_build(Operator):
    """Select the previous field-line build record in runtime history."""

    bl_idname = "magnetic_sandbox.select_previous_build"
    bl_label = "Previous Build"
    bl_options = {"INTERNAL"}

    def execute(self, context: bpy.types.Context) -> set[str]:
        runtime_state().select_previous_field_line_build()
        request_field_line_redraw(context)
        return {"FINISHED"}


class MAGNETIC_SANDBOX_OT_select_next_build(Operator):
    """Select the next field-line build record in runtime history."""

    bl_idname = "magnetic_sandbox.select_next_build"
    bl_label = "Next Build"
    bl_options = {"INTERNAL"}

    def execute(self, context: bpy.types.Context) -> set[str]:
        runtime_state().select_next_field_line_build()
        request_field_line_redraw(context)
        return {"FINISHED"}


class MAGNETIC_SANDBOX_OT_run_benchmark_tests(Operator):
    """Run a scripted series of cold preview rebuilds from the current scene."""

    bl_idname = "magnetic_sandbox.run_benchmark_tests"
    bl_label = "Run Benchmark Tests"

    def execute(self, context: bpy.types.Context) -> set[str]:
        scene = getattr(context, "scene", None)
        scene_settings = getattr(scene, "magnetic_sandbox", None)
        if scene is None or scene_settings is None:
            self.report({"ERROR"}, "No active scene settings were available for the benchmark run.")
            return {"CANCELLED"}

        try:
            config = parse_benchmark_sweep_config(_benchmark_raw_values(scene_settings))
        except ValueError as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}

        cases = build_benchmark_sweep_cases(_benchmark_baseline_values(scene_settings), config)
        if not cases:
            self.report({"WARNING"}, "Benchmark sweep produced no cases.")
            return {"CANCELLED"}

        state = runtime_state()
        state.clear_field_line_build_history()
        state.field_line_build_history_limit = max(int(state.field_line_build_history_limit), len(cases))

        window_manager = getattr(context, "window_manager", None)
        if window_manager is not None:
            window_manager.progress_begin(0, len(cases))

        try:
            for index, case in enumerate(cases, start=1):
                state.invalidate_field_line_preview_cache()
                state.clear_dirty()
                state.mark_dirty(f"benchmark:{index:03d}:{case.label}")
                rebuild_field_line_preview(scene, scene_settings_override=case.values)
                if window_manager is not None:
                    window_manager.progress_update(index)
        finally:
            state.clear_dirty()
            if window_manager is not None:
                window_manager.progress_end()

        request_field_line_redraw(context)
        self.report(
            {"INFO"},
            f"Ran {len(cases)} benchmark build(s) with temporary benchmark-only overrides and replaced the in-memory history with those results.",
        )
        return {"FINISHED"}


class _FieldLineExportOperator(Operator, ExportHelper):
    """Shared JSON export flow for build-history performance records."""

    bl_options = {"INTERNAL"}
    filename_ext = ".json"

    filter_glob: StringProperty(default="*.json", options={"HIDDEN"})

    export_selected_only = False

    @classmethod
    def poll(cls, _context: bpy.types.Context) -> bool:
        return runtime_state().selected_field_line_build is not None

    def check(self, _context: bpy.types.Context) -> bool:
        filepath = getattr(self, "filepath", "")
        if filepath:
            ensured = bpy.path.ensure_ext(filepath, self.filename_ext)
            if ensured != filepath:
                self.filepath = ensured
                return True
        return False

    def invoke(self, context: bpy.types.Context, _event) -> set[str]:
        if not getattr(self, "filepath", ""):
            self.filepath = self._default_export_path()
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, _context: bpy.types.Context) -> set[str]:
        state = runtime_state()
        payload = state.build_field_line_export_payload(
            selected_only=bool(self.export_selected_only),
            environment={
                "blender_version": bpy.app.version_string,
            },
        )
        if not payload.get("builds"):
            self.report({"WARNING"}, "No field-line build metrics are available to export.")
            return {"CANCELLED"}

        output_path = Path(self.filepath)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(
            serialize_field_line_export_payload(payload),
            encoding="utf-8",
        )
        exported_count = len(payload.get("builds", ()))
        self.report({"INFO"}, f"Exported {exported_count} build record(s) to {output_path.name}.")
        return {"FINISHED"}

    def _default_export_path(self) -> str:
        state = runtime_state()
        selected_record = state.selected_field_line_build
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        if self.export_selected_only and selected_record is not None:
            filename = f"magsim_field_line_build_{selected_record.build_id:04d}_{timestamp}.json"
        else:
            filename = f"magsim_field_line_history_{len(state.field_line_build_history):03d}_{timestamp}.json"
        try:
            blend_directory = bpy.path.abspath("//")
        except Exception:
            blend_directory = ""
        base_directory = Path(blend_directory) if blend_directory else Path.home()
        return str(base_directory / filename)


class MAGNETIC_SANDBOX_OT_export_selected_build(_FieldLineExportOperator):
    """Export the currently selected field-line build record as JSON."""

    bl_idname = "magnetic_sandbox.export_selected_build"
    bl_label = "Export Build"

    export_selected_only = True


class MAGNETIC_SANDBOX_OT_export_build_history(_FieldLineExportOperator):
    """Export the full in-memory field-line build history as JSON."""

    bl_idname = "magnetic_sandbox.export_build_history"
    bl_label = "Export History"

    export_selected_only = False


CLASSES = (
    MAGNETIC_SANDBOX_OT_mark_active_as_magnet,
    MAGNETIC_SANDBOX_OT_unmark_active_as_magnet,
    MAGNETIC_SANDBOX_OT_refresh_field,
    MAGNETIC_SANDBOX_OT_step_magnetic_simulation,
    MAGNETIC_SANDBOX_OT_toggle_magnetic_simulation_playback,
    MAGNETIC_SANDBOX_OT_reset_magnetic_simulation,
    MAGNETIC_SANDBOX_OT_sample_magnetic_forces,
    MAGNETIC_SANDBOX_OT_bake_magnetic_simulation,
    MAGNETIC_SANDBOX_OT_metric_help,
    MAGNETIC_SANDBOX_OT_select_previous_build,
    MAGNETIC_SANDBOX_OT_select_next_build,
    MAGNETIC_SANDBOX_OT_run_benchmark_tests,
    MAGNETIC_SANDBOX_OT_export_selected_build,
    MAGNETIC_SANDBOX_OT_export_build_history,
)
