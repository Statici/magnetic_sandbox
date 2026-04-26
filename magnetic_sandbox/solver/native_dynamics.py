"""ctypes loader for the native magnetic dynamics core.

The native library is optional at import time. When it is not built or cannot
be loaded, callers can keep using the Python reference backend and surface a
clear status in Blender instead of failing add-on registration.
"""

from __future__ import annotations

import ctypes
import os
import sys
from dataclasses import dataclass
from pathlib import Path

from .dynamics import (
    ForceTorqueBatchResult,
    ForceTorqueRequest,
    ForceTorqueResult,
    MagneticBodyState,
    MagneticDynamicsBackend,
)
from .models import MagnetShape

NATIVE_CORE_ABI_VERSION = 2


class MagsimNativeError(RuntimeError):
    """Raised when the native core is requested but unavailable or incompatible."""


@dataclass(frozen=True)
class NativeCoreStatus:
    """Small status record used by UI and tests."""

    available: bool
    path: str | None = None
    reason: str | None = None
    abi_version: int | None = None
    bullet_available: bool = False


class _Vec3(ctypes.Structure):
    _fields_ = (("x", ctypes.c_double), ("y", ctypes.c_double), ("z", ctypes.c_double))


class _Mat3(ctypes.Structure):
    _fields_ = (("row0", _Vec3), ("row1", _Vec3), ("row2", _Vec3))


class _BodyState(ctypes.Structure):
    _fields_ = (
        ("shape", ctypes.c_int32),
        ("collision_shape", ctypes.c_int32),
        ("flags", ctypes.c_uint32),
        ("position", _Vec3),
        ("size", _Vec3),
        ("orientation", _Mat3),
        ("dipole_moment", _Vec3),
        ("linear_velocity", _Vec3),
        ("angular_velocity", _Vec3),
        ("fluid_velocity", _Vec3),
        ("mass", ctypes.c_double),
        ("linear_damping", ctypes.c_double),
        ("angular_damping", ctypes.c_double),
        ("fluid_linear_drag", ctypes.c_double),
        ("fluid_angular_drag", ctypes.c_double),
    )


class _Options(ctypes.Structure):
    _fields_ = (
        ("fixed_timestep", ctypes.c_double),
        ("substeps", ctypes.c_int32),
        ("gravity", _Vec3),
        ("soften_radius", ctypes.c_double),
        ("force_scale", ctypes.c_double),
        ("torque_scale", ctypes.c_double),
        ("interaction_cutoff", ctypes.c_double),
        ("default_fluid_velocity", _Vec3),
        ("default_fluid_linear_drag", ctypes.c_double),
        ("default_fluid_angular_drag", ctypes.c_double),
        ("solver_iterations", ctypes.c_int32),
    )


class _ForceTorqueResult(ctypes.Structure):
    _fields_ = (
        ("force", _Vec3),
        ("torque", _Vec3),
        ("field_at_center", _Vec3),
        ("potential_energy", ctypes.c_double),
        ("pair_count", ctypes.c_uint32),
    )


