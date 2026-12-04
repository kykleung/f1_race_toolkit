from pathlib import Path
import subprocess

import pytest

import f1_plot_lap_times as plotter
import f1_search_frame as search


PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def sample_race_rows():
    return [
        search.RaceLapRow("formation", "", 120.0, 240.0),
        search.RaceLapRow("lap  1", "1:22.500", 240.0, 322.5),
        search.RaceLapRow("lap  2", "1:17.400", 322.5, 399.9),
        search.RaceLapRow("lap  3", "1:17.100", 399.9, 477.0),
        search.RaceLapRow("lap  4", "1:36.200", 477.0, 573.2),
        search.RaceLapRow("lap  5", "1:16.800", 573.2, 650.0),
        search.RaceLapRow("lap  6", "", 650.0, None),
        search.RaceLapRow("cool down", "", 730.0, None),
    ]


def test_parse_race_lap_number_handles_laps_and_special_rows():
    assert plotter.parse_race_lap_number("lap  1") == 1
    assert plotter.parse_race_lap_number("lap 12") == 12
    assert plotter.parse_race_lap_number("formation") is None
    assert plotter.parse_race_lap_number("cool down") is None
    assert plotter.parse_race_lap_number("hot lap") is None


def test_series_from_race_rows_drops_formation_cooldown_and_untimed_laps():
    series = plotter.series_from_race_rows("jackey", sample_race_rows())
    assert series.label == "jackey"
    assert [lap.lap_number for lap in series.laps] == [1, 2, 3, 4, 5]
    assert [lap.time_seconds for lap in series.laps] == pytest.approx([82.5, 77.4, 77.1, 96.2, 76.8])
    assert [lap.pit_role for lap in series.laps] == [None, None, "in", "out", None]


def test_series_from_race_rows_supports_sub_minute_lap_times():
    rows = [
        search.RaceLapRow("lap  1", "58.250", 10.0, 68.25),
        search.RaceLapRow("lap  2", "57.500", 68.25, 125.75),
        search.RaceLapRow("lap  3", "57.750", 125.75, 183.5),
    ]
    series = plotter.series_from_race_rows("short_track", rows)
    assert [lap.time_seconds for lap in series.laps] == pytest.approx([58.25, 57.5, 57.75])
    assert all(lap.pit_role is None for lap in series.laps)


def test_series_from_race_rows_raises_when_no_timed_laps_exist():
    rows = [
        search.RaceLapRow("formation", "", 10.0, 20.0),
        search.RaceLapRow("lap  1", "", 20.0, None),
        search.RaceLapRow("cool down", "", 100.0, None),
    ]
    with pytest.raises(ValueError, match="empty_race"):
        plotter.series_from_race_rows("empty_race", rows)


def test_flag_pit_laps_uses_median_plus_threshold_and_ignores_standing_start():
    laps = [(1, 83.0), (2, 77.5), (3, 77.2), (4, 95.0), (5, 76.8)]
    flagged = plotter.flag_pit_laps(laps)
    assert [lap.pit_role for lap in flagged] == [None, None, "in", "out", None]


def test_flag_pit_laps_counts_a_lap_exactly_at_the_threshold():
    boundary_laps = [(1, 80.0), (2, 80.0), (3, 80.0 + plotter.PIT_IN_THRESHOLD_SECONDS)]
    assert [lap.pit_role for lap in plotter.flag_pit_laps(boundary_laps)] == [None, "in", "out"]


def test_flag_pit_laps_marks_peak_as_out_and_previous_lap_as_in():
    laps = [(1, 80.0), (2, 80.0), (3, 95.0), (4, 93.0), (5, 80.0), (6, 80.0)]
    flagged = plotter.flag_pit_laps(laps)
    assert [lap.pit_role for lap in flagged] == [None, "in", "out", "out", None, None]


def test_flag_pit_laps_ignores_gradual_end_of_race_slowdown():
    laps = [(1, 94.0), (2, 94.0), (3, 94.0), (4, 98.0), (5, 100.0), (6, 102.0), (7, 106.0)]
    flagged = plotter.flag_pit_laps(laps)
    assert all(lap.pit_role is None for lap in flagged)


