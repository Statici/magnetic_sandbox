from magnetic_sandbox.runtime import RuntimeState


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
    )

    state.invalidate_field_line_preview_cache()

    assert state.field_line_preview_snapshot is None
    assert state.field_line_preview_trace_cache is None
    assert len(state.field_line_build_history) == 1