class NativeMagSimCore:
    """Loaded native dynamic library with ABI validation."""

    def __init__(self, library: ctypes.CDLL, path: Path) -> None:
        self.library = library
        self.path = path
        self.library.magsim_core_abi_version.argtypes = ()
        self.library.magsim_core_abi_version.restype = ctypes.c_int32
        abi_version = int(self.library.magsim_core_abi_version())
        if abi_version != NATIVE_CORE_ABI_VERSION:
            raise MagsimNativeError(
                f"Native MagSim ABI {abi_version} does not match Python ABI {NATIVE_CORE_ABI_VERSION}."
            )
        try:
            self._bind()
        except AttributeError as exc:
            raise MagsimNativeError(f"Native MagSim ABI {abi_version} is missing an expected symbol: {exc}") from exc
        self.abi_version = abi_version
        self.bullet_available = bool(self.library.magsim_bullet_available())

    @classmethod
    def load(cls, search_paths: tuple[Path, ...] | None = None) -> "NativeMagSimCore":
        """Load the first compatible native core found in the search paths."""

        errors: list[str] = []
        for path in search_paths or default_native_search_paths():
            if not path.exists():
                continue
            try:
                return cls(ctypes.CDLL(str(path)), path)
            except OSError as exc:
                errors.append(f"{path}: {exc}")
            except MagsimNativeError:
                raise
        detail = "; ".join(errors) if errors else "no native library file found"
        raise MagsimNativeError(f"Native MagSim core unavailable: {detail}")

    @classmethod
    def status(cls, search_paths: tuple[Path, ...] | None = None) -> NativeCoreStatus:
        """Return load status without raising for normal unavailable states."""

        try:
            core = cls.load(search_paths)
        except Exception as exc:
            return NativeCoreStatus(available=False, reason=str(exc))
        return NativeCoreStatus(
            available=True,
            path=str(core.path),
            abi_version=core.abi_version,
            bullet_available=core.bullet_available,
        )

    def evaluate_force_torque(self, request: ForceTorqueRequest) -> ForceTorqueBatchResult:
        """Evaluate a force/torque request through the native C ABI."""

        body_count = len(request.bodies)
        body_array = (_BodyState * body_count)(*(_pack_body(body) for body in request.bodies))
        output_array = (_ForceTorqueResult * body_count)()
        status = self.library.magsim_evaluate_force_torque(
            body_array,
            ctypes.c_uint32(body_count),
            _pack_options(request.options),
            ctypes.c_int32(1 if request.include_gravity else 0),
            ctypes.c_int32(1 if request.include_drag else 0),
            output_array,
        )
        if int(status) != 0:
            raise MagsimNativeError(f"Native force/torque evaluation failed with status {int(status)}.")

        return ForceTorqueBatchResult(
            tuple(
                ForceTorqueResult(
                    stable_id=body.stable_id,
                    force=_unpack_vec3(output.force),
                    torque=_unpack_vec3(output.torque),
                    field_at_center=_unpack_vec3(output.field_at_center),
                    potential_energy=float(output.potential_energy),
                    pair_count=int(output.pair_count),
                )
                for body, output in zip(request.bodies, output_array, strict=True)
            )
        )

    def step_bodies(
        self,
        bodies: tuple[MagneticBodyState, ...],
        options,
    ) -> tuple[MagneticBodyState, ...]:
        """Advance bodies through the native Bullet-backed stepper."""

        body_count = len(bodies)
        body_array = (_BodyState * body_count)(*(_pack_body(body) for body in bodies))
        output_array = (_BodyState * body_count)()
        result_array = (_ForceTorqueResult * body_count)()
        status = self.library.magsim_step_bodies(
            body_array,
            ctypes.c_uint32(body_count),
            _pack_options(options),
            output_array,
            result_array,
        )
        if int(status) != 0:
            raise MagsimNativeError(f"Native Bullet body step failed with status {int(status)}.")

        return tuple(
            _unpack_body(template, output)
            for template, output in zip(bodies, output_array, strict=True)
        )

    def _bind(self) -> None:
        self.library.magsim_core_abi_version.argtypes = ()
        self.library.magsim_core_abi_version.restype = ctypes.c_int32
        self.library.magsim_bullet_available.argtypes = ()
        self.library.magsim_bullet_available.restype = ctypes.c_int32
        self.library.magsim_evaluate_force_torque.argtypes = (
            ctypes.POINTER(_BodyState),
            ctypes.c_uint32,
            _Options,
            ctypes.c_int32,
            ctypes.c_int32,
            ctypes.POINTER(_ForceTorqueResult),
        )
        self.library.magsim_evaluate_force_torque.restype = ctypes.c_int32
        self.library.magsim_step_bodies.argtypes = (
            ctypes.POINTER(_BodyState),
            ctypes.c_uint32,
            _Options,
            ctypes.POINTER(_BodyState),
            ctypes.POINTER(_ForceTorqueResult),
        )
        self.library.magsim_step_bodies.restype = ctypes.c_int32


class NativeMagneticDynamicsBackend(MagneticDynamicsBackend):
    """Magnetic dynamics backend backed by the native C ABI library."""

    def __init__(self, core: NativeMagSimCore | None = None) -> None:
        self.core = core or NativeMagSimCore.load()

    def evaluate_force_torque(self, request: ForceTorqueRequest) -> ForceTorqueBatchResult:
        return self.core.evaluate_force_torque(request)

    def step_bodies(
        self,
        bodies: tuple[MagneticBodyState, ...],
        options,
    ) -> tuple[MagneticBodyState, ...]:
        return self.core.step_bodies(bodies, options)


