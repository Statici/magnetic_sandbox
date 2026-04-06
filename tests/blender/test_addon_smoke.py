import pytest

bpy = pytest.importorskip("bpy")

import magnetic_sandbox


def test_addon_entry_points_exist() -> None:
    assert callable(magnetic_sandbox.register)
    assert callable(magnetic_sandbox.unregister)
    assert isinstance(magnetic_sandbox.bl_info, dict)
    assert bpy.app.version >= (4, 0, 0)
