from magnetic_sandbox.benchmark_sweep import (
    BenchmarkSweepConfig,
    build_benchmark_sweep_cases,
    parse_benchmark_sweep_config,
)


def _baseline_values() -> dict[str, object]:
    return {
        "quality_mode": "BALANCED",
        "field_line_global_seed_cap_enabled": True,
        "field_line_global_seed_cap": 48,
        "field_line_max_steps": 96,
        "field_line_step_size": 0.25,
        "field_line_worker_count": 20,
        "field_line_acceleration_mode": "AUTO",
        "field_line_gpu_strategy": "AUTO",
        "field_line_gpu_min_traces": 1024,
        "field_line_gpu_min_step_samples": 8192,
        "field_line_gpu_max_point_buffer_mb": 768,
        "field_line_gpu_auto_epoch_trace_threshold": 512,
        "field_line_gpu_auto_epoch_step_budget_threshold": 32768,
        "field_line_gpu_epoch_step_count": 8,
        "field_line_gpu_summation_strategy": "AUTO",
        "field_line_gpu_tiled_magnet_threshold": 32,
        "field_line_gpu_tile_size": 64,
        "field_line_gpu_hybrid_prefix_step_count": 16,
        "field_line_gpu_overlap_warmup_prefix_steps": 8,
        "field_line_gpu_overlap_checkpoint_step_count": 16,
        "field_line_gpu_overlap_min_bucket_traces": 128,
        "field_line_gpu_overlap_max_bucket_spread": 0.45,
        "field_line_gpu_overlap_sink_finish_score_threshold": 0.75,
        "field_line_gpu_overlap_long_tail_checkpoint_limit": 4,
        "field_line_gpu_overlap_cpu_reserve_threads": 2,
        "field_line_gpu_overlap_cpu_assignment_multiplier": 2,
        "field_line_gpu_overlap_enable_neighbor_priors": True,
        "field_line_gpu_overlap_enable_cooperative_kernel": True,
    }


def test_parse_benchmark_sweep_config_uses_defaults_for_blank_fields() -> None:
    config = parse_benchmark_sweep_config({})

    assert config.quality_modes == ("BALANCED",)
    assert config.max_seed_counts == (48,)
    assert config.max_steps == (96,)
    assert config.step_sizes == (0.25,)
    assert config.acceleration_modes == ("CPU_ONLY", "AUTO", "GPU_PREFERRED")
    assert config.gpu_strategies == ("AUTO", "TRACE_PARALLEL", "TILED", "EPOCH", "HYBRID", "OVERLAP_DYNAMIC")
    assert config.worker_counts == (1, 4, 8, 16, 20)
    assert config.epoch_step_counts == (4, 8, 16, 32)
    assert config.hybrid_prefix_step_counts == (8, 16, 32, 64)
    assert config.overlap_warmup_prefix_steps == (8,)
    assert config.overlap_cpu_assignment_multipliers == (2,)
    assert config.overlap_enable_cooperative_kernel == (True,)


def test_parse_benchmark_sweep_config_rejects_unknown_enum_values() -> None:
    try:
        parse_benchmark_sweep_config({"gpu_strategies": "AUTO,NOT_A_MODE"})
    except ValueError as exc:
        assert "GPU Strategies" in str(exc)
    else:
        raise AssertionError("Expected ValueError for an unknown GPU strategy.")


def test_parse_benchmark_sweep_config_rejects_invalid_step_sizes() -> None:
    try:
        parse_benchmark_sweep_config({"step_sizes": "0.25,nope"})
    except ValueError as exc:
        assert "Step Sizes" in str(exc)
    else:
        raise AssertionError("Expected ValueError for an invalid step size.")


