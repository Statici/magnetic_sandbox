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
- investigate GPU compute backends only after the solver boundary is stable
- add batch force/torque queries for magnetic rigid bodies
- add shared source/body models so moving magnets can be both emitters and receivers

## Future Blender Integration

- bake visualization to curves or meshes on demand
- expose sampled field data to Geometry Nodes or modifiers where practical
- add field-following helper objects or probes
- explore bridges to simulation systems without promising full native force-field parity
- keep field visualization synchronized during animation playback
- prototype a true rigid-body permanent-magnet bridge with force and torque support
- keep future integration options open: custom solver loop, bake path, or limited Blender-physics adapter

## Future Testing And Tooling

- automated UI simulation tests
- regression image tests for viewport output where feasible
- benchmark suites for small, medium, and large scenes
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
- full material response simulation
- engineering-grade magnetostatics
- direct parity with every Blender physics subsystem
