# MagSim Native Core

This is the first native boundary for magnetic dynamics.

The exported C ABI is intentionally small and stable:

- ABI/version discovery
- Bullet availability discovery
- ordered batched force/torque evaluation

Bullet is detected with `find_package(Bullet)`. The library can still build
without Bullet so Python/native force parity can be tested on machines that do
not have the collision dependency installed yet. Configure with
`-DMAGSIM_REQUIRE_BULLET=ON` when validating the full rigid-body milestone.

Typical local build:

```powershell
cmake -S native/magsim_core -B native/magsim_core/build
cmake --build native/magsim_core/build --config Release
```
