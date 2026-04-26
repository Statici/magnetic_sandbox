# MagSim Native Core

This is the first native boundary for magnetic dynamics.

The exported C ABI is intentionally small and stable:

- ABI/version discovery
- Bullet availability discovery
- ordered batched force/torque evaluation
- Bullet-backed rigid-body stepping for dynamic magnetic bodies
- locked magnetic bodies that act as fixed field sources and collision bodies

Bullet is detected with `find_package(Bullet)`. The library can still build
without Bullet so Python/native force parity can be tested on machines that do
not have the collision dependency installed yet. Configure with
`-DMAGSIM_REQUIRE_BULLET=ON` when validating the full rigid-body milestone.
The local Blender add-on package uses `bullet3[double-precision]` from vcpkg,
so the CMake build defaults `MAGSIM_BULLET_DOUBLE_PRECISION` to `ON`.

Typical local build:

```powershell
cmake -S native/magsim_core -B native/magsim_core/build
cmake --build native/magsim_core/build --config Release
```

Typical Bullet-enabled local build:

```powershell
cmake --fresh -S native/magsim_core -B native/magsim_core/build -G "Visual Studio 17 2022" -A x64 -DCMAKE_TOOLCHAIN_FILE=C:/vcpkg/scripts/buildsystems/vcpkg.cmake -DVCPKG_TARGET_TRIPLET=x64-windows -DMAGSIM_REQUIRE_BULLET=ON
cmake --build native/magsim_core/build --config Release
```