def test_flag_pit_laps_does_not_flag_when_fewer_than_minimum_laps():
    short = [(1, 78.0), (2, 110.0)]
    flagged = plotter.flag_pit_laps(short)
    assert [lap.pit_role for lap in flagged] == [None, None]


def test_flag_pit_laps_rejects_non_positive_threshold():
    with pytest.raises(ValueError, match="positive"):
        plotter.flag_pit_laps([(1, 80.0), (2, 80.0), (3, 80.0)], threshold_seconds=0.0)


def test_confirm_pit_roles_keeps_stops_when_pit_lane_hud_is_visible():
    flagged = plotter.flag_pit_laps([(1, 80.0), (2, 80.0), (3, 95.0), (4, 80.0)])
    windows = {1: (10.0, 90.0), 2: (90.0, 170.0), 3: (170.0, 265.0), 4: (265.0, 345.0)}
    seen = []

    def visible(start, end):
        seen.append((start, end))
        return True

    confirmed = plotter.confirm_pit_roles(flagged, windows, visible)
    assert [lap.pit_role for lap in confirmed] == [None, "in", "out", None]
    assert seen == [(170.0, 265.0)]


def test_confirm_pit_roles_clears_stops_without_pit_lane_hud():
    flagged = plotter.flag_pit_laps([(1, 80.0), (2, 80.0), (3, 95.0), (4, 93.0), (5, 80.0)])
    windows = {
        1: (10.0, 90.0),
        2: (90.0, 170.0),
        3: (170.0, 265.0),
        4: (265.0, 358.0),
        5: (358.0, 438.0),
    }
    confirmed = plotter.confirm_pit_roles(flagged, windows, lambda _start, _end: False)
    assert all(lap.pit_role is None for lap in confirmed)


def test_series_from_race_rows_verifies_pit_roles_against_hud_callback():
    rows = sample_race_rows()
    kept = plotter.series_from_race_rows(
        "jackey",
        rows,
        pit_lane_visible=lambda _start, _end: True,
    )
    cleared = plotter.series_from_race_rows(
        "jackey",
        rows,
        pit_lane_visible=lambda _start, _end: False,
    )
    assert [lap.pit_role for lap in kept.laps] == [None, None, "in", "out", None]
    assert all(lap.pit_role is None for lap in cleared.laps)


def test_format_axis_lap_time_formats_minutes_and_rounds_cleanly():
    assert plotter.format_axis_lap_time(78.0) == "1:18.0"
    assert plotter.format_axis_lap_time(65.25) == "1:05.2"
    assert plotter.format_axis_lap_time(59.99) == "1:00.0"
    assert plotter.format_axis_lap_time(45.3) == "45.3"
    assert plotter.format_axis_lap_time(-1.0) == ""


def test_default_output_path_places_png_next_to_first_input():
    output = plotter.default_output_path(["/races/imola/jackey.mp4", "/races/imola/keith.mp4"])
    assert output == Path("/races/imola/jackey_lap_times.png")
    with pytest.raises(ValueError):
        plotter.default_output_path([])


def test_y_axis_break_separates_pit_times_from_race_pace():
    jackey = plotter.series_from_race_rows("jackey", sample_race_rows())
    axis_break = plotter.y_axis_break([jackey])
    assert axis_break is not None
    assert axis_break.race_high < axis_break.pit_low
    assert axis_break.pit_low == pytest.approx(96.2 - plotter.PIT_Y_PAD_SECONDS)


def test_y_axis_break_is_absent_without_pit_laps():
    clean_rows = [
        search.RaceLapRow("lap  1", "1:18.000", 10.0, 88.0),
        search.RaceLapRow("lap  2", "1:17.500", 88.0, 165.5),
        search.RaceLapRow("lap  3", "1:17.200", 165.5, 242.7),
    ]
    series = plotter.series_from_race_rows("clean", clean_rows)
    assert plotter.y_axis_break([series]) is None


