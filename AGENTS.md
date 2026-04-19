# AGENTS.md

This repository is for a Blender add-on focused on fast, interactive visualization of static magnetic fields.

## Mission

Build a performant Blender sandbox for permanent magnets that prioritizes:

- interactive visualization
- clear and readable field displays
- responsiveness while editing scenes
- practical simulation hooks
- good Blender-native workflow

This project does not target engineering-grade FEA accuracy. It targets believable, useful, fast results for sandboxing, visualization, and creative workflows.

## Current Product Direction

The current scope is intentionally narrower than the earliest brainstorm:

- v1 focuses on permanent magnets, not current-driven conductors
- v1 uses analytic magnet primitives, not arbitrary user meshes
- v1 optimizes for viewport visualization first
- simulation coupling should be designed for later integration, not forced into the first milestone

## Core Decisions

- Permanent magnets are represented as analytic finite primitives first
- Primary primitive types for early work: cuboid and cylinder
- A point-dipole representation may exist as a preview or LOD mode, but should not be the only model
- Field lines are the first visualization mode to ship
- Dipole preview mode should key off viewport occupancy, not just scene distance
- Field visualization should be generated from sampled field data and viewport draw handlers, not from thousands of persistent Blender objects
- Python should orchestrate the Blender add-on, UI, data flow, caching, and scene integration
- Heavy numeric work should be isolated behind a solver boundary so it can later move to native code if needed
- Performance matters more than high physical fidelity
- Current optimization work must remain compatible with a future rigid-body permanent-magnet simulation bridge

## Non-Goals For Early Development

- arbitrary current flow through mesh edges
- full material simulation
- engineering-grade magnetostatics or FEA
- arbitrary custom-mesh magnet bodies
- forcing the system into every Blender physics subsystem on day one

## Implementation Guardrails

- Keep the data model simple and explicit
- Prefer finite analytic shapes over point-dipole-only shortcuts for final quality
- Use dipole approximations only where they meaningfully improve interactivity
- Build with level-of-detail controls from the start
- Avoid expensive scene clutter; draw overlays when possible and bake only on demand
- Make every expensive computation cacheable and invalidatable
- Debounce recomputes during live transforms
- Design testing alongside implementation, especially for regressions and performance
- For GPU tracing work, treat the raw-trace cache as part of the architecture rather than an optional wrapper; backend dispatch should be based on uncached incremental work, not total visible traces already covered by cache reuse
- For the first GPU tracing milestone, prefer direct field-line acceleration over dense world grids or successor fields unless the user explicitly redirects that work

## Expected Architecture

- Blender add-on layer in Python
- Magnet object properties and scene-level settings in Blender data blocks
- Solver layer separated from Blender UI concerns
- Viewport rendering layer for vectors, streamlines, slices, and scalar-field displays
- Optional native acceleration path later if profiling shows Python is insufficient

## Visualization Priorities

- field vectors
- streamlines / field lines
- scalar-field slice views
- isosurfaces or contour-like views of `|B|`

Note: "equipotentials" should be treated carefully in magnetostatics. For user-facing visualization, prefer scalar `|B|` slices and contours unless a stronger formulation is defined later.

## Working Rules For Future Agents

- Read [README.md](/c:/Users/htregill/Downloads/Blender_magsim/README.md), [PROGRESS.md](/c:/Users/htregill/Downloads/Blender_magsim/PROGRESS.md), [TODO_SHORT_TERM.md](/c:/Users/htregill/Downloads/Blender_magsim/TODO_SHORT_TERM.md), [TODO_LONG_TERM.md](/c:/Users/htregill/Downloads/Blender_magsim/TODO_LONG_TERM.md), and [CODE_LIBRARY.md](/c:/Users/htregill/Downloads/Blender_magsim/CODE_LIBRARY.md) before making large decisions
- While the current UI/performance-instrumentation milestone is active, also
  read
  [docs/PLAN_ui_perf_instrumentation_milestone.md](/c:/Users/htregill/Downloads/Blender_magsim/docs/PLAN_ui_perf_instrumentation_milestone.md)
  before making larger changes to panels, runtime metrics, export, or analysis
  workflow
- Read any accepted architecture decision records under [docs](/c:/Users/htregill/Downloads/Blender_magsim/docs) before changing systems that they cover
- Read [docs/DESIGN_rigid_body_simulation_bridge.md](/c:/Users/htregill/Downloads/Blender_magsim/docs/DESIGN_rigid_body_simulation_bridge.md) before changing solver boundaries, caches, or acceleration backends
- Read [docs/DESIGN_minimal_batch_field_api.md](/c:/Users/htregill/Downloads/Blender_magsim/docs/DESIGN_minimal_batch_field_api.md) before changing the batch field-evaluation seam or adding accelerated backends
- Update the progress and todo files when scope or status changes materially
- Update [CODE_LIBRARY.md](/c:/Users/htregill/Downloads/Blender_magsim/CODE_LIBRARY.md) whenever meaningful reusable code is added, renamed, moved, or removed
- Keep the temporary UI/performance-instrumentation milestone plan updated
  while it exists, and remove its project-wide references once all four phases
  are complete and the file is deleted
- When planning GPU line-tracing work, do not assume one-thread-per-trace is the only useful GPU mapping; consider at least trace-parallel, cooperative-per-trace, and tiled trace-by-magnet kernels, and choose between them based on uncached incremental work and magnet count
- When estimating GPU dispatch cost, do not pretend the true extension length of a cached trace is known ahead of time; use cache-aware upper bounds such as max-possible extension steps plus seed/ring/layout heuristics, then refine with measured runtime behavior
- When changing trace backends, worker scheduling, seed generation, caching, or other performance-sensitive code paths, rerun [tests/performance/test_multicore_trace_benchmarks.py](/c:/Users/htregill/Downloads/Blender_magsim/tests/performance/test_multicore_trace_benchmarks.py) so [magsim_multicore_perf_tests.md](/c:/Users/htregill/Downloads/Blender_magsim/magsim_multicore_perf_tests.md) is refreshed from the current code
- For multicore benchmark claims, prefer running that benchmark outside the sandbox when possible, because sandbox scheduling can flatten worker-scaling results enough to mislead tuning decisions
- If that regenerated performance report changes the practical tuning story, update the relevant status docs such as [README.md](/c:/Users/htregill/Downloads/Blender_magsim/README.md), [PROGRESS.md](/c:/Users/htregill/Downloads/Blender_magsim/PROGRESS.md), and [TODO_SHORT_TERM.md](/c:/Users/htregill/Downloads/Blender_magsim/TODO_SHORT_TERM.md)
- Preserve the permanent-magnet-first scope unless the user explicitly broadens it
- Prefer small, testable increments over speculative large systems
- Profile before introducing native code complexity
- Do not treat Blender's built-in magnetic force field as equivalent to this project's goals
- Do not optimize the solver in ways that make future force/torque queries or moving source/receiver bodies harder to support
- When adding code expected to matter later, document it in-place with concise module and function/class explanations rather than relying only on external docs

## Open Questions To Track

- What is the best backing representation for interactive field-line generation: dense grid, sparse adaptive grid, direct per-sample evaluation, or a hybrid?
- What viewport-occupancy metric should control the dipole-preview transition in practice?
- What is the right first simulation bridge: baked force volume, sampled field API, or a custom solver loop?
- For GPU line tracing, what is the best first dispatch rule across CPU single-core, CPU multicore, GPU trace-parallel, and later high-magnet-count GPU kernels once cache reuse is accounted for?
