# Rigid-Body Permanent-Magnet Simulation Bridge

## Status

In progress: first force/torque seam, Blender bridge surface, and native C ABI
scaffold exist. The packaged native core can report Bullet availability and now
exposes a first Bullet-backed dynamic-body stepper for magnet-magnet contacts.
Locked magnets can already act as fixed magnetic sources/colliders. Persistent
native worlds and non-magnetic Blender static/kinematic collider mirroring are
still upcoming.

## Purpose

This document describes the intended long-term path for connecting the magnetic
solver to dynamic rigid-body simulation.

The bridge is now an active architecture track. Current optimization and
architecture decisions must remain compatible with this add-on-owned native
engine path.

## Why This Matters Now

The current milestone is viewport visualization, not physics integration.
However, one of the long-term goals of the project is much more ambitious:

- magnets that attract and repel each other
- magnets that rotate to align with the field
- magnets that remain field sources while moving
- locked magnets that remain fixed while still contributing to fields and
  contacts
- magnets that interact with gravity, collisions, and momentum

That future requires more than sampled field visualization. It requires a
solver/backend that can answer force and torque queries for moving bodies.

If current optimization work only accelerates visualization-specific paths, it
can accidentally make the later dynamics work harder. This document exists to
prevent that.

## Current Bridge Direction

The serious path is a FLIP-Fluids-style native add-on engine:

- Python owns Blender UI, scene extraction, viewport drawing, and cache
  invalidation
- a C ABI native core owns reusable force/torque queries and the first Bullet
  rigid-body stepping/contact solving path
- Blender force fields are not the canonical integration path
- the current Python reference stepper is only a validation bridge until the
  Bullet-backed native stepper is available

## Problem Statement

Permanent-magnet rigid-body simulation needs capabilities that Blender's built-
in force-field model does not obviously provide as a complete solution:

- reciprocal body-body magnetic interaction
- torque from magnetic alignment
- bodies that are both field sources and field receivers
- recomputation as those bodies move
- synchronization with gravity, collisions, and rigid-body state

So the future target is not just "sample a field for visualization." It is:

- evaluate the field
- derive forces and torques on bodies
- advance body state in a simulation loop or bridge layer

## Likely Future Integration Shapes

### Preferred: add-on-owned native rigid-body coupling

The chosen long-term path is a custom bridge that computes magnetic forces and
torques per simulated body and applies them during an add-on-owned simulation
step.

This could take several forms:

- a native C ABI core that can be packaged with the add-on
- Bullet-backed rigid-body dynamics and contact solving inside that core
- a Blender bridge layer that mirrors authored scene state into MagSim-owned
  bodies and writes stepped transforms back to Blender

This is the most flexible option because it can treat every magnet as:

- a source
- a receiver
- a rigid body with translation and rotation

### Possible: bake/export path

An earlier intermediate path may be:

- compute magnetic forces/torques offline or per frame
- bake them into animation, cached transforms, or helper data

This is less interactive, but it may be a useful stepping stone.

The current bridge includes a simple bake operator that steps the MagSim body
state and inserts transform keys. It is a workflow feature, not the primary
physics architecture.

### Limited: adapter to Blender's force-field system

An adapter to Blender's existing force-field machinery may still be useful for
some workflows, but it should be treated as a limited compatibility path, not
the canonical physics solution.

Reason:

- it may help with some downstream simulations
- it is unlikely to express full reciprocal permanent-magnet dynamics cleanly
- it should not define the solver interface

## Core Requirement For Current Work

All solver and acceleration work done now must remain compatible with a future
rigid-body permanent-magnet bridge.

That means present-day code must not assume that the solver only exists to draw
field lines.

## Required Solver Capabilities

The future backend should be able to support at least these query families.

### Field sampling

The solver must be able to answer:

- `sample_field(position, scene_state)`
- batched field samples at many positions

This supports:

- visualization
- probes
- slice views
- helper tools

### Force and torque queries

The first implementation now answers:

- `evaluate_force_torque(bodies, options)`

The initial implementation supports:

- force on a magnetic body
- torque on a magnetic body
- batched evaluation for many bodies in one step
- first fluid drag force/torque terms

### Body-state-aware queries

The simulation bridge will need body state, not just position:

- position
- orientation
- linear velocity
- angular velocity
- size / inertia-relevant parameters
- magnetic parameters

Even if the first force/torque model ignores some of those terms, the interface
should leave room for them.

The current solver-facing body record is `MagneticBodyState`, with stable id,
shape, position, orientation, size, dipole moment, linear/angular velocity,
mass, locked state, damping, collision-shape hint, and fluid-drag settings.

## Current Implementation

The current implementation pieces are:

- `magnetic_sandbox.solver.dynamics`
  - `MagneticBodyState`
  - `MagneticDynamicsOptions`
  - `ForceTorqueRequest`
  - `ForceTorqueResult`
  - `DirectDipoleDynamicsBackend`
- `magnetic_sandbox.solver.native_dynamics`
  - `NativeMagSimCore`
  - `NativeMagneticDynamicsBackend`
  - soft fallback when the native library is not built
