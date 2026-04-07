# Minimal Batch Field API

## Status

Current implementation seam

## Purpose

This document defines the smallest backend-neutral solver interface needed
before starting multicore optimization work.

It is intentionally narrow. The goal is to avoid overdesign while still
creating one real hot-path boundary that future backends can share.

## Scope

This seam covers only batched field evaluation.

It does not yet attempt to define:

- cache update APIs
- force/torque APIs
- full simulation stepping APIs
- GPU-specific execution details

Those can be layered on later once the first multicore path is working.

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

## Compatibility With Future Simulation Work

This seam is deliberately only the first layer.

Future force/torque APIs should fit beside it rather than replacing it. That is
why the current batch interface is framed around reusable physical samples, not
around pre-rendered field-line geometry.

The long-term bridge plan remains documented in [docs/DESIGN_rigid_body_simulation_bridge.md](/c:/Users/htregill/Downloads/Blender_magsim/docs/DESIGN_rigid_body_simulation_bridge.md).

## Expected Next Step

The next practical step is to move one hot path behind this seam and add a
native multicore backend that matches the Python reference behavior.
