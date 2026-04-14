from types import SimpleNamespace

from magnetic_sandbox.preview_invalidation import scene_source_names, source_membership_changed


def _fake_object(name: str, *, is_source: bool) -> SimpleNamespace:
    return SimpleNamespace(
        name=name,
        magnetic_sandbox=SimpleNamespace(is_source=is_source),
    )


def test_scene_source_names_filters_to_tagged_sources_in_order() -> None:
    objects = (
        _fake_object("magnet_a", is_source=True),
        _fake_object("plain_mesh", is_source=False),
        _fake_object("magnet_b", is_source=True),
    )

    assert scene_source_names(objects) == ("magnet_a", "magnet_b")


def test_source_membership_changed_detects_deleted_source() -> None:
    cached_source_names = ("magnet_a", "magnet_b")
    current_source_names = ("magnet_a",)

    assert source_membership_changed(cached_source_names, current_source_names)


def test_source_membership_changed_ignores_identical_source_sets() -> None:
    source_names = ("magnet_a", "magnet_b")

    assert not source_membership_changed(source_names, source_names)
