# Progress

## Current State

Status: project framing and scope definition

The repository currently contains planning documents only. No add-on code, solver code, or test harness has been implemented yet.

## Decisions Made

- The project is a Blender add-on for static magnetic field sandboxing
- Performance and usability are higher priorities than engineering-grade accuracy
- Early development will focus on permanent magnets only
- Early development will use analytic finite primitives rather than arbitrary meshes
- The point-dipole model is useful as a possible preview or LOD mode, but not sufficient as the only physical model
- Visualization should be viewport-driven and avoid excessive scene clutter
- Python is expected to manage Blender integration; heavier numeric work should remain separable for future acceleration

## Key Insights Captured So Far

- Limiting scope to permanent magnets dramatically reduces complexity
- Analytic primitives preserve meaningful shape information that a point-dipole-only approach would lose
- A bar magnet and a cylindrical magnet should not collapse to the same visual field at close range
- Readability features are as important as raw field computation
- Blender integration for arbitrary custom force fields is likely harder than viewport visualization and should not block early milestones

## Risks Identified

- Pure Python may be too slow for dense 3D sampling if naive implementations are used
- Streamline rendering can become visually cluttered without careful seeding and density controls
- Live scene updates may require careful caching and debouncing to remain responsive
- Overcommitting to Blender physics integration too early could slow core progress

## What Has Been Produced

- project overview in [README.md](/c:/Users/htregill/Downloads/Blender_magsim/README.md)
- agent guidance in [AGENTS.md](/c:/Users/htregill/Downloads/Blender_magsim/AGENTS.md)
- short-term development list in [TODO_SHORT_TERM.md](/c:/Users/htregill/Downloads/Blender_magsim/TODO_SHORT_TERM.md)
- long-term direction list in [TODO_LONG_TERM.md](/c:/Users/htregill/Downloads/Blender_magsim/TODO_LONG_TERM.md)

## Next Milestone

Define the v1 architecture in enough detail to start implementation:

- add-on package layout
- Blender-side data model
- solver boundary
- visualization modes for the first prototype
- testing and benchmark scaffolding