def test_build_lap_time_figure_overlays_multiple_series_and_pit_markers():
    stop_rows = [
        search.RaceLapRow("lap  1", "1:20.000", 10.0, 90.0),
        search.RaceLapRow("lap  2", "1:17.000", 90.0, 167.0),
        search.RaceLapRow("lap  3", "1:17.200", 167.0, 244.2),
        search.RaceLapRow("lap  4", "1:35.000", 244.2, 339.2),
        search.RaceLapRow("lap  5", "1:33.000", 339.2, 432.2),
        search.RaceLapRow("lap  6", "1:16.800", 432.2, 509.0),
    ]
    jackey = plotter.series_from_race_rows("jackey", stop_rows)
    keith_rows = [
        search.RaceLapRow("lap  1", "1:21.800", 10.0, 91.8),
        search.RaceLapRow("lap  2", "1:18.000", 91.8, 169.8),
        search.RaceLapRow("lap  3", "1:17.600", 169.8, 247.4),
        search.RaceLapRow("lap  4", "1:17.200", 247.4, 324.6),
        search.RaceLapRow("lap  5", "1:17.000", 324.6, 401.6),
    ]
    keith = plotter.series_from_race_rows("keith", keith_rows)

    figure = plotter.build_lap_time_figure([jackey, keith])
    assert len(figure.axes) == 2
    ax_top, ax_bottom = figure.axes
    assert ax_top.get_ylim()[0] > ax_bottom.get_ylim()[1]
    legend_labels = [text.get_text() for text in ax_bottom.get_legend().get_texts()]
    assert "jackey" in legend_labels
    assert "keith" in legend_labels
    assert plotter.PIT_IN_LEGEND_LABEL in legend_labels
    assert plotter.PIT_OUT_LEGEND_LABEL in legend_labels
    assert [text.get_text() for text in ax_top.texts] == [
        plotter.PIT_OUT_ANNOTATION,
        plotter.PIT_OUT_ANNOTATION,
    ]
    assert [text.get_text() for text in ax_bottom.texts] == [plotter.PIT_IN_ANNOTATION]
    assert ax_bottom.get_xlim()[0] == 0
    max_lap = max(lap.lap_number for lap in jackey.laps)
    assert ax_bottom.get_xlim()[1] == max_lap
    assert all(0 <= tick <= max_lap for tick in ax_bottom.get_xticks())
    assert ax_bottom.get_xticks()[-1] == max_lap


def test_build_lap_time_figure_keeps_race_pace_in_markers_on_true_y():
    rows = [
        search.RaceLapRow("lap  1", "1:20.000", 10.0, 90.0),
        search.RaceLapRow("lap  2", "1:17.000", 90.0, 167.0),
        search.RaceLapRow("lap  3", "1:17.200", 167.0, 244.2),
        search.RaceLapRow("lap  4", "1:35.000", 244.2, 339.2),
        search.RaceLapRow("lap  5", "1:16.800", 339.2, 416.0),
    ]
    series = plotter.series_from_race_rows("jackey", rows)
    assert [lap.pit_role for lap in series.laps] == [None, None, "in", "out", None]
    axis_break = plotter.y_axis_break([series])
    assert axis_break is not None
    in_lap = series.laps[2]
    assert in_lap.time_seconds < axis_break.pit_low

    figure = plotter.build_lap_time_figure([series])
    ax_top, ax_bottom = figure.axes
    assert [text.get_text() for text in ax_top.texts] == [plotter.PIT_OUT_ANNOTATION]
    assert [text.get_text() for text in ax_bottom.texts] == [plotter.PIT_IN_ANNOTATION]
    in_markers = [
        line
        for line in ax_bottom.lines
        if line.get_marker() == plotter.PIT_IN_MARKER
        and list(line.get_xdata()) == [in_lap.lap_number]
    ]
    assert len(in_markers) == 1
    assert in_markers[0].get_ydata()[0] == pytest.approx(in_lap.time_seconds)


def test_build_lap_time_figure_omits_pit_legend_when_no_pit_laps():
    clean_rows = [
        search.RaceLapRow("lap  1", "1:18.000", 10.0, 88.0),
        search.RaceLapRow("lap  2", "1:17.500", 88.0, 165.5),
        search.RaceLapRow("lap  3", "1:17.200", 165.5, 242.7),
    ]
    series = plotter.series_from_race_rows("clean", clean_rows)
    figure = plotter.build_lap_time_figure([series])
    assert len(figure.axes) == 1
    ax = figure.axes[0]
    legend_labels = [text.get_text() for text in ax.get_legend().get_texts()]
    assert legend_labels == ["clean"]
    assert list(ax.texts) == []
    line = ax.lines[0]
    assert list(line.get_xdata()) == [1, 2, 3]
    assert list(line.get_ydata()) == pytest.approx([78.0, 77.5, 77.2])


