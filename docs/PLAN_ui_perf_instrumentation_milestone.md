# UI / Performance Instrumentation Milestone Plan

Status: active temporary plan for the current 4-phase tuning milestone

Remove this file after all four phases below are complete and the permanent
documentation has been folded back into the normal project docs.

## Purpose

This temporary plan tracks the short-term milestone that sits between the
current GPU trace-backend work and any further push into true concurrent
CPU/GPU split execution.

The goal is to make the current system observable and tunable from inside
Blender before more backend complexity is introduced.

This milestone covers four tightly related phases:

1. instrumentation and history foundation
2. panel redesign
3. performance-data export
4. analysis support

The current backend state that this plan assumes:

- raw trace caching is part of the architecture, not an optional wrapper
- dispatch decisions should be based on uncached incremental work
- the current GPU path already supports trace-parallel, tiled, epoch, and
  hybrid prefix/tail strategies
- the current float32/raw-kernel GPU pass moved the uncached crossover much
  earlier, so the remaining tuning question is no longer "can GPU win at all?"
  but "which GPU or mixed strategy wins on representative cached scenes?"
- measured survivor behavior matters more than fixed outer-ring assumptions
  when deciding later mixed-backend work

## Goals

- make the field-line UI easier to navigate by splitting it into logical
  collapsible sections
- expose the current tuning knobs in a way that makes backend behavior visible
- collect structured per-build diagnostic and timing data inside Blender
- keep a small in-memory history of recent builds so tuning does not depend on
  one transient snapshot
- export structured performance data for offline review and for upload back
  into future agent conversations
- use measured build data to inform the next backend step, especially around
  later true concurrent CPU/GPU split execution

## Non-Goals

- redesign the underlying trace backends during this milestone
- commit to a new dispatch heuristic before the telemetry exists
- replace the current benchmark harnesses with Blender-only measurements
- add dense field-grid or successor-field tracing work
- turn the panel into a fully polished end-user UX before the tuning tools are
  proven useful

## Phase Tracker

| Phase | Status | Focus | Primary Files |
| --- | --- | --- | --- |
| 1 | completed | Structured build metrics and runtime history | `magnetic_sandbox/runtime.py`, `magnetic_sandbox/visualization/field_lines.py`, `magnetic_sandbox/solver/trace_backend.py` |
| 2 | completed | Split the UI into collapsible sub-panels | `magnetic_sandbox/panels.py`, `magnetic_sandbox/properties.py` |
| 3 | completed | Export selected-build and full-history performance data | `magnetic_sandbox/operators.py`, `magnetic_sandbox/runtime.py`, `magnetic_sandbox/panels.py` |
| 4 | in progress | Analysis support and next-step tuning workflow | docs plus any lightweight local summary helper if still justified |

## Phase 1: Instrumentation And History Foundation

### Scope

Add a structured runtime build record and enough timing hooks to explain what a
preview rebuild actually did.

### Main Work

- extend the transient runtime state with a history ring buffer for recent
  build records
- add a selected-history index or equivalent cursor for panel navigation
- define a structured build record shape instead of a single ad hoc debug
  snapshot
- add timing capture around the major rebuild stages
- thread backend/provider diagnostics and fallback reasons into that record
- keep the current "last build" view backward-compatible enough that phase 2
  can move to the new history record without throwing away useful details

### Data Categories To Capture

- build identity
  - build id
  - timestamp
  - scene revision or rebuild reason where available
- scene/request summary
  - source count
  - seed count
  - visible line count
  - new, extended, reused, and traced trace counts
- dispatch diagnostics
  - acceleration mode
  - GPU strategy
  - backend name
  - provider name
  - GPU availability
  - GPU unavailable reason
  - dispatch reason
  - fallback count
- timing buckets in milliseconds
  - total rebuild
  - scene extraction
  - settings translation
  - seed and sink generation
  - pending trace construction
  - backend trace total
  - GPU prefix total when relevant
  - GPU epoch total and compaction total when relevant
  - CPU tail total when relevant
  - geometry flattening
  - draw-group build
  - snapshot finalize / publish
- trace statistics
  - total raw steps
  - mean raw steps
  - p50 and p95 raw steps where practical
  - stop-reason counts
  - GPU-finished trace count
  - survivor count handed to CPU
- epoch statistics where available
  - epoch count
  - active traces entering and leaving each epoch
  - terminations per epoch

### Acceptance Criteria

- recent builds can be navigated in memory rather than only showing the latest
  snapshot
- the runtime record can distinguish cache reuse, CPU-only execution, GPU
  execution, and fallback-to-CPU behavior
- the current backend stages have at least coarse timing coverage
- the metrics data model is stable enough that phase 2 can render it and phase
  3 can export it without reshaping the schema again

## Phase 2: Panel Redesign

### Scope

Split the current large `Magnetics` panel into a set of Blender child panels in
a stable, documented order.

### Panel Order

1. `Visualization Controls`
2. `Magnet Controls`
3. `Performance Settings`
4. `Performance Metrics`

