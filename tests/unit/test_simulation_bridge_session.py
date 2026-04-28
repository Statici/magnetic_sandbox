import importlib
import sys
from types import ModuleType, SimpleNamespace


class _DummyMatrix:
    @staticmethod
    def Diagonal(_value):
        return _DummyMatrix()

    @staticmethod
    def Translation(_value):
        return _DummyMatrix()

    def __init__(self, *_args, **_kwargs):
        pass

    def __matmul__(self, _other):
        return self

    def to_4x4(self):
        return self

    def to_quaternion(self):
        return SimpleNamespace(dot=lambda _other: 1.0)


class _RemovedBlenderObject:
    def __getattribute__(self, name):
        if name in {"__class__", "__repr__"}:
            return object.__getattribute__(self, name)
        raise ReferenceError("StructRNA of type Object has been removed")


def _load_simulation_bridge(monkeypatch):
    mathutils = ModuleType("mathutils")
    mathutils.Matrix = _DummyMatrix
    mathutils.Vector = tuple
    monkeypatch.setitem(sys.modules, "mathutils", mathutils)

    scene_bridge = ModuleType("magnetic_sandbox.scene_bridge")
    scene_bridge.iter_scene_magnet_sources = lambda _scene: ()
    scene_bridge.magnet_source_from_object = lambda _obj: None
    monkeypatch.setitem(sys.modules, "magnetic_sandbox.scene_bridge", scene_bridge)

    sys.modules.pop("magnetic_sandbox.simulation_bridge", None)
    return importlib.import_module("magnetic_sandbox.simulation_bridge")


def test_cached_simulation_session_is_stale_when_cached_object_was_removed(monkeypatch) -> None:
    simulation_bridge = _load_simulation_bridge(monkeypatch)
    try:
        live_object = SimpleNamespace(
            session_uid="source-1",
            name_full="Magnet",
            name="Magnet",
            magnetic_sandbox=SimpleNamespace(is_source=True),
        )
        scene = SimpleNamespace(objects=(live_object,))
        session = simulation_bridge.MagneticSimulationSession(
            objects=(_RemovedBlenderObject(),),
            bodies=(SimpleNamespace(stable_id="source-1"),),
            backend=object(),
            backend_name="Cached",
            native_status=SimpleNamespace(),
        )

        assert simulation_bridge._cached_session_is_usable(scene, session) is False
    finally:
        sys.modules.pop("magnetic_sandbox.simulation_bridge", None)
