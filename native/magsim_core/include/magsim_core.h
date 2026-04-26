#pragma once

#include <stdint.h>

#ifdef _WIN32
#  ifdef MAGSIM_CORE_EXPORTS
#    define MAGSIM_API __declspec(dllexport)
#  else
#    define MAGSIM_API __declspec(dllimport)
#  endif
#else
#  define MAGSIM_API __attribute__((visibility("default")))
#endif

#ifdef __cplusplus
extern "C" {
#endif

#define MAGSIM_CORE_ABI_VERSION 2

typedef struct MagsimVec3 {
    double x;
    double y;
    double z;
} MagsimVec3;

typedef struct MagsimMat3 {
    MagsimVec3 row0;
    MagsimVec3 row1;
    MagsimVec3 row2;
} MagsimMat3;

typedef struct MagsimBodyState {
    int32_t shape;
    int32_t collision_shape;
    uint32_t flags;
    MagsimVec3 position;
    MagsimVec3 size;
    MagsimMat3 orientation;
    MagsimVec3 dipole_moment;
    MagsimVec3 linear_velocity;
    MagsimVec3 angular_velocity;
    MagsimVec3 fluid_velocity;
    double mass;
    double linear_damping;
    double angular_damping;
    double fluid_linear_drag;
    double fluid_angular_drag;
} MagsimBodyState;

typedef struct MagsimDynamicsOptions {
    double fixed_timestep;
    int32_t substeps;
    MagsimVec3 gravity;
    double soften_radius;
    double force_scale;
    double torque_scale;
    double interaction_cutoff;
    MagsimVec3 default_fluid_velocity;
    double default_fluid_linear_drag;
    double default_fluid_angular_drag;
    int32_t solver_iterations;
} MagsimDynamicsOptions;

typedef struct MagsimForceTorqueResult {
    MagsimVec3 force;
    MagsimVec3 torque;
    MagsimVec3 field_at_center;
    double potential_energy;
    uint32_t pair_count;
} MagsimForceTorqueResult;

MAGSIM_API int32_t magsim_core_abi_version(void);
MAGSIM_API int32_t magsim_bullet_available(void);
MAGSIM_API int32_t magsim_evaluate_force_torque(
    const MagsimBodyState *bodies,
    uint32_t body_count,
    MagsimDynamicsOptions options,
    int32_t include_gravity,
    int32_t include_drag,
    MagsimForceTorqueResult *out_results);
MAGSIM_API int32_t magsim_step_bodies(
    const MagsimBodyState *bodies,
    uint32_t body_count,
    MagsimDynamicsOptions options,
    MagsimBodyState *out_bodies,
    MagsimForceTorqueResult *out_results);

#ifdef __cplusplus
}
#endif