### Visualization Controls

This section should hold:

- `visualization_mode`
- `update_policy`
- seed count controls, including total/per-magnet behavior
- `step_size`
- `max_steps`
- seed settings
- sink settings

### Magnet Controls

Keep the active-object magnet controls together here rather than mixing them
into the scene-level tuning area.

### Performance Settings

This section should expose the current performance knobs in grouped subsections:

- General
  - quality mode
  - acceleration mode
  - GPU strategy
  - worker threads
- Dispatch
  - `min_gpu_traces`
  - `min_gpu_step_samples`
  - `max_gpu_point_buffer_bytes`
- GPU Epoch
  - `epoch_step_count`
  - `summation_strategy`
  - `tiled_magnet_threshold`
  - `tile_size`
- Hybrid
  - `prefix_step_count`

Future true concurrent CPU/GPU split controls should fit here later without
another broad panel rewrite.

### Performance Metrics

This section should show the currently selected build record and provide history
navigation.

The view should include:

- history back/forward controls
- selected build identity
- diagnostic data
- timing data
- trace statistics
- epoch statistics where available
- an export operator for current build or full history

### Acceptance Criteria

- the panel no longer depends on one long scrolling block for tuning work
- all current tuning knobs relevant to the active trace backends are visible
- build-history navigation works from Blender without restarting or relying on
  the console
- the metrics view makes it easy to tell why a build used CPU, GPU, or a
  fallback path

## Phase 3: Performance Data Export

### Scope

Export structured build metrics from Blender so tuning sessions can be reviewed
outside the session and uploaded back into future agent conversations.

### Primary Format

Use versioned JSON as the first-class export format.

Reasons:

- the build record is naturally nested
- epoch data and timing breakdowns fit JSON well
- it is easy to analyze later
- it is easy to upload for future review

### Export Modes

- export the currently selected build
- export the full in-memory history

### Suggested Top-Level Shape

```json
{
  "schema_version": 1,
  "environment": {
    "blender_version": "...",
    "python_version": "...",
    "platform": "..."
  },
  "builds": [
    {
      "build_id": 0,
      "timestamp": "...",
      "scene_summary": {},
      "settings": {},
      "diagnostics": {},
      "timings_ms": {},
      "trace_stats": {},
      "epoch_stats": {}
    }
  ]
}
```

### Acceptance Criteria

- an export operator exists in the metrics panel
- exported files include enough environment and settings context to interpret
  results later
- the schema is simple enough to remain stable across the rest of this
  milestone

## Phase 4: Analysis Support

### Scope

Make the exported data actionable for deciding the next backend step after this
milestone.

### Main Work

- document the exported fields well enough that they can be compared across
  sessions
- if still useful, add a lightweight local summary helper that condenses JSON
  exports into a short text or markdown overview
- define the review workflow for comparing:
  - CPU multicore
  - GPU trace-parallel
  - GPU tiled
  - GPU epoch
  - GPU hybrid
  - GPU overlap dynamic
- define what metrics matter most for the later true concurrent CPU/GPU split
  decision

### Analysis Priorities

- compare strategy wins against uncached incremental work rather than total
  visible trace count
- compare survivor curves rather than relying on fixed ring assumptions
- isolate when CPU-tail work helps or hurts compared with pure `GPU Epoch`
- isolate when explicit overlap is actually helping compared with pure GPU
  execution, especially when overlap-specific checkpoint and bucket metrics are
  available
- identify whether the next backend investment should target:
  - true overlap
  - smarter up-front partitioning
  - lower-level field-summation work
  - or a combination

### Acceptance Criteria

- a tuning session can be exported and reviewed without depending on ad hoc
  screenshots
- the repo docs explain how to use the recorded metrics to choose the next
  backend direction
- the project has a clearer evidence-based path toward true concurrent CPU/GPU
  split execution

## Update Rules During This Milestone

While this temporary plan exists:

- update this file when a phase starts, lands, or materially changes direction
- keep `PROGRESS.md` and `TODO_SHORT_TERM.md` aligned with the current phase
- keep `CODE_LIBRARY.md` pointing at this file so future context compaction can
  recover the active milestone quickly
- keep `AGENTS.md` pointing agents here before they make larger UI, telemetry,
  or export changes during this milestone

## Removal Condition

Delete this file after:

1. all four phases are complete
2. the durable lessons have been folded into the normal permanent docs
3. the temporary references to this file have been removed from the project
   docs

## Phase Update Log

### 2026-04-19

- Plan created.
- Phase 1 completed.
- Added a structured build-record/history model in `runtime.py`.
- Added coarse preview-build timings and active-trace summaries in
  `solver/preview_lines.py`.
- Added trace-backend timing/provider metrics in `solver/trace_backend.py`.
- Wired the current Blender snapshot/debug path to record and display the new
  metrics without waiting for the larger phase-2 panel split.
- Focused unit coverage and compile checks passed for the phase-1 changes.
- Phase 2 completed.
- Split the Blender UI into the planned visualization, magnet, performance,
  and metrics sections.
