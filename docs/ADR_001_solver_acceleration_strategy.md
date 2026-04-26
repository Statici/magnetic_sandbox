# ADR 001: Solver Acceleration Strategy

## Status

Accepted

## Date

2026-04-06

## Context

The current field-line preview is implemented in Python and evaluates the field
directly while tracing lines. That has been useful for validating UX, update
flow, seed placement, sink behavior, and Blender integration, but it is not a
viable long-term path for scenes with dozens or hundreds of magnets.

The main constraints are:

- Blender integration is Python-first
- Blender's main thread must stay responsive during scene interaction
- Python threads are a poor fit for heavy Blender-side compute work
- not every user has a strong discrete GPU
- GPU acceleration is still important when available
- the project should remain cross-platform and Blender-friendly
- the solver should stay replaceable without rewriting the Blender UI layer

The project therefore needs an acceleration plan that:

- improves performance on ordinary multicore CPUs
- takes advantage of GPUs when helpful
- keeps GPU support optional rather than mandatory
- avoids locking the add-on to one vendor or one graphics API
- remains compatible with a future rigid-body permanent-magnet simulation bridge

## Decision

Use a staged hybrid architecture:

1. keep Blender orchestration, scene extraction, UI, cache invalidation, and
   viewport drawing in Python
2. move heavy field-evaluation work into a native multicore solver backend
3. treat GPU acceleration as a second backend focused on batched field
   evaluation and cache updates
4. keep field-line tracing on the CPU at first, but move it into the solver
   backend rather than leaving Blender-side Python in the hot path
5. require accelerated field-line tracing to run as backend-owned complete trace
   jobs from seed to finished polyline
6. design the solver boundary so CPU and GPU backends can coexist behind the
   same request/response interface

In short:

- CPU-native acceleration first
- GPU acceleration second
- Python remains the coordinator, not the hot path
- accelerated field lines should be traced start-to-finish inside the backend
- Blender should only submit complete trace jobs and receive completed traces

This ADR should be read alongside [DESIGN_rigid_body_simulation_bridge.md](/c:/Users/htregill/Downloads/Blender_magsim/docs/DESIGN_rigid_body_simulation_bridge.md), because current acceleration work must remain reusable for future force/torque queries rather than only viewport rendering.

Update: the first force/torque seam now exists in
`magnetic_sandbox.solver.dynamics`, with an optional native C ABI core scaffold
under `native/magsim_core`. The native bridge direction remains compatible with
this ADR: Python orchestrates Blender state, while reusable numeric work moves
behind backend boundaries.

## Why This Decision

### Native multicore comes first

The first large performance win should come from batching field calculations in
native code and parallelizing them across CPU cores.

This is the best first step because it:

- helps users with weak or integrated GPUs
- avoids making the add-on GPU-dependent
- is a better fit for branchy or irregular work than an all-GPU first design
- gives a straightforward path for benchmarking and regression testing
- keeps the Blender-facing code simpler during early optimization work

Likely early native targets:

- evaluating many sample points at once
- rebuilding or updating cache tiles
- accumulating field contributions from many magnets
- computing field samples for multiple seeds in batches

### GPU remains important, but not first

GPU acceleration is still a major goal, especially for large batches of regular
work such as:

- cache-tile fills
- cache-tile updates after magnet edits
- dense sample-field evaluation on regular grids
- scalar-field slices and similar texture-like outputs

However, a GPU-first plan is not the best next step because:

- not all users have a GPU that gives meaningful speedups
- branch-heavy streamline tracing is less natural than regular batched kernels
- Blender portability is better when the add-on is not built around a vendor-
  specific stack like CUDA
- using the GPU well usually works best when the problem has already been
  reshaped into batched jobs

That reshaping work will also benefit the CPU backend.

### Keep tracing on the CPU initially

Field-line tracing currently has variable-length paths, sink termination, seed
heuristics, and user-facing controls that are easier to evolve on the CPU than
on the GPU.

Moving the entire tracer to the GPU too early would increase complexity in the
least stable part of the system. A better plan is:

- keep the tracer logic on the CPU for now
- move the tracing loop into a native CPU backend when field-line acceleration
  begins
- require field-line acceleration to submit complete trace jobs to the backend
  and receive only completed traces back
- keep the batch field-evaluation seam separate for non-tracing workloads
- revisit GPU tracing only if profiling later proves it is worth the added
  complexity

## Chosen Architecture

### Layer 1: Blender / Python orchestration

Responsibilities:

- extract magnet data from the scene
- track dirty state and invalidation
- choose preview settings and quality modes
- request work from the solver backend
- receive completed traces or other non-tracing sampled outputs and build
  viewport batches
- expose user-facing controls

This layer should not perform heavy numeric loops once the native backend
exists.

### Layer 2: Backend-neutral solver interface

The Python side should talk to a solver interface that accepts plain arrays and
compact requests such as:

- source list
- sample positions
- cache-update requests
- tile-fill requests
- complete field-line trace jobs

For field-line work, the backend interface should accept only complete trace
jobs and should return only completed traces.

This interface should be designed so multiple backends can satisfy it:

- Python reference backend
- native multicore backend
- optional GPU-accelerated backend

### Layer 3: Native multicore backend

This backend is the first production acceleration target.

Responsibilities:

- batch field evaluation
- full field-line trace jobs on the CPU
- source-contribution accumulation
- cache-tile fill and update work
- optional spatial indexing or culling
- multithreaded execution across CPU cores

Recommended implementation choices:

- C++ or Rust
- parallel loops with OpenMP, oneTBB, Rayon, or equivalent
- plain array-oriented data structures
- minimal Blender coupling

### Layer 4: Optional GPU backend

This backend is intended for large regular workloads.

Early GPU targets:

- fill/update sampled cache tiles
- evaluate large arrays of field points
- generate scalar textures or slice data

The GPU backend should stay optional and should be built around Blender-friendly
or cross-platform paths rather than a CUDA-only design.

## Data-Oriented Design Guidance

To make both CPU and GPU acceleration effective, solver work should be batched.

Preferred data shape:

- structure-of-arrays or tightly packed plain arrays
- explicit source arrays for position, size, axis, strength, and shape
- explicit sample arrays for positions and output vectors
- explicit cache tile requests rather than ad hoc single-point calls

Avoid:

- Python object graphs in the hot path
- per-sample Python callbacks
- repeated crossing of the Python/native boundary for tiny jobs
- any field-line design that does not keep complete traces fully backend-owned

## Concurrency Guidance

### Inside Blender

Blender-facing Python code should remain light and should avoid heavy threaded
compute in-process.

Use Python mainly to:

- queue work
- gather scene data
- apply finished results

### Native backend parallelism

Parallelize first across:

- independent complete field-line trace jobs seeded from different start points
- sample points
- cache nodes
- changed magnets when applying deltas
- independent tiles

This gives a cleaner performance model than trying to parallelize tiny pieces of
control-flow-heavy tracing in Python while complete traces are supposed to
remain backend-owned.

### Optional out-of-process execution

If Blender responsiveness becomes a bigger problem than raw solver throughput,
the same backend-neutral interface can be used from a persistent worker process.

That is an implementation option, not the first requirement.

## Consequences

### Positive

- better performance on systems without strong GPUs
- cleaner path to using all CPU cores
- optional GPU acceleration without making it mandatory
- lower vendor lock-in risk
- easier benchmarking against the current Python reference implementation
- preserves the existing Python/Blender integration layer

### Negative

- requires native build tooling and packaging work
- increases project complexity relative to a pure Python add-on
- introduces a backend API that must be maintained carefully
- GPU support will still require additional work after the CPU backend lands

## Alternatives Considered

### Pure Python optimization only

Rejected as the main strategy.

Reason:

- useful for cleanup and batching
- insufficient for the target scene sizes by itself

### GPU-first implementation

Rejected as the first acceleration milestone.

Reason:

- excludes or underserves some users
- complicates development before the batching model is stable
- is less friendly for irregular tracing control flow

### CUDA-first implementation

Rejected.

Reason:

- too vendor-specific for a general Blender add-on

### Keep everything inside Blender-side Python threads

Rejected.

Reason:

- poor fit for Blender's threading constraints
- still leaves Python as the hot path

## Near-Term Plan

1. keep the current Python solver as the reference implementation
2. keep batched field evaluation as a reusable primitive for regular sample
   workloads
3. define backend interfaces for both batched field evaluation and backend-owned
   complete field-line trace jobs
4. implement a native multicore backend behind those interfaces
5. benchmark it against the Python reference on representative scenes
6. add an optional GPU backend for regular batched jobs once the data flow is
   stable

## Notes For Future Work

- integrated GPUs may still help for sufficiently regular batched work, but the
  project should never depend on GPU acceleration being present or worthwhile
- if GPU acceleration is later added, prefer using it for regular cache work
  before attempting fully GPU-driven streamline tracing
- when a cache-backed field representation returns, design it around batch tile
  fill/update requests so both CPU and GPU backends can process it efficiently
