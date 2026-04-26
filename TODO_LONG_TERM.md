# Long-Term TODO

## Product Goals

- Support multiple readable field visualization modes
- Support high-density scenes without overwhelming the viewport
- Offer performance and quality controls with intuitive defaults
- Make the add-on useful both for sandboxing and for creative downstream workflows

## Future Visualization Ideas

- adaptive streamline seeding
- slice planes with contour lines of `|B|`
- isosurfaces of field magnitude
- pole-region emphasis
- clutter reduction and occlusion-aware drawing
- logarithmic density and scale controls
- magnet-aligned local visualization helpers

## Future Solver Ideas

- add more analytic primitives
- add dipole preview mode with smooth handoff to finite-shape mode
- add automatic dipole LOD based on viewport occupancy
- add adaptive sampling or sparse grids
- add native acceleration after profiling demonstrates need
- expand beyond the first CUDA/CuPy provider once the adaptive trace-backend seam is stable
- add cache-aware GPU dispatch for direct field-line tracing so backend choice can depend on incremental uncached work, survivor behavior, and magnet count rather than total visible trace count
- support multiple GPU field-evaluation kernel shapes instead of assuming one-thread-per-trace is universally best
- add cooperative-per-trace or tiled trace-by-magnet kernels for high-magnet-count scenes if the simple trace-parallel kernel stops scaling well
- replace the current expression-level tiled CuPy stepping stone with a lower-level shared-memory kernel if benchmarks show the present tiled path is not enough
- add non-CUDA GPU providers behind the same adaptive trace backend so NVIDIA hardware is not the only acceleration path
- decide later whether any of the explicit `OVERLAP_DYNAMIC` policy should be
  folded into `AUTO` once the overlap benchmark story is stable enough to stop
  treating it as an experimental expert strategy
- add batched GPU field and gradient evaluation paths that can accelerate force and torque queries without forcing tracing work onto dense field grids
- extend the first force/torque query seam from point-dipole dynamics toward finite-shape body queries
- add shared source/body acceleration models so moving magnets can be both emitters and receivers at large counts

## Future Blender Integration

- bake visualization to curves or meshes on demand
- expose sampled field data to Geometry Nodes or modifiers where practical
- add field-following helper objects or probes
- explore bridges to simulation systems without promising full native force-field parity
- keep field visualization synchronized during animation playback
- harden the native MagSim add-on engine into a Bullet-backed rigid-body bridge with force and torque support
- add deeper fluid adapters for sampled velocity/pressure feedback once a stable fluid data source is available
- keep future integration options open for bake/export and limited Blender-physics adapters, but do not make Blender force fields the primary magnetic dynamics path

## Future Testing And Tooling

- keep the short-term UI/performance-instrumentation milestone aligned with the
  eventual goal of historical performance dashboards and exportable tuning logs
- automated UI simulation tests
- regression image tests for viewport output where feasible
- benchmark suites for small, medium, and large scenes
- benchmark suites that separate cache hits, incremental trace extensions, high-trace / modest-magnet GPU wins, and high-magnet-count fallback regimes
- performance dashboards or historical logs
- scene fixtures for common magnet arrangements

## Possible Nice-To-Haves

- ring magnets
- spherical magnets
- paired magnetic assemblies
- educational presets
- debug overlays for solver sampling and cache tiles
- export/import of magnetic scene setups

## Deferred Or Uncertain Ideas

- arbitrary custom mesh magnets
- voxelized magnet bodies
- current-driven conductors
- dense world-space successor fields for primary interactive tracing
- full material response simulation
- engineering-grade magnetostatics
- direct parity with every Blender physics subsystem
