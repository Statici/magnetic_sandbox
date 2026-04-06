# Short-Term TODO

## Immediate Goals

- Define the v1 feature set and explicitly keep it narrow
- Decide the first supported magnet primitives: cuboid and cylinder are the default recommendation
- Define the Blender object/property model for magnet sources
- Define the first visualization mode to ship
- Create the initial add-on package structure
- Create a minimal testing and benchmark scaffold early

## Recommended V1 Scope

- permanent magnets only
- analytic primitive sources only
- one scene-level settings block
- one or two magnet primitive types
- one fast preview mode
- one higher-quality viewport mode

## Near-Term Design Tasks

- Specify magnet properties: dimensions, magnetization axis, strength, display controls
- Specify scene settings: resolution, quality, preview fidelity, update mode, cache behavior
- Decide whether the first field representation is a sampled grid, direct sample evaluation, or hybrid
- Choose the first visual output; recommended first choice: field vectors or slice view
- Decide how live updates should work during object transforms
- Decide what is baked geometry versus temporary viewport overlay

## Near-Term Engineering Tasks

- Scaffold the Blender add-on package
- Add registration, preferences, scene properties, and custom object properties
- Create a simple magnet object type workflow using normal Blender objects plus tagged metadata
- Build a reference solver for one primitive
- Render one visualization mode in the viewport
- Add recompute invalidation when a source magnet moves or changes
- Add at least one benchmark scene generator

## Near-Term Testing Tasks

- Add unit tests for a simple known field case
- Add a headless Blender smoke test for add-on registration
- Add a test for object property creation and persistence
- Add a test for scene updates triggering recomputation
- Add a performance baseline for a small number of magnets

## Things To Avoid Right Now

- arbitrary mesh magnets
- current-carrying conductors
- deep Blender physics integration
- premature GPU-specific code
- overbuilding the UI before solver and rendering basics exist
