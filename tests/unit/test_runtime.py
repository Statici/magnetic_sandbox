import json

from magnetic_sandbox.runtime import RuntimeState, serialize_field_line_export_payload


def test_runtime_state_appends_and_selects_latest_build_record() -> None:
    state = RuntimeState()
    record = state.append_field_line_build_record(
        scene_summary={"source_count": 2},
        settings_summary={"max_steps": 32},
        diagnostics={"trace_path": "CPU"},
        timings_ms={"total_rebuild_ms": 12.5},
        preview_build_stats={"backend_request_count": 1},
        trace_backend_stats={"backend_name": "ParallelFieldLineTraceBackend"},
        trace_stats={"total_raw_step_count": 20},
        epoch_stats={},
        overlap_stats={},
    )

    assert record.build_id == 1
    assert state.selected_field_line_build == record
    assert state.field_line_selected_build_index == 0
    assert state.selected_field_line_build is not None
    assert state.selected_field_line_build.as_dict()["diagnostics"]["trace_path"] == "CPU"


def test_runtime_state_history_navigation_moves_across_records() -> None:
    state = RuntimeState()
    for index in range(3):
        state.append_field_line_build_record(
            scene_summary={"source_count": index + 1},
            settings_summary={},
            diagnostics={"trace_path": f"path-{index}"},
            timings_ms={},
            preview_build_stats={},
            trace_backend_stats={},
            trace_stats={},
            epoch_stats={},
            overlap_stats={},
        )

    assert state.selected_field_line_build is not None
    assert state.selected_field_line_build.build_id == 3
    assert state.select_previous_field_line_build() is not None
    assert state.selected_field_line_build is not None
    assert state.selected_field_line_build.build_id == 2
    assert state.select_previous_field_line_build() is not None
    assert state.selected_field_line_build is not None
    assert state.selected_field_line_build.build_id == 1
    assert state.select_next_field_line_build() is not None
    assert state.selected_field_line_build is not None
    assert state.selected_field_line_build.build_id == 2


def test_runtime_state_history_limit_discards_oldest_records() -> None:
    state = RuntimeState(field_line_build_history_limit=2)
    for index in range(3):
        state.append_field_line_build_record(
            scene_summary={"source_count": index},
            settings_summary={},
            diagnostics={"trace_path": f"path-{index}"},
            timings_ms={},
            preview_build_stats={},
            trace_backend_stats={},
            trace_stats={},
            epoch_stats={},
            overlap_stats={},
        )

    assert [record.build_id for record in state.field_line_build_history] == [2, 3]
    assert state.selected_field_line_build is not None
    assert state.selected_field_line_build.build_id == 3


def test_runtime_state_clear_all_resets_build_history() -> None:
    state = RuntimeState()
    state.append_field_line_build_record(
        scene_summary={},
        settings_summary={},
        diagnostics={},
        timings_ms={},
        preview_build_stats={},
        trace_backend_stats={},
        trace_stats={},
        epoch_stats={},
        overlap_stats={},
    )

    state.clear_all()

    assert state.field_line_build_history == []
    assert state.selected_field_line_build is None


def test_runtime_state_can_invalidate_preview_cache_without_dropping_history() -> None:
    state = RuntimeState(
        field_line_preview_snapshot={"line_count": 2},
        field_line_preview_trace_cache={"cached": True},
    )
    state.append_field_line_build_record(
        scene_summary={},
        settings_summary={},
        diagnostics={},
        timings_ms={},
        preview_build_stats={},
        trace_backend_stats={},
        trace_stats={},
        epoch_stats={},
        overlap_stats={},
    )

    state.invalidate_field_line_preview_cache()

    assert state.field_line_preview_snapshot is None
    assert state.field_line_preview_trace_cache is None
    assert len(state.field_line_build_history) == 1


def test_runtime_state_stores_live_simulation_velocities_separately() -> None:
    state = RuntimeState()

    state.set_magnetic_simulation_velocity(
        "magnet-a",
        linear_velocity=(1, 2, 3),
        angular_velocity=(4, 5, 6),
    )

    assert state.magnetic_simulation_velocity("magnet-a") == (
        (1.0, 2.0, 3.0),
        (4.0, 5.0, 6.0),
    )