- `magnetic_sandbox.simulation_bridge`
  - scene/object translation
  - backend selection
  - debug force/torque recording
  - reference stepping and keyframe baking
  - transient live velocity storage via `RuntimeState`, keeping object velocity
    properties as authored initial conditions
  - optional live field-line overlay refresh during playback of baked
    simulation motion
- `native/magsim_core`
  - C++17 C ABI structs and ordered force/torque evaluation
  - Bullet detection and availability reporting, with the local packaged DLL now
    loading in a Bullet-available configuration
  - first Bullet-backed dynamic-body stepper that builds a native world for a
    step, treats locked magnets as fixed bodies, applies magnetic force/torque
    to unlocked bodies per substep, solves contacts, and returns ordered
    body-state readback

The force law is the point-dipole pair force:

- force uses a closed-form pairwise dipole expression with equal/opposite pair
  convention
- torque is `m x B_external`
- softening keeps near-coincident bodies finite
- zero-moment bodies can still exist as bodies but do not produce magnetic
  force
- drag opposes relative linear velocity and angular velocity

## Immediate Native Step

The native core currently evaluates force/torque and can step dynamic magnetic
bodies through a Bullet-backed contact world. The next implementation step is
to deepen that bridge with:

- persistent native world/context handles
- mirroring of static/kinematic Blender colliders
- non-magnetic static environment colliders such as terrain
- creation/update of dynamic magnetic bodies without rebuilding the world every
  step
- richer contact/material settings and diagnostics

## Data Model Requirements

Current and future source/body models should preserve:

- source identity stable across updates
- explicit position, orientation, size, axis, and strength
- support for bodies that are both emitters and receivers
- enough metadata to derive force/torque from the same source set used for
  visualization

Avoid designing separate incompatible models such as:

- "visualization magnets" with one schema
- "simulation magnets" with another unrelated schema

There can be specialized views of the data, but they should map cleanly to one
shared conceptual model.

## Backend Requirements

Acceleration backends introduced now should be shaped around reusable physics
queries, not only visualization queries.

That means:

- batch field evaluation should work for arbitrary sample points
- future batch force/torque evaluation should fit beside it
- caches should be described as sampled field/state infrastructure, not as
  "field-line-only" structures
- backends should not require Blender UI objects in the hot path

## Cache Compatibility Requirements

If cache-backed field representations are added later, they must be designed so
they can serve both:

- viewport visualization
- future force/torque evaluation

Good cache properties:

- sampled field data is reusable across multiple query types
- cache invalidation is based on source/body changes, not viewport-only events
- cache requests can be batched
- caches can be queried at arbitrary world-space points

Bad cache properties:

- caches only meaningful along previously traced field lines
- caches that only support drawing, not sampling
- caches tightly coupled to one visualization mode

## Compatibility Rules For Present Optimization Work

When optimizing the solver now:

- keep the solver boundary backend-neutral
- avoid returning only pre-rendered visualization primitives from core compute
- preserve direct access to sampled field values
- leave room for future batched force/torque queries
- keep source extraction separate from visualization layout
- avoid hard-coding "static field only" assumptions into backend interfaces
- prefer batch request/response shapes that can later include body-state inputs

## Recommended Future API Shape

The exact names may change, but the architecture should aim toward a backend
that can serve requests shaped like:

- `evaluate_field(samples, scene_state)`
- `evaluate_field_grid(grid_request, scene_state)`
- `evaluate_force_torque(bodies, scene_state)`
- `evaluate_energy_or_alignment_metrics(bodies, scene_state)` if useful later

The important point is not the exact function names. It is that the backend is
defined around reusable physical queries rather than one-off viewport products.

## Suggested Development Phases

### Phase 1: visualization-first reference path

- direct field evaluation in Python
- field-line visualization
- source tagging and scene integration

### Phase 2: acceleration-ready backend boundary

- batch field-evaluation interface
- native multicore backend
- optional GPU backend for batched field work

### Phase 3: magnetic body query model

- define magnetic rigid-body state record
- add reference force/torque query functions
- validate pairwise and small-group dynamics numerically

### Phase 4: simulation bridge prototype

- connect body-state queries to a simulation stepping path
- test translation + rotation behavior
- verify moving magnets remain synchronized as sources

### Phase 5: richer Blender coupling

- explore deeper rigid-body integration
- explore bake/export workflows
- expose magnetic simulation settings in Blender UI

## Risks To Avoid

- optimizing only for field-line drawing and losing reusable solver outputs
- making caches or accelerators too viewport-specific
- binding backend interfaces too tightly to Blender objects
- assuming a one-way effector model when long-term behavior is reciprocal
- postponing force/torque interface design until after acceleration choices are
  already difficult to unwind

## Decision Summary

The rigid-body permanent-magnet bridge is a future system, but it is a current
architecture requirement.

From this point forward, solver and acceleration work should be evaluated not
only on:

- field-line performance
- viewport responsiveness

but also on:

- whether the same backend can later answer body force/torque queries
- whether the same source model can support moving source/receiver bodies
- whether caches and batch APIs remain reusable for dynamics