def test_build_lap_time_figure_rejects_empty_series():
    with pytest.raises(ValueError, match="DriverSeries"):
        plotter.build_lap_time_figure([])


def test_run_writes_valid_png_with_injected_indexer(tmp_path):
    first_video = tmp_path / "jackey.mp4"
    second_video = tmp_path / "keith.mp4"
    first_video.touch()
    second_video.touch()
    rows_by_video = {
        str(first_video): sample_race_rows(),
        str(second_video): [
            search.RaceLapRow("formation", "", 50.0, 170.0),
            search.RaceLapRow("lap  1", "1:22.000", 170.0, 252.0),
            search.RaceLapRow("lap  2", "1:17.900", 252.0, 329.9),
            search.RaceLapRow("lap  3", "1:17.500", 329.9, 407.4),
            search.RaceLapRow("cool down", "", 407.4, None),
        ],
    }

    output = plotter.run(
        [first_video, second_video],
        index_race=lambda path: rows_by_video[path],
        pit_lane_visible=lambda _start, _end: True,
    )
    assert output == tmp_path / "jackey_lap_times.png"
    assert output.is_file()
    assert output.read_bytes().startswith(PNG_SIGNATURE)


def test_run_respects_explicit_output_path(tmp_path):
    video = tmp_path / "jackey.mp4"
    video.touch()
    custom_output = tmp_path / "custom_chart.png"
    saved = plotter.run(
        [video],
        output_path=custom_output,
        index_race=lambda _path: sample_race_rows(),
        pit_lane_visible=lambda _start, _end: True,
    )
    assert saved == custom_output
    assert custom_output.read_bytes().startswith(PNG_SIGNATURE)


def test_run_propagates_non_race_error_from_indexer(tmp_path):
    video = tmp_path / "quali.mp4"
    video.touch()

    def reject_quali(path):
        raise ValueError(f"Not a race session: {path}")

    with pytest.raises(ValueError, match="Not a race session"):
        plotter.run([video], index_race=reject_quali)


def test_run_names_the_video_whose_indexing_failed(tmp_path):
    video = tmp_path / "keith.mp4"
    video.touch()

    def fail_ffmpeg(_path):
        raise subprocess.CalledProcessError(1, ["ffmpeg"])

    with pytest.raises(ValueError, match="keith.mp4"):
        plotter.run([video], index_race=fail_ffmpeg)


def test_run_checks_paths_before_indexing(tmp_path):
    def must_not_index(_path):
        raise AssertionError("indexed a missing video")

    with pytest.raises(ValueError, match="No video file"):
        plotter.run([tmp_path / "missing.mp4"], index_race=must_not_index)
    video = tmp_path / "jackey.mp4"
    video.touch()
    with pytest.raises(ValueError, match="Output directory"):
        plotter.run([video], output_path=tmp_path / "absent" / "out.png", index_race=must_not_index)


def test_run_rejects_invalid_arguments():
    with pytest.raises(ValueError, match="video path"):
        plotter.run([])
    with pytest.raises(ValueError, match="positive"):
        plotter.run(["race.mp4"], pit_threshold_seconds=0.0)


def test_main_parses_flags_and_calls_run(monkeypatch, tmp_path, capsys):
    captured = {}

    def fake_run(video_paths, output_path=None, pit_threshold_seconds=0.0):
        captured["video_paths"] = video_paths
        captured["output_path"] = output_path
        captured["pit_threshold_seconds"] = pit_threshold_seconds
        return tmp_path / "out.png"

    monkeypatch.setattr(plotter, "run", fake_run)
    monkeypatch.setattr(
        "sys.argv",
        [
            "f1_plot_lap_times.py",
            "jackey.mp4",
            "keith.mp4",
            "--output",
            str(tmp_path / "out.png"),
            "--pit-threshold",
            "12.5",
        ],
    )
    plotter.main()
    assert captured == {
        "video_paths": ["jackey.mp4", "keith.mp4"],
        "output_path": str(tmp_path / "out.png"),
        "pit_threshold_seconds": 12.5,
    }
    assert "out.png" in capsys.readouterr().out