def default_native_search_paths() -> tuple[Path, ...]:
    """Return likely native library paths for source trees and packaged add-ons."""

    package_root = Path(__file__).resolve().parents[1]
    repo_root = package_root.parent
    env_path = os.environ.get("MAGSIM_NATIVE_CORE")
    names = _native_library_names()
    paths: list[Path] = []
    if env_path:
        paths.append(Path(env_path))
    for base in (
        package_root / "bin",
        repo_root / "native" / "magsim_core" / "build",
        repo_root / "native" / "magsim_core" / "build" / "Release",
        repo_root / "native" / "magsim_core" / "build" / "Debug",
    ):
        for name in names:
            paths.append(base / name)
    return tuple(paths)


def _native_library_names() -> tuple[str, ...]:
    if sys.platform.startswith("win"):
        return ("magsim_core.dll",)
    if sys.platform == "darwin":
        return ("libmagsim_core.dylib", "magsim_core.dylib")
    return ("libmagsim_core.so", "magsim_core.so")


def _pack_body(body: MagneticBodyState) -> _BodyState:
    flags = 0
    if body.fluid_drag_enabled:
        flags |= 1
    if body.locked:
        flags |= 2
    return _BodyState(
        shape=_shape_code(body.shape),
        collision_shape=_collision_shape_code(body.collision_shape),
        flags=flags,
        position=_pack_vec3(body.position),
        size=_pack_vec3(body.size),
        orientation=_pack_mat3(body.orientation),
        dipole_moment=_pack_vec3(body.dipole_moment),
        linear_velocity=_pack_vec3(body.linear_velocity),
        angular_velocity=_pack_vec3(body.angular_velocity),
        fluid_velocity=_pack_vec3(body.fluid_velocity),
        mass=float(body.mass),
        linear_damping=float(body.linear_damping),
        angular_damping=float(body.angular_damping),
        fluid_linear_drag=float(body.fluid_linear_drag),
        fluid_angular_drag=float(body.fluid_angular_drag),
    )


def _unpack_body(template: MagneticBodyState, body: _BodyState) -> MagneticBodyState:
    return MagneticBodyState(
        stable_id=template.stable_id,
        shape=template.shape,
        position=_unpack_vec3(body.position),
        size=_unpack_vec3(body.size),
        orientation=_unpack_mat3(body.orientation),
        dipole_moment=_unpack_vec3(body.dipole_moment),
        linear_velocity=_unpack_vec3(body.linear_velocity),
        angular_velocity=_unpack_vec3(body.angular_velocity),
        mass=float(body.mass),
        locked=template.locked,
        linear_damping=float(body.linear_damping),
        angular_damping=float(body.angular_damping),
        fluid_drag_enabled=template.fluid_drag_enabled,
        fluid_velocity=_unpack_vec3(body.fluid_velocity),
        fluid_linear_drag=float(body.fluid_linear_drag),
        fluid_angular_drag=float(body.fluid_angular_drag),
        collision_shape=template.collision_shape,
    )


def _pack_options(options) -> _Options:
    return _Options(
        fixed_timestep=float(options.fixed_timestep),
        substeps=int(options.substeps),
        gravity=_pack_vec3(options.gravity),
        soften_radius=float(options.soften_radius),
        force_scale=float(options.force_scale),
        torque_scale=float(options.torque_scale),
        interaction_cutoff=float(options.interaction_cutoff),
        default_fluid_velocity=_pack_vec3(options.default_fluid_velocity),
        default_fluid_linear_drag=float(options.default_fluid_linear_drag),
        default_fluid_angular_drag=float(options.default_fluid_angular_drag),
        solver_iterations=int(options.solver_iterations),
    )


def _pack_vec3(vector) -> _Vec3:
    return _Vec3(float(vector[0]), float(vector[1]), float(vector[2]))


def _pack_mat3(matrix) -> _Mat3:
    return _Mat3(_pack_vec3(matrix[0]), _pack_vec3(matrix[1]), _pack_vec3(matrix[2]))


def _unpack_vec3(vector: _Vec3) -> tuple[float, float, float]:
    return (float(vector.x), float(vector.y), float(vector.z))


def _unpack_mat3(matrix: _Mat3) -> tuple[tuple[float, float, float], ...]:
    return (_unpack_vec3(matrix.row0), _unpack_vec3(matrix.row1), _unpack_vec3(matrix.row2))


def _shape_code(shape: MagnetShape) -> int:
    if shape == MagnetShape.CYLINDER:
        return 2
    return 1


def _collision_shape_code(collision_shape: str) -> int:
    if collision_shape == "BOX":
        return 1
    if collision_shape == "CYLINDER":
        return 2
    if collision_shape == "SPHERE":
        return 3
    return 0
