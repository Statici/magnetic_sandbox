"""Helpers for building in-Blender performance benchmark sweeps.

The benchmark UI intentionally exposes comma-separated list fields instead of a
full matrix editor. This module turns those text fields into a practical set of
benchmark cases without exploding into an unbounded Cartesian product.

Current sweep semantics:

- workload-side fields (`quality`, `max seeds`, `max steps`, `step size`) form
  lightweight workload variants
- each workload variant then gets the relevant CPU/AUTO/GPU performance sweeps
- `CPU_ONLY` in the acceleration-mode list enables a pure CPU worker sweep
- `AUTO` enables one AUTO baseline plus one-at-a-time threshold sweeps
- `GPU_PREFERRED` enables forced GPU strategy sweeps
- epoch and hybrid-only knobs are expanded only for the strategies that
  actually use them

The resulting cases are deduplicated and labeled so the exported build history
can still be analyzed after the run.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable

QUALITY_MODE_VALUES = ("FAST", "BALANCED", "QUALITY")
ACCELERATION_MODE_VALUES = ("AUTO", "CPU_ONLY", "GPU_PREFERRED")
GPU_STRATEGY_VALUES = ("AUTO", "TRACE_PARALLEL", "TILED", "EPOCH", "HYBRID")
SUMMATION_STRATEGY_VALUES = ("AUTO", "TRACE_PARALLEL", "TILED")

DEFAULT_BENCHMARK_QUALITY_MODES_CSV = "BALANCED"
DEFAULT_BENCHMARK_MAX_SEEDS_CSV = "48"
DEFAULT_BENCHMARK_MAX_STEPS_CSV = "96"
DEFAULT_BENCHMARK_STEP_SIZES_CSV = "0.25"
DEFAULT_BENCHMARK_ACCELERATION_MODES_CSV = "CPU_ONLY,AUTO,GPU_PREFERRED"
DEFAULT_BENCHMARK_GPU_STRATEGIES_CSV = "AUTO,TRACE_PARALLEL,TILED,EPOCH,HYBRID"
DEFAULT_BENCHMARK_WORKER_COUNTS_CSV = "1,4,8,16,20"
DEFAULT_BENCHMARK_MIN_GPU_TRACES_CSV = "1024"
DEFAULT_BENCHMARK_MIN_GPU_STEP_SAMPLES_CSV = "8192"
DEFAULT_BENCHMARK_MAX_GPU_POINT_BUFFER_MB_CSV = "768"
DEFAULT_BENCHMARK_AUTO_EPOCH_TRACE_THRESHOLD_CSV = "512"
DEFAULT_BENCHMARK_AUTO_EPOCH_STEP_BUDGET_CSV = "32768"
DEFAULT_BENCHMARK_EPOCH_STEP_COUNTS_CSV = "4,8,16,32"
DEFAULT_BENCHMARK_SUMMATION_STRATEGIES_CSV = "AUTO"
DEFAULT_BENCHMARK_TILED_MAGNET_THRESHOLDS_CSV = "32"
DEFAULT_BENCHMARK_TILE_SIZES_CSV = "64"
DEFAULT_BENCHMARK_HYBRID_PREFIX_STEP_COUNTS_CSV = "8,16,32,64"


@dataclass(frozen=True)
class BenchmarkSweepCase:
    """One benchmark rebuild with a stable label and concrete scene settings."""

    label: str
    values: dict[str, Any]


@dataclass(frozen=True)
class BenchmarkSweepConfig:
    """Parsed benchmark sweep inputs from the Blender UI."""

    quality_modes: tuple[str, ...]
    max_seed_counts: tuple[int, ...]
    max_steps: tuple[int, ...]
    step_sizes: tuple[float, ...]
    acceleration_modes: tuple[str, ...]
    gpu_strategies: tuple[str, ...]
    worker_counts: tuple[int, ...]
    min_gpu_traces: tuple[int, ...]
    min_gpu_step_samples: tuple[int, ...]
    max_gpu_point_buffer_mb: tuple[int, ...]
    auto_epoch_trace_thresholds: tuple[int, ...]
    auto_epoch_step_budget_thresholds: tuple[int, ...]
    epoch_step_counts: tuple[int, ...]
    summation_strategies: tuple[str, ...]
    tiled_magnet_thresholds: tuple[int, ...]
    tile_sizes: tuple[int, ...]
    hybrid_prefix_step_counts: tuple[int, ...]


def parse_benchmark_sweep_config(raw_values: dict[str, str]) -> BenchmarkSweepConfig:
    """Parse UI text fields into one validated benchmark sweep config."""
    return BenchmarkSweepConfig(
        quality_modes=_parse_enum_csv(
            raw_values.get("quality_modes", ""),
            QUALITY_MODE_VALUES,
            default=(DEFAULT_BENCHMARK_QUALITY_MODES_CSV,),
            field_name="Quality Modes",
        ),
        max_seed_counts=_parse_int_csv(
            raw_values.get("max_seed_counts", ""),
            default=(48,),
            field_name="Max Seeds",
        ),
        max_steps=_parse_int_csv(
            raw_values.get("max_steps", ""),
            default=(96,),
            field_name="Max Steps",
        ),
        step_sizes=_parse_float_csv(
            raw_values.get("step_sizes", ""),
            default=(0.25,),
            field_name="Step Sizes",
        ),
        acceleration_modes=_parse_enum_csv(
            raw_values.get("acceleration_modes", ""),
            ACCELERATION_MODE_VALUES,
            default=tuple(DEFAULT_BENCHMARK_ACCELERATION_MODES_CSV.split(",")),
            field_name="Acceleration Modes",
        ),
        gpu_strategies=_parse_enum_csv(
            raw_values.get("gpu_strategies", ""),
            GPU_STRATEGY_VALUES,
            default=tuple(DEFAULT_BENCHMARK_GPU_STRATEGIES_CSV.split(",")),
            field_name="GPU Strategies",
        ),
        worker_counts=_parse_int_csv(
            raw_values.get("worker_counts", ""),
            default=(1, 4, 8, 16, 20),
            field_name="Worker Counts",
        ),
        min_gpu_traces=_parse_int_csv(
            raw_values.get("min_gpu_traces", ""),
            default=(1024,),
            field_name="Min GPU Traces",
        ),
        min_gpu_step_samples=_parse_int_csv(
            raw_values.get("min_gpu_step_samples", ""),
            default=(8192,),
            field_name="Min GPU Step Samples",
        ),
        max_gpu_point_buffer_mb=_parse_int_csv(
            raw_values.get("max_gpu_point_buffer_mb", ""),
            default=(768,),
            field_name="Max GPU Point Buffer (MB)",
        ),
        auto_epoch_trace_thresholds=_parse_int_csv(
            raw_values.get("auto_epoch_trace_thresholds", ""),
            default=(512,),
            field_name="Auto Epoch Trace Thresholds",
        ),
        auto_epoch_step_budget_thresholds=_parse_int_csv(
            raw_values.get("auto_epoch_step_budget_thresholds", ""),
            default=(32768,),
            field_name="Auto Epoch Step Budgets",
        ),
        epoch_step_counts=_parse_int_csv(
            raw_values.get("epoch_step_counts", ""),
            default=(4, 8, 16, 32),
            field_name="Epoch Step Counts",
        ),
        summation_strategies=_parse_enum_csv(
            raw_values.get("summation_strategies", ""),
            SUMMATION_STRATEGY_VALUES,
            default=(DEFAULT_BENCHMARK_SUMMATION_STRATEGIES_CSV,),
            field_name="Summation Strategies",
        ),
        tiled_magnet_thresholds=_parse_int_csv(
            raw_values.get("tiled_magnet_thresholds", ""),
            default=(32,),
            field_name="Tiled Magnet Thresholds",
        ),
        tile_sizes=_parse_int_csv(
            raw_values.get("tile_sizes", ""),
            default=(64,),
            field_name="Tile Sizes",
        ),
        hybrid_prefix_step_counts=_parse_int_csv(
            raw_values.get("hybrid_prefix_step_counts", ""),
            default=(8, 16, 32, 64),
            field_name="Hybrid Prefix Step Counts",
        ),
    )


def build_benchmark_sweep_cases(
    baseline_values: dict[str, Any],
    config: BenchmarkSweepConfig,
) -> tuple[BenchmarkSweepCase, ...]:
    """Build a practical benchmark sweep from one current scene baseline."""
    cases: list[BenchmarkSweepCase] = []
    seen_keys: set[tuple[tuple[str, Any], ...]] = set()

    def add_case(base_values: dict[str, Any], label: str, **overrides: Any) -> None:
        values = dict(base_values)
        values.update(overrides)
        key = tuple(sorted(values.items()))
        if key in seen_keys:
            return
        seen_keys.add(key)
        cases.append(BenchmarkSweepCase(label=label, values=values))

    workload_variants: list[tuple[str, dict[str, Any]]] = [("baseline", dict(baseline_values))]
    seen_workloads: set[tuple[tuple[str, Any], ...]] = {tuple(sorted(baseline_values.items()))}

    def add_workload_variant(label: str, **overrides: Any) -> None:
        values = dict(baseline_values)
        values.update(overrides)
        key = tuple(sorted(values.items()))
        if key in seen_workloads:
            return
        seen_workloads.add(key)
        workload_variants.append((label, values))

    for quality_mode in config.quality_modes:
        add_workload_variant(f"quality={quality_mode}", quality_mode=quality_mode)
    for max_seed_count in config.max_seed_counts:
        add_workload_variant(f"max_seeds={max_seed_count}", field_line_seed_count=max_seed_count)
    for max_steps in config.max_steps:
        add_workload_variant(f"max_steps={max_steps}", field_line_max_steps=max_steps)
    for step_size in config.step_sizes:
        add_workload_variant(f"step_size={_format_number(step_size)}", field_line_step_size=step_size)

    for workload_label, workload_values in workload_variants:
        label_prefix = "" if workload_label == "baseline" else f"{workload_label}|"
        add_case(workload_values, f"{label_prefix}baseline")

        _add_performance_cases(
            add_case=add_case,
            base_values=workload_values,
            label_prefix=label_prefix,
            config=config,
        )

    return tuple(cases)


def _add_performance_cases(
    *,
    add_case,
    base_values: dict[str, Any],
    label_prefix: str,
    config: BenchmarkSweepConfig,
) -> None:
    if "CPU_ONLY" in config.acceleration_modes:
        for worker_count in config.worker_counts:
            add_case(
                base_values,
                f"{label_prefix}cpu_only:workers={worker_count}",
                field_line_acceleration_mode="CPU_ONLY",
                field_line_gpu_strategy="AUTO",
                field_line_worker_count=worker_count,
            )

    if "AUTO" in config.acceleration_modes:
        add_case(
            base_values,
            f"{label_prefix}auto:baseline",
            field_line_acceleration_mode="AUTO",
            field_line_gpu_strategy="AUTO",
        )
        for value in config.min_gpu_traces:
            add_case(
                base_values,
                f"{label_prefix}auto:min_gpu_traces={value}",
                field_line_acceleration_mode="AUTO",
                field_line_gpu_strategy="AUTO",
                field_line_gpu_min_traces=value,
            )
        for value in config.min_gpu_step_samples:
            add_case(
                base_values,
                f"{label_prefix}auto:min_gpu_step_samples={value}",
                field_line_acceleration_mode="AUTO",
                field_line_gpu_strategy="AUTO",
                field_line_gpu_min_step_samples=value,
            )
        for value in config.max_gpu_point_buffer_mb:
            add_case(
                base_values,
                f"{label_prefix}auto:max_gpu_point_buffer_mb={value}",
                field_line_acceleration_mode="AUTO",
                field_line_gpu_strategy="AUTO",
                field_line_gpu_max_point_buffer_mb=value,
            )
        for value in config.auto_epoch_trace_thresholds:
            add_case(
                base_values,
                f"{label_prefix}auto:epoch_trace_threshold={value}",
                field_line_acceleration_mode="AUTO",
                field_line_gpu_strategy="AUTO",
                field_line_gpu_auto_epoch_trace_threshold=value,
            )
        for value in config.auto_epoch_step_budget_thresholds:
            add_case(
                base_values,
                f"{label_prefix}auto:epoch_step_budget_threshold={value}",
                field_line_acceleration_mode="AUTO",
                field_line_gpu_strategy="AUTO",
                field_line_gpu_auto_epoch_step_budget_threshold=value,
            )

    if "GPU_PREFERRED" in config.acceleration_modes:
        for strategy in config.gpu_strategies:
            add_case(
                base_values,
                f"{label_prefix}gpu_preferred:{strategy.lower()}",
                field_line_acceleration_mode="GPU_PREFERRED",
                field_line_gpu_strategy=strategy,
            )

        if "TILED" in config.gpu_strategies:
            for tile_size in config.tile_sizes:
                add_case(
                    base_values,
                    f"{label_prefix}gpu_tiled:tile_size={tile_size}",
                    field_line_acceleration_mode="GPU_PREFERRED",
                    field_line_gpu_strategy="TILED",
                    field_line_gpu_tile_size=tile_size,
                )

        if "EPOCH" in config.gpu_strategies:
            for epoch_step_count in config.epoch_step_counts:
                add_case(
                    base_values,
                    f"{label_prefix}gpu_epoch:epoch_steps={epoch_step_count}",
                    field_line_acceleration_mode="GPU_PREFERRED",
                    field_line_gpu_strategy="EPOCH",
                    field_line_gpu_epoch_step_count=epoch_step_count,
                )
            for strategy in config.summation_strategies:
                add_case(
                    base_values,
                    f"{label_prefix}gpu_epoch:summation={strategy.lower()}",
                    field_line_acceleration_mode="GPU_PREFERRED",
                    field_line_gpu_strategy="EPOCH",
                    field_line_gpu_summation_strategy=strategy,
                )
            for value in config.tiled_magnet_thresholds:
                add_case(
                    base_values,
                    f"{label_prefix}gpu_epoch:tiled_threshold={value}",
                    field_line_acceleration_mode="GPU_PREFERRED",
                    field_line_gpu_strategy="EPOCH",
                    field_line_gpu_summation_strategy="AUTO",
                    field_line_gpu_tiled_magnet_threshold=value,
                )
            for tile_size in config.tile_sizes:
                add_case(
                    base_values,
                    f"{label_prefix}gpu_epoch:tile_size={tile_size}",
                    field_line_acceleration_mode="GPU_PREFERRED",
                    field_line_gpu_strategy="EPOCH",
                    field_line_gpu_summation_strategy="TILED",
                    field_line_gpu_tile_size=tile_size,
                )

        if "HYBRID" in config.gpu_strategies:
            for prefix_step_count in config.hybrid_prefix_step_counts:
                add_case(
                    base_values,
                    f"{label_prefix}gpu_hybrid:prefix_steps={prefix_step_count}",
                    field_line_acceleration_mode="GPU_PREFERRED",
                    field_line_gpu_strategy="HYBRID",
                    field_line_gpu_hybrid_prefix_step_count=prefix_step_count,
                )
            for epoch_step_count in config.epoch_step_counts:
                add_case(
                    base_values,
                    f"{label_prefix}gpu_hybrid:epoch_steps={epoch_step_count}",
                    field_line_acceleration_mode="GPU_PREFERRED",
                    field_line_gpu_strategy="HYBRID",
                    field_line_gpu_epoch_step_count=epoch_step_count,
                )
            for strategy in config.summation_strategies:
                add_case(
                    base_values,
                    f"{label_prefix}gpu_hybrid:summation={strategy.lower()}",
                    field_line_acceleration_mode="GPU_PREFERRED",
                    field_line_gpu_strategy="HYBRID",
                    field_line_gpu_summation_strategy=strategy,
                )


def _parse_enum_csv(
    raw_value: str,
    allowed_values: Iterable[str],
    *,
    default: tuple[str, ...],
    field_name: str,
) -> tuple[str, ...]:
    allowed = {value.upper(): value for value in allowed_values}
    tokens = _split_csv(raw_value)
    if not tokens:
        return _dedupe(default)

    parsed: list[str] = []
    for token in tokens:
        key = token.upper()
        if key not in allowed:
            allowed_label = ", ".join(allowed.values())
            raise ValueError(f"{field_name} contains '{token}', expected one of: {allowed_label}.")
        parsed.append(allowed[key])
    return _dedupe(parsed)


def _parse_int_csv(
    raw_value: str,
    *,
    default: tuple[int, ...],
    field_name: str,
) -> tuple[int, ...]:
    tokens = _split_csv(raw_value)
    if not tokens:
        return _dedupe(default)

    parsed: list[int] = []
    for token in tokens:
        try:
            value = int(token)
        except ValueError as exc:
            raise ValueError(f"{field_name} contains '{token}', expected integers.") from exc
        if value <= 0:
            raise ValueError(f"{field_name} contains '{token}', expected values greater than 0.")
        parsed.append(value)
    return _dedupe(parsed)


def _parse_float_csv(
    raw_value: str,
    *,
    default: tuple[float, ...],
    field_name: str,
) -> tuple[float, ...]:
    tokens = _split_csv(raw_value)
    if not tokens:
        return _dedupe(default)

    parsed: list[float] = []
    for token in tokens:
        try:
            value = float(token)
        except ValueError as exc:
            raise ValueError(f"{field_name} contains '{token}', expected numbers.") from exc
        if value <= 0.0:
            raise ValueError(f"{field_name} contains '{token}', expected values greater than 0.")
        parsed.append(value)
    return _dedupe(parsed)


def _split_csv(raw_value: str) -> list[str]:
    return [token.strip() for token in str(raw_value).split(",") if token.strip()]


def _dedupe(values: Iterable[Any]) -> tuple[Any, ...]:
    ordered: list[Any] = []
    seen: set[Any] = set()
    for value in values:
        if value in seen:
            continue
        seen.add(value)
        ordered.append(value)
    return tuple(ordered)


def _format_number(value: float) -> str:
    return f"{value:g}"