def test_runtime_state_can_clear_and_prune_live_simulation_velocities() -> None:
    state = RuntimeState()
    state.set_magnetic_simulation_velocity(
        "keep",
        linear_velocity=(1.0, 0.0, 0.0),
        angular_velocity=(0.0, 1.0, 0.0),
    )
    state.set_magnetic_simulation_velocity(
        "drop",
        linear_velocity=(2.0, 0.0, 0.0),
        angular_velocity=(0.0, 2.0, 0.0),
    )

    state.prune_magnetic_simulation_state(("keep",))

    assert state.magnetic_simulation_velocity("keep") is not None
    assert state.magnetic_simulation_velocity("drop") is None

    state.magnetic_simulation_session = object()
    state.clear_magnetic_simulation_state()

    assert state.magnetic_simulation_velocity("keep") is None
    assert state.magnetic_simulation_session is None


def test_runtime_state_can_clear_live_session_without_clearing_velocities() -> None:
    state = RuntimeState()
    state.set_magnetic_simulation_velocity(
        "keep",
        linear_velocity=(1.0, 0.0, 0.0),
        angular_velocity=(0.0, 1.0, 0.0),
    )
    state.magnetic_simulation_session = object()

    state.clear_magnetic_simulation_session()

    assert state.magnetic_simulation_velocity("keep") is not None
    assert state.magnetic_simulation_session is None


def test_runtime_state_can_build_selected_build_export_payload() -> None:
    state = RuntimeState()
    for index in range(2):
        state.append_field_line_build_record(
            scene_summary={"source_count": index + 1},
            settings_summary={"max_steps": 64 + index},
            diagnostics={"trace_path": f"path-{index}"},
            timings_ms={"total_rebuild_ms": 10.0 + index},
            preview_build_stats={"backend_request_count": index + 1},
            trace_backend_stats={"cpu_request_count": index + 2},
            trace_stats={"total_raw_step_count": 20 + index},
            epoch_stats={"epoch_count": index},
            overlap_stats={"checkpoint_count": index},
        )

    state.select_previous_field_line_build()
    payload = state.build_field_line_export_payload(
        selected_only=True,
        environment={"blender_version": "4.2.0"},
    )

    assert payload["schema_version"] == 1
    assert payload["export_scope"] == "selected_build"
    assert payload["history_size"] == 2
    assert payload["selected_build_id"] == 1
    assert payload["environment"]["blender_version"] == "4.2.0"
    assert payload["environment"]["python_version"]
    assert len(payload["builds"]) == 1
    assert payload["builds"][0]["build_id"] == 1
    assert payload["builds"][0]["diagnostics"]["trace_path"] == "path-0"
    assert payload["builds"][0]["overlap_stats"]["checkpoint_count"] == 0


def test_runtime_state_can_build_full_history_export_payload() -> None:
    state = RuntimeState()
    for index in range(3):
        state.append_field_line_build_record(
            scene_summary={"source_count": index + 1},
            settings_summary={"max_steps": 64 + index},
            diagnostics={"trace_path": f"path-{index}"},
            timings_ms={},
            preview_build_stats={},
            trace_backend_stats={},
            trace_stats={},
            epoch_stats={},
            overlap_stats={},
        )

    payload = state.build_field_line_export_payload(selected_only=False)

    assert payload["export_scope"] == "full_history"
    assert payload["history_size"] == 3
    assert payload["selected_build_id"] == 3
    assert [record["build_id"] for record in payload["builds"]] == [1, 2, 3]


def test_runtime_export_payload_serialization_round_trips_as_json() -> None:
    state = RuntimeState()
    state.append_field_line_build_record(
        scene_summary={"source_count": 1},
        settings_summary={"quality_mode": "BALANCED"},
        diagnostics={"trace_path": "CPU"},
        timings_ms={"total_rebuild_ms": 12.5},
        preview_build_stats={"backend_request_count": 1},
        trace_backend_stats={"cpu_request_count": 1},
        trace_stats={"total_raw_step_count": 20},
        epoch_stats={},
        overlap_stats={},
    )

    serialized = serialize_field_line_export_payload(
        state.build_field_line_export_payload(selected_only=False)
    )
    payload = json.loads(serialized)

    assert payload["schema_version"] == 1
    assert payload["builds"][0]["settings_summary"]["quality_mode"] == "BALANCED"
    assert serialized.endswith("\n")
