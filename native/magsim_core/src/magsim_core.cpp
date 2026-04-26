#include "magsim_core.h"

#include <algorithm>
#include <cmath>
#include <vector>

#if MAGSIM_HAS_BULLET
#include <memory>

#include <btBulletDynamicsCommon.h>
#include <BulletCollision/CollisionShapes/btCylinderShape.h>
#endif

namespace {

constexpr double kMu0Over4Pi = 1.0e-7;
constexpr uint32_t kFlagFluidDragEnabled = 1u;
constexpr uint32_t kFlagLocked = 2u;

constexpr int32_t kShapeCuboid = 1;
constexpr int32_t kShapeCylinder = 2;

constexpr int32_t kCollisionAuto = 0;
constexpr int32_t kCollisionBox = 1;
constexpr int32_t kCollisionCylinder = 2;
constexpr int32_t kCollisionSphere = 3;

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

bool is_locked(const MagsimBodyState &body)
{
    return (body.flags & kFlagLocked) != 0u;
}

double softened_radius(MagsimVec3 offset, double soften_radius)
{
    return std::max(length(offset), std::max(soften_radius, 1.0e-12));
}

bool outside_cutoff(double radius, double cutoff)
{
    return cutoff > 0.0 && radius > cutoff;
}

MagsimMat3 identity_mat3()
{
    return MagsimMat3{
        make_vec(1.0, 0.0, 0.0),
        make_vec(0.0, 1.0, 0.0),
        make_vec(0.0, 0.0, 1.0),
    };
}

MagsimVec3 mat3_mul(MagsimMat3 matrix, MagsimVec3 vector)
{
    return make_vec(
        dot(matrix.row0, vector),
        dot(matrix.row1, vector),
        dot(matrix.row2, vector));
}

MagsimVec3 mat3_transpose_mul(MagsimMat3 matrix, MagsimVec3 vector)
{
    return make_vec(
        matrix.row0.x * vector.x + matrix.row1.x * vector.y + matrix.row2.x * vector.z,
        matrix.row0.y * vector.x + matrix.row1.y * vector.y + matrix.row2.y * vector.z,
        matrix.row0.z * vector.x + matrix.row1.z * vector.y + matrix.row2.z * vector.z);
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

int32_t evaluate_force_torque_into(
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

        if (is_locked(body)) {
            out_results[i].force = force;
            out_results[i].torque = make_vec(0.0, 0.0, 0.0);
            out_results[i].field_at_center = field;
            out_results[i].potential_energy = energy;
            out_results[i].pair_count = pair_count;
            continue;
        }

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

#if MAGSIM_HAS_BULLET
btScalar scalar(double value)
{
    return static_cast<btScalar>(value);
}

btVector3 to_bt(MagsimVec3 vector)
{
    return btVector3(scalar(vector.x), scalar(vector.y), scalar(vector.z));
}

MagsimVec3 from_bt(const btVector3 &vector)
{
    return make_vec(static_cast<double>(vector.x()), static_cast<double>(vector.y()), static_cast<double>(vector.z()));
}

btMatrix3x3 to_bt_basis(MagsimMat3 matrix)
{
    return btMatrix3x3(
        scalar(matrix.row0.x),
        scalar(matrix.row0.y),
        scalar(matrix.row0.z),
        scalar(matrix.row1.x),
        scalar(matrix.row1.y),
        scalar(matrix.row1.z),
        scalar(matrix.row2.x),
        scalar(matrix.row2.y),
        scalar(matrix.row2.z));
}

MagsimMat3 from_bt_basis(const btMatrix3x3 &basis)
{
    const btVector3 row0 = basis.getRow(0);
    const btVector3 row1 = basis.getRow(1);
    const btVector3 row2 = basis.getRow(2);
    return MagsimMat3{from_bt(row0), from_bt(row1), from_bt(row2)};
}

btTransform to_bt_transform(const MagsimBodyState &body)
{
    btTransform transform;
    transform.setBasis(to_bt_basis(body.orientation));
    transform.setOrigin(to_bt(body.position));
    return transform;
}

btVector3 half_extents(const MagsimBodyState &body)
{
    return btVector3(
        scalar(std::max(std::abs(body.size.x) * 0.5, 1.0e-6)),
        scalar(std::max(std::abs(body.size.y) * 0.5, 1.0e-6)),
        scalar(std::max(std::abs(body.size.z) * 0.5, 1.0e-6)));
}

int32_t resolved_collision_shape(const MagsimBodyState &body)
{
    if (body.collision_shape != kCollisionAuto) {
        return body.collision_shape;
    }
    return body.shape == kShapeCylinder ? kCollisionCylinder : kCollisionBox;
}

std::unique_ptr<btCollisionShape> make_collision_shape(const MagsimBodyState &body)
{
    const btVector3 half = half_extents(body);
    switch (resolved_collision_shape(body)) {
        case kCollisionSphere: {
            const btScalar radius = std::max(half.x(), std::max(half.y(), half.z()));
            return std::make_unique<btSphereShape>(std::max(radius, scalar(1.0e-6)));
        }
        case kCollisionCylinder:
            return std::make_unique<btCylinderShapeZ>(half);
        case kCollisionBox:
        default:
            return std::make_unique<btBoxShape>(half);
    }
}

MagsimBodyState body_from_rigid(
    const MagsimBodyState &template_body,
    const btRigidBody &rigid_body,
    MagsimVec3 local_dipole_moment)
{
    MagsimBodyState output = template_body;
    const btTransform transform = rigid_body.getWorldTransform();
    output.position = from_bt(transform.getOrigin());
    output.orientation = from_bt_basis(transform.getBasis());
    output.linear_velocity = from_bt(rigid_body.getLinearVelocity());
    output.angular_velocity = from_bt(rigid_body.getAngularVelocity());
    output.dipole_moment = mat3_mul(output.orientation, local_dipole_moment);
    return output;
}
#endif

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
    return evaluate_force_torque_into(
        bodies,
        body_count,
        options,
        include_gravity,
        include_drag,
        out_results);
}

MAGSIM_API int32_t magsim_step_bodies(
    const MagsimBodyState *bodies,
    uint32_t body_count,
    MagsimDynamicsOptions options,
    MagsimBodyState *out_bodies,
    MagsimForceTorqueResult *out_results)
{
    if ((bodies == nullptr && body_count > 0u) || (out_bodies == nullptr && body_count > 0u)) {
        return 1;
    }

#if !MAGSIM_HAS_BULLET
    return 2;
#else
    if (body_count == 0u) {
        return 0;
    }

    btDefaultCollisionConfiguration collision_configuration;
    btCollisionDispatcher dispatcher(&collision_configuration);
    btDbvtBroadphase broadphase;
    btSequentialImpulseConstraintSolver solver;
    btDiscreteDynamicsWorld world(&dispatcher, &broadphase, &solver, &collision_configuration);
    world.setGravity(to_bt(options.gravity));
    world.getSolverInfo().m_numIterations = std::max(1, options.solver_iterations);

    std::vector<std::unique_ptr<btCollisionShape>> shapes;
    std::vector<std::unique_ptr<btDefaultMotionState>> motion_states;
    std::vector<std::unique_ptr<btRigidBody>> rigid_bodies;
    std::vector<MagsimBodyState> active(bodies, bodies + body_count);
    std::vector<MagsimVec3> local_moments;

    shapes.reserve(body_count);
    motion_states.reserve(body_count);
    rigid_bodies.reserve(body_count);
    local_moments.reserve(body_count);

    for (uint32_t i = 0; i < body_count; ++i) {
        const MagsimBodyState &body = bodies[i];
        shapes.push_back(make_collision_shape(body));
        local_moments.push_back(mat3_transpose_mul(body.orientation, body.dipole_moment));

        const bool locked = is_locked(body);
        const btScalar mass = locked ? scalar(0.0) : scalar(std::max(body.mass, 1.0e-9));
        btVector3 local_inertia(0, 0, 0);
        if (!locked) {
            shapes.back()->calculateLocalInertia(mass, local_inertia);
        }

        motion_states.push_back(std::make_unique<btDefaultMotionState>(to_bt_transform(body)));
        btRigidBody::btRigidBodyConstructionInfo construction_info(
            mass,
            motion_states.back().get(),
            shapes.back().get(),
            local_inertia);

        rigid_bodies.push_back(std::make_unique<btRigidBody>(construction_info));
        btRigidBody &rigid_body = *rigid_bodies.back();
        rigid_body.setLinearVelocity(to_bt(body.linear_velocity));
        rigid_body.setAngularVelocity(to_bt(body.angular_velocity));
        rigid_body.setDamping(scalar(std::max(body.linear_damping, 0.0)), scalar(std::max(body.angular_damping, 0.0)));
        rigid_body.setFriction(scalar(0.7));
        rigid_body.setRollingFriction(scalar(0.05));
        rigid_body.setSpinningFriction(scalar(0.05));
        rigid_body.setRestitution(scalar(0.05));
        rigid_body.setActivationState(DISABLE_DEACTIVATION);
        if (locked) {
            rigid_body.setCollisionFlags(rigid_body.getCollisionFlags() | btCollisionObject::CF_STATIC_OBJECT);
            rigid_body.setLinearVelocity(btVector3(0, 0, 0));
            rigid_body.setAngularVelocity(btVector3(0, 0, 0));
        }
        world.addRigidBody(&rigid_body);
    }

    const int32_t substeps = std::max(1, options.substeps);
    const double step_dt = std::max(options.fixed_timestep, 0.0) / static_cast<double>(substeps);
    std::vector<MagsimForceTorqueResult> step_results(body_count);

    for (int32_t step_index = 0; step_index < substeps; ++step_index) {
        evaluate_force_torque_into(
            active.data(),
            body_count,
            options,
            0,
            1,
            step_results.data());

        for (uint32_t i = 0; i < body_count; ++i) {
            if (is_locked(active[i])) {
                continue;
            }
            btRigidBody &rigid_body = *rigid_bodies[i];
            rigid_body.clearForces();
            rigid_body.activate(true);
            rigid_body.applyCentralForce(to_bt(step_results[i].force));
            rigid_body.applyTorque(to_bt(step_results[i].torque));
        }

        world.stepSimulation(scalar(step_dt), 0, scalar(step_dt));

        for (uint32_t i = 0; i < body_count; ++i) {
            active[i] = body_from_rigid(active[i], *rigid_bodies[i], local_moments[i]);
        }
    }

    for (uint32_t i = 0; i < body_count; ++i) {
        out_bodies[i] = active[i];
    }

    if (out_results != nullptr) {
        evaluate_force_torque_into(
            active.data(),
            body_count,
            options,
            0,
            1,
            out_results);
    }

    for (auto &rigid_body : rigid_bodies) {
        world.removeRigidBody(rigid_body.get());
    }

    return 0;
#endif
}

}  // extern "C"