def test_build_benchmark_sweep_cases_generates_practical_strategy_sweeps() -> None:
    config = BenchmarkSweepConfig(
        quality_modes=("BALANCED",),
        max_seed_counts=(48, 96),
        max_steps=(96, 192),
        step_sizes=(0.25, 0.5),
        acceleration_modes=("CPU_ONLY", "AUTO", "GPU_PREFERRED"),
        gpu_strategies=("AUTO", "EPOCH", "HYBRID", "OVERLAP_DYNAMIC"),
        worker_counts=(1, 4),
        min_gpu_traces=(1024, 2048),
        min_gpu_step_samples=(8192,),
        max_gpu_point_buffer_mb=(768,),
        auto_epoch_trace_thresholds=(512,),
        auto_epoch_step_budget_thresholds=(32768,),
        epoch_step_counts=(4, 8),
        summation_strategies=("AUTO", "TILED"),
        tiled_magnet_thresholds=(32,),
        tile_sizes=(64, 96),
        hybrid_prefix_step_counts=(8, 16),
        overlap_warmup_prefix_steps=(8,),
        overlap_checkpoint_step_counts=(16,),
        overlap_min_bucket_traces=(128,),
        overlap_max_bucket_spread=(0.45,),
        overlap_sink_finish_thresholds=(0.75,),
        overlap_long_tail_limits=(4,),
        overlap_cpu_reserve_threads=(2,),
        overlap_cpu_assignment_multipliers=(3,),
        overlap_enable_neighbor_priors=(True,),
        overlap_enable_cooperative_kernel=(True,),
    )

    cases = build_benchmark_sweep_cases(_baseline_values(), config)
    labels = {case.label for case in cases}

    assert "baseline" in labels
    assert "cpu_only:workers=1" in labels
    assert "cpu_only:workers=4" in labels
    assert "auto:baseline" not in labels
    assert "global_seed_cap=96|baseline" in labels
    assert "max_steps=192|gpu_preferred:epoch" in labels
    assert "step_size=0.5|gpu_hybrid:prefix_steps=8" in labels
    assert "auto:min_gpu_traces=2048" in labels
    assert "gpu_preferred:auto" in labels
    assert "gpu_preferred:epoch" in labels
    assert "gpu_epoch:epoch_steps=4" in labels
    assert "gpu_epoch:summation=tiled" in labels
    assert "gpu_epoch:tile_size=96" in labels
    assert "gpu_preferred:hybrid" in labels
    assert "gpu_hybrid:prefix_steps=8" in labels
    assert "gpu_hybrid:epoch_steps=4" in labels
    assert "gpu_preferred:overlap_dynamic" in labels
    assert "gpu_overlap:cpu_assign_mult=3" in labels


def test_build_benchmark_sweep_cases_dedupes_identical_cases() -> None:
    config = BenchmarkSweepConfig(
        quality_modes=("BALANCED", "BALANCED"),
        max_seed_counts=(48, 48),
        max_steps=(96, 96),
        step_sizes=(0.25, 0.25),
        acceleration_modes=("CPU_ONLY",),
        gpu_strategies=("AUTO",),
        worker_counts=(20, 20),
        min_gpu_traces=(1024,),
        min_gpu_step_samples=(8192,),
        max_gpu_point_buffer_mb=(768,),
        auto_epoch_trace_thresholds=(512,),
        auto_epoch_step_budget_thresholds=(32768,),
        epoch_step_counts=(8,),
        summation_strategies=("AUTO",),
        tiled_magnet_thresholds=(32,),
        tile_sizes=(64,),
        hybrid_prefix_step_counts=(16,),
        overlap_warmup_prefix_steps=(8,),
        overlap_checkpoint_step_counts=(16,),
        overlap_min_bucket_traces=(128,),
        overlap_max_bucket_spread=(0.45,),
        overlap_sink_finish_thresholds=(0.75,),
        overlap_long_tail_limits=(4,),
        overlap_cpu_reserve_threads=(2,),
        overlap_cpu_assignment_multipliers=(2,),
        overlap_enable_neighbor_priors=(True,),
        overlap_enable_cooperative_kernel=(True,),
    )

    cases = build_benchmark_sweep_cases(_baseline_values(), config)

    assert [case.label for case in cases] == ["baseline", "cpu_only:workers=20"]
