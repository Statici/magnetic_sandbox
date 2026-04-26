# Minimal Batch Field API

## Status

Current implementation seam

## Purpose

This document defines the smallest backend-neutral solver interface needed
before starting multicore optimization work for regular sampled-field
workloads.

It is intentionally narrow. The goal is to avoid overdesign while still
creating one real hot-path boundary that future backends can share.

## Scope

This seam covers only batched field evaluation.

It does not yet attempt to define:

- field-line trace-job APIs
- cache update APIs
- full simulation stepping APIs
- GPU-specific execution details

Force/torque APIs now live beside this seam in
`magnetic_sandbox.solver.dynamics`. Full simulation stepping APIs can be layered
on later once the native dynamics core grows Bullet-backed contact solving.

This seam is also not intended to imply that accelerated field-line tracing
should be implemented through this API at all.

## Current Interface

The minimal seam currently lives in [backend.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/solver/backend.py).

Core pieces:

- `FieldEvaluationOptions`
  - currently contains `soften_radius`
- `FieldEvaluationRequest`
  - ordered sample positions
  - ordered source list
  - evaluation options
- `FieldEvaluationResult`
  - ordered output vectors matching the input samples
- `FieldEvaluationBackend`
  - protocol with `evaluate_field(request)`
- `DirectDipoleFieldBackend`
  - Python reference backend using the existing dipole approximation

Convenience adapters:

- `evaluate_field(...)`
  - one-shot batch helper
- `evaluate_field_at_point(...)`
  - single-point adapter that still routes through the same seam

## Why This Is Enough For Now

This seam is just large enough to support the first acceleration milestone:

- replace point-by-point Python hot loops with batch requests
- benchmark a reference backend against accelerated backends
- swap in a native multicore implementation later
- keep future GPU work pointed at the same request/response shape

At the same time, it stays small enough to avoid prematurely locking down the
full long-term solver architecture.

For field lines specifically, this seam is not the tracing interface. Accelerated
field-line work should use a separate backend API that accepts complete trace
jobs and returns completed traces.

## Design Rules

The minimal batch field API should remain:

- backend-neutral
- ordered and deterministic
- easy to test against the Python reference backend
- reusable for both viewport work and future simulation-oriented queries

It should not become:

- Blender-object-dependent
- coupled to one visualization mode
- bloated with speculative future features before they are needed

It also should not be misread as a valid interface for any incomplete
field-line work.

## Relationship To Field-Line Tracing

Accelerated field-line tracing should not use this seam. When field-line
acceleration becomes a target, the project should add a
separate backend-facing API for field-line trace jobs. In that model:

- Blender sends sources, seeds, trace settings, and sink/termination settings
- the backend traces each line to completion
- the backend returns completed polylines only

This minimal batch field API remains valuable beside that future trace API for:

- scalar slices and other regular field samples
- cache fills and cache updates
- reference comparisons and backend validation
- simple static probes or viewport-oriented sampled diagnostics

## Compatibility With Future Simulation Work

This seam is deliberately only the first layer.

Future force/torque and dynamics APIs should fit beside it rather than
replacing it. Some static diagnostic sampling may still reuse this seam, but
simulation-oriented job pipelines will likely need their own backend-facing
interfaces. That is why the current batch interface is framed around reusable
sampled fields, not around pre-rendered field-line geometry or dynamic
trajectory jobs.

The long-term bridge plan remains documented in [docs/DESIGN_rigid_body_simulation_bridge.md](/c:/Users/htregill/Downloads/Blender_magsim/docs/DESIGN_rigid_body_simulation_bridge.md).

## Expected Next Step

The next practical step is one of:

- move a regular sampled-field workload behind this seam and add a native
  multicore backend that matches the Python reference behavior
- if field lines are the first accelerated target, add a separate complete-
  trace backend API beside this seam rather than routing tracing through this
  sampled-field interface
