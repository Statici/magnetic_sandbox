#include "magsim_core.h"

#include <algorithm>
#include <cmath>

namespace {

constexpr double kMu0Over4Pi = 1.0e-7;
constexpr uint32_t kFlagFluidDragEnabled = 1u;

MagsimVec3 make_vec(double x, double y, double z)
{
    return MagsimVec3{x, y, z};
}

MagsimVec3 add(MagsimVec3 a, MagsimVec3 b)
{
    return make_vec(a.x + b.x, a.y + b.y, a.z + b.z);
}

MagsimVec3 sub(MagsimVec3 a, MagsimVec3 b)
{
    return make_vec(a.x - b.x, a.y - b.y, a.z - b.z);
}

MagsimVec3 scale(MagsimVec3 v, double factor)
{
    return make_vec(v.x * factor, v.y * factor, v.z * factor);
}

double dot(MagsimVec3 a, MagsimVec3 b)
{
    return a.x * b.x + a.y * b.y + a.z * b.z;
}

MagsimVec3 cross(MagsimVec3 a, MagsimVec3 b)
{
    return make_vec(
        a.y * b.z - a.z * b.y,
        a.z * b.x - a.x * b.z,
        a.x * b.y - a.y * b.x);
}

double length(MagsimVec3 v)
{
    return std::sqrt(dot(v, v));
}

bool is_zero(MagsimVec3 v)
{
    return dot(v, v) <= 1.0e-30;
}

double softened_radius(MagsimVec3 offset, double soften_radius)
{
    return std::max(length(offset), std::max(soften_radius, 1.0e-12));
}

bool outside_cutoff(double radius, double cutoff)
{
    return cutoff > 0.0 && radius > cutoff;
}

MagsimVec3 dipole_field_at_point(MagsimVec3 point, const MagsimBodyState &source, double soften_radius)
{
    const MagsimVec3 moment = source.dipole_moment;
    const MagsimVec3 offset = sub(point, source.position);
    const double radius = softened_radius(offset, soften_radius);
    const MagsimVec3 radius_hat = scale(offset, 1.0 / radius);
    const double projection = dot(moment, radius_hat);
    const MagsimVec3 leading = scale(radius_hat, 3.0 * projection);
    return scale(sub(leading, moment), kMu0Over4Pi / (radius * radius * radius));
}

MagsimVec3 pairwise_force(
    const MagsimBodyState &receiver,
    const MagsimBodyState &source,
    const MagsimDynamicsOptions &options)
{
    if (is_zero(receiver.dipole_moment) || is_zero(source.dipole_moment)) {
        return make_vec(0.0, 0.0, 0.0);
    }

    const MagsimVec3 offset = sub(receiver.position, source.position);
    const double radius = softened_radius(offset, options.soften_radius);
    if (outside_cutoff(radius, options.interaction_cutoff)) {
        return make_vec(0.0, 0.0, 0.0);
    }

    const MagsimVec3 radius_hat = scale(offset, 1.0 / radius);
    const double receiver_radial = dot(receiver.dipole_moment, radius_hat);
    const double source_radial = dot(source.dipole_moment, radius_hat);
    const double moment_dot = dot(receiver.dipole_moment, source.dipole_moment);

    MagsimVec3 term = add(
        add(scale(source.dipole_moment, receiver_radial), scale(receiver.dipole_moment, source_radial)),
        scale(radius_hat, moment_dot - 5.0 * receiver_radial * source_radial));

    return scale(term, 3.0 * kMu0Over4Pi * options.force_scale / std::pow(radius, 4.0));
}

void add_drag(
    const MagsimBodyState &body,
    const MagsimDynamicsOptions &options,
    MagsimVec3 &force,
    MagsimVec3 &torque)
{
    if ((body.flags & kFlagFluidDragEnabled) == 0u) {
        return;
    }

    MagsimVec3 fluid_velocity = body.fluid_velocity;
    if (is_zero(fluid_velocity)) {
        fluid_velocity = options.default_fluid_velocity;
    }
    const double linear_drag = body.fluid_linear_drag > 0.0
        ? body.fluid_linear_drag
        : options.default_fluid_linear_drag;
    const double angular_drag = body.fluid_angular_drag > 0.0
        ? body.fluid_angular_drag
        : options.default_fluid_angular_drag;

    force = add(force, scale(sub(body.linear_velocity, fluid_velocity), -std::max(linear_drag, 0.0)));
    torque = add(torque, scale(body.angular_velocity, -std::max(angular_drag, 0.0)));
}

}  // namespace

extern "C" {

MAGSIM_API int32_t magsim_core_abi_version(void)
{
    return MAGSIM_CORE_ABI_VERSION;
}

MAGSIM_API int32_t magsim_bullet_available(void)
{
#if MAGSIM_HAS_BULLET
    return 1;
#else
    return 0;
#endif
}

MAGSIM_API int32_t magsim_evaluate_force_torque(
    const MagsimBodyState *bodies,
    uint32_t body_count,
    MagsimDynamicsOptions options,
    int32_t include_gravity,
    int32_t include_drag,
    MagsimForceTorqueResult *out_results)
{
    if ((bodies == nullptr && body_count > 0u) || out_results == nullptr) {
        return 1;
    }

    for (uint32_t i = 0; i < body_count; ++i) {
        const MagsimBodyState &body = bodies[i];
        MagsimVec3 force = make_vec(0.0, 0.0, 0.0);
        MagsimVec3 field = make_vec(0.0, 0.0, 0.0);
        double energy = 0.0;
        uint32_t pair_count = 0u;

        for (uint32_t j = 0; j < body_count; ++j) {
            if (i == j) {
                continue;
            }
            const MagsimBodyState &source = bodies[j];
            const double radius = softened_radius(sub(body.position, source.position), options.soften_radius);
            if (outside_cutoff(radius, options.interaction_cutoff)) {
                continue;
            }

            const MagsimVec3 pair_force = pairwise_force(body, source, options);
            force = add(force, pair_force);
            if (!is_zero(pair_force)) {
                ++pair_count;
            }

            if (!is_zero(source.dipole_moment)) {
                const MagsimVec3 pair_field = dipole_field_at_point(body.position, source, options.soften_radius);
                field = add(field, pair_field);
                energy += -dot(body.dipole_moment, pair_field);
            }
        }

        MagsimVec3 torque = scale(cross(body.dipole_moment, field), options.torque_scale);
        if (include_gravity != 0) {
            force = add(force, scale(options.gravity, std::max(body.mass, 0.0)));
        }
        if (include_drag != 0) {
            add_drag(body, options, force, torque);
        }

        out_results[i].force = force;
        out_results[i].torque = torque;
        out_results[i].field_at_center = field;
        out_results[i].potential_energy = energy;
        out_results[i].pair_count = pair_count;
    }

    return 0;
}

}  // extern "C"