- Added nested collapsible performance subsections for dispatch, GPU Auto, GPU
  Epoch, and Hybrid settings.
- Added nested metrics subsections for diagnostics, timings, trace statistics,
  and epoch statistics, plus build-history back/forward navigation.
- Exposed the advanced GPU tuning knobs in Blender and wired them through the
  cached trace-backend construction path.
- Focused unit coverage and compile checks passed for the phase-2 changes.
- Immediate next step: begin phase 3 export support for selected-build and
  full-history performance data.
- Phase 3 completed.
- Added a versioned JSON export payload builder in `runtime.py` so export
  shape stays testable outside Blender UI code.
- Added `Export Build` and `Export History` operators plus metrics-panel
  buttons in `operators.py` and `panels.py`.
- Added focused runtime tests for selected-build export, full-history export,
  and JSON serialization.
- Phase 4 started.
- Added an in-Blender benchmark sweep section under `Performance Metrics` so
  performance-setting CSV lists can drive repeated cold rebuilds on the current
  magnet layout without leaving Blender.
- Added a pure-Python benchmark sweep planner in `benchmark_sweep.py` so the
  run-generation rules stay testable outside Blender UI code.
- Immediate next step: use the exported benchmark histories to decide whether
  the next backend work should favor smarter overlap, up-front partitioning,
  or lower-level GPU field-summation changes.

### 2026-04-23

- Extended the phase-4 metrics workflow with provider-side GPU staging
  breakdowns instead of leaving all CuPy-provider latency inside one opaque
  `trace_backend_gpu_ms` bucket.
- Added provider metrics for CuPy import/context entry, source and sink
  packing/upload, device allocation, field sampling, strength checks, sink-hit
  testing, explicit sync waits, device download, host record rebuilding, and
  related counts/byte sizes.
- Added a dedicated `GPU Provider Detail` metrics subpanel in Blender so those
  values are visible without exporting JSON first.
- Fixed the auto GPU wrapper so exported provider metrics come from the actual
  last-selected concrete provider rather than re-resolving by provider name and
  occasionally reporting the wrong epoch internals.

### 2026-04-24

- Replaced the expression-heavy CuPy field-sample and sink-hit hot paths with
  lower-level raw kernels, switched the GPU providers to `float32` by default,
  and removed weak-field termination from both the CPU and GPU tracing paths.
- Removed the per-step GPU scalar `.item()` reductions that had been forcing
  repeated sync waits inside the tracing loops.
- Fixed a raw-kernel scalar-argument packing bug that briefly produced
  impossible GPU trace paths even though the field formula itself was correct.
- Added direct CPU-vs-GPU trace-equivalence regression coverage so future
  raw-kernel refactors are checked against real CuPy execution instead of only
  benchmark timing and mock dispatch tests.
- Refreshed the outside-sandbox GPU benchmark report after that fix. The
  corrected crossover story is more conservative: `GPU Epoch` first beats the
  20-worker CPU baseline at 20 magnets and 20 seeds/magnet, `GPU Hybrid` at 20
  magnets and 32 seeds/magnet, and `GPU trace-parallel` at 32 magnets and 20
  seeds/magnet.
- Immediate next phase-4 focus: use the in-Blender benchmark sweep on real
  cached scenes to decide how `AUTO`, forced `EPOCH`, and forced `HYBRID`
  should split work now that the low-level kernel cleanup has landed.
- The first large 120-magnet Blender benchmark export answered part of that
  question: `HYBRID` is still a poor sequential handoff path, and the old AUTO
  selector was over-preferring tiled/epoch GPU modes. The current code now
  biases AUTO back toward trace-parallel on high-magnet wide-frontier requests
  while reserving epoch compaction for the deeper mid-band cases that actually
  benefited in the exported history.
- Implemented the first explicit true-overlap experiment as
  `OVERLAP_DYNAMIC`, with a dynamic GPU warmup, composite trace descriptors,
  survivor rebucketing, overlap-specific exported metrics, and a benchmarkable
  explicit UI strategy rather than folding the behavior into `AUTO` early.
- Added the first cooperative warp-per-trace CuPy provider for overlap-heavy
  and high-magnet scenes, plus overlap-specific UI controls, benchmark-sweep
  fields, metrics-panel diagnostics, and export fields.
- Refreshed the outside-sandbox GPU benchmark report with
  `GPU overlap dynamic`. In the current uncached matrix it first beats CPU at
  32 seeds/magnet for 4 magnets, 4 seeds/magnet for 8 magnets, 4
  seeds/magnet for 20 magnets, and 1 seed/magnet for 32 magnets, while tiled
  and epoch-only paths still win several heavier uncached scenarios.
- Immediate next phase-4 focus: use the new overlap metrics and in-Blender
  benchmark sweep to decide whether the next mixed-backend work should favor
  better overlap bucketing, broader cooperative-kernel use, smarter
  partitioning, or later `AUTO` integration for parts of the overlap policy.
