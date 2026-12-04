import argparse
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
import re
import statistics
import subprocess
import sys
from typing import Literal, NamedTuple

from matplotlib import gridspec
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.ticker import FuncFormatter, MaxNLocator

import f1_search_frame as search

DEFAULT_OUTPUT_SUFFIX = "_lap_times.png"
MILLISECONDS_PER_SECOND = 1000.0
TENTHS_PER_SECOND = 10
TENTHS_PER_MINUTE = 600
PIT_IN_THRESHOLD_SECONDS = 10.0
PIT_OUT_MIN_JUMP_SECONDS = 8.0
PIT_IN_MIN_LAPS = 3
RACE_LAP_NAME_PATTERN = re.compile(r"^lap\s+(\d+)$")

PLOT_WIDTH_INCHES = 12.0
PLOT_HEIGHT_INCHES = 6.0
PLOT_DPI = 150
PLOT_Y_MARGIN = 0.08
PLOT_Y_PAD_SECONDS = 0.4
PIT_Y_PAD_SECONDS = 2.0
Y_BREAK_MIN_GAP_SECONDS = 2.0
BROKEN_AXIS_HEIGHT_RATIOS = (1.5, 3)
BROKEN_AXIS_HSPACE = 0.06
AXIS_BREAK_DIAGONAL_SIZE = 0.012
LAP_MARKER_SIZE = 5.0
PIT_MARKER_SIZE = 8.0
PIT_MARKER_EDGE_WIDTH = 1.5
PIT_MARKER_ZORDER = 4
PIT_IN_MARKER = "D"
PIT_OUT_MARKER = "s"
PIT_IN_ANNOTATION = "PIT IN"
PIT_OUT_ANNOTATION = "PIT OUT"
PIT_ANNOTATION_OFFSET_PT = 7
PIT_ANNOTATION_FONT_SIZE = 8
PIT_LEGEND_COLOUR = "black"
PIT_IN_LEGEND_LABEL = "Pit-in lap"
PIT_OUT_LEGEND_LABEL = "Pit-out lap"
GRID_ALPHA = 0.35
PLOT_TITLE = "Race Lap Times"

PitRole = Literal["in", "out"]


class YAxisBreak(NamedTuple):
    race_low: float
    race_high: float
    pit_low: float
    pit_high: float


@dataclass(frozen=True)
class TimedLap:
    lap_number: int
    time_seconds: float
    pit_role: PitRole | None

    @property
    def is_pit_stop(self) -> bool:
        return self.pit_role is not None


@dataclass(frozen=True)
class DriverSeries:
    label: str
    laps: tuple[TimedLap, ...]


def parse_race_lap_number(name: str) -> int | None:
    if name in (search.RACE_FORMATION_KIND, search.RACE_COOLDOWN_KIND):
        return None
    match = RACE_LAP_NAME_PATTERN.match(name)
    if match is None:
        return None
    return int(match.group(1))


def flag_pit_laps(
    timed_laps: Sequence[tuple[int, float]],
    threshold_seconds: float = PIT_IN_THRESHOLD_SECONDS,
) -> tuple[TimedLap, ...]:
    """Mark sharp slow peaks as pit-out and the lap before each peak as pit-in.

    A gradual end-of-race slowdown can cross the slow threshold without a pit.
    Only the first slow lap of a run counts as a pit-out when it jumps hard from
    the previous lap.
    """
    if threshold_seconds <= 0:
        raise ValueError(f"pit_threshold_seconds must be positive, got {threshold_seconds}")
    if len(timed_laps) < PIT_IN_MIN_LAPS:
        cutoff = float("inf")
    else:
        cutoff = statistics.median(time_seconds for _lap_number, time_seconds in timed_laps) + threshold_seconds
    roles: list[PitRole | None] = [None] * len(timed_laps)
    was_slow = False
    for index, (_lap_number, time_seconds) in enumerate(timed_laps):
        is_slow = time_seconds >= cutoff
        if is_slow and not was_slow:
            previous_time = timed_laps[index - 1][1] if index > 0 else 0.0
            if time_seconds - previous_time >= PIT_OUT_MIN_JUMP_SECONDS:
                roles[index] = "out"
                if index > 0 and roles[index - 1] is None:
                    roles[index - 1] = "in"
                was_slow = True
            else:
                was_slow = False
            continue
        if is_slow and was_slow:
            roles[index] = "out"
        was_slow = is_slow
    return tuple(
        TimedLap(lap_number=lap_number, time_seconds=time_seconds, pit_role=role)
        for (lap_number, time_seconds), role in zip(timed_laps, roles, strict=True)
    )


def race_lap_windows(rows: Sequence[search.RaceLapRow]) -> dict[int, tuple[float, float]]:
    windows: dict[int, tuple[float, float]] = {}
    for row in rows:
        lap_number = parse_race_lap_number(row.name)
        if lap_number is None or row.end is None:
            continue
        windows[lap_number] = (row.start, row.end)
    return windows


def pit_stop_window(
    laps: Sequence[TimedLap],
    out_start: int,
    out_end: int,
    lap_windows: Mapping[int, tuple[float, float]],
) -> tuple[float, float] | None:
    """Video span covering the pit-out lap(s), where the PIT LANE stop box appears."""
    first_window = lap_windows.get(laps[out_start].lap_number)
    last_window = lap_windows.get(laps[out_end].lap_number)
    if first_window is None or last_window is None:
        return None
    return first_window[0], last_window[1]


def confirm_pit_roles(
    flagged: Sequence[TimedLap],
    lap_windows: Mapping[int, tuple[float, float]],
    pit_lane_visible: Callable[[float, float], bool],
) -> tuple[TimedLap, ...]:
    """Keep time-heuristic pit roles only when the PIT LANE HUD appears in that stop."""
    roles: list[PitRole | None] = [lap.pit_role for lap in flagged]
    index = 0
    while index < len(roles):
        if roles[index] != "out":
            index += 1
            continue
        out_start = index
        out_end = index
        while out_end + 1 < len(roles) and roles[out_end + 1] == "out":
            out_end += 1
        window = pit_stop_window(flagged, out_start, out_end, lap_windows)
        if window is None or not pit_lane_visible(window[0], window[1]):
            if out_start > 0 and roles[out_start - 1] == "in":
                roles[out_start - 1] = None
            for clear_index in range(out_start, out_end + 1):
                roles[clear_index] = None
        index = out_end + 1
    return tuple(
        TimedLap(lap_number=lap.lap_number, time_seconds=lap.time_seconds, pit_role=role)
        for lap, role in zip(flagged, roles, strict=True)
    )


def series_from_race_rows(
    label: str,
    rows: Sequence[search.RaceLapRow],
    pit_threshold_seconds: float = PIT_IN_THRESHOLD_SECONDS,
    video_path: str | Path | None = None,
    pit_lane_visible: Callable[[float, float], bool] | None = None,
) -> DriverSeries:
    raw_laps = []
    for row in rows:
        lap_number = parse_race_lap_number(row.name)
        lap_time = row.lap_time.strip()
        if lap_number is None or not lap_time:
            continue
        time_seconds = search.lap_time_milliseconds(lap_time) / MILLISECONDS_PER_SECOND
        raw_laps.append((lap_number, time_seconds))
    if not raw_laps:
        raise ValueError(f"No timed race laps found for {label}")
    flagged = flag_pit_laps(raw_laps, pit_threshold_seconds)
    if not any(lap.pit_role is not None for lap in flagged):
        return DriverSeries(label=label, laps=flagged)
    checker = pit_lane_visible
    if checker is None and video_path is not None:
        path = str(video_path)
        checker = lambda start, end, video=path: search.pit_lane_visible_in_span(video, start, end)
    if checker is not None:
        flagged = confirm_pit_roles(flagged, race_lap_windows(rows), checker)
    return DriverSeries(label=label, laps=flagged)


def format_axis_lap_time(seconds: float, _position: object = None) -> str:
    if seconds < 0:
        return ""
    tenths = int(round(seconds * TENTHS_PER_SECOND))
    minutes, remainder_tenths = divmod(tenths, TENTHS_PER_MINUTE)
    whole_seconds, tenth = divmod(remainder_tenths, TENTHS_PER_SECOND)
    if minutes:
        return f"{minutes}:{whole_seconds:02d}.{tenth}"
    return f"{whole_seconds}.{tenth}"


def default_output_path(video_paths: Sequence[str | Path]) -> Path:
    if not video_paths:
        raise ValueError("At least one video path is required.")
    first = Path(video_paths[0])
    return first.with_name(f"{first.stem}{DEFAULT_OUTPUT_SUFFIX}")


def series_label(video_path: str | Path) -> str:
    return Path(video_path).stem


def require_paths_exist(video_paths: Sequence[str | Path], output_path: str | Path) -> None:
    for video_path in video_paths:
        if not Path(video_path).is_file():
            raise ValueError(f"No video file at {video_path}")
    output_directory = Path(output_path).parent
    if not output_directory.is_dir():
        raise ValueError(f"Output directory {output_directory} does not exist")


def y_axis_break(series_list: Sequence[DriverSeries]) -> YAxisBreak | None:
    """Return race and pit y-limits when elevated pit times sit clearly above race pace.

    Pit-in laps usually stay near race pace, so they count toward the lower band.
    Only elevated pit-out spikes open the upper band.
    """
    race_times = [
        lap.time_seconds
        for series in series_list
        for lap in series.laps
        if lap.pit_role != "out"
    ]
    if not race_times:
        return None
    race_low = min(race_times)
    race_high = max(race_times)
    elevated_pit_times = [
        lap.time_seconds
        for series in series_list
        for lap in series.laps
        if lap.pit_role == "out" and lap.time_seconds >= race_high + Y_BREAK_MIN_GAP_SECONDS
    ]
    if not elevated_pit_times:
        return None
    pit_low = min(elevated_pit_times)
    pit_high = max(elevated_pit_times)
    return YAxisBreak(
        race_low=race_low - PLOT_Y_PAD_SECONDS,
        race_high=race_high + PLOT_Y_PAD_SECONDS,
        pit_low=pit_low - PIT_Y_PAD_SECONDS,
        pit_high=pit_high + PIT_Y_PAD_SECONDS,
    )


def _laps_in_y_range(laps: Sequence[TimedLap], y_low: float | None, y_high: float | None) -> list[TimedLap]:
    if y_low is None or y_high is None:
        return list(laps)
    return [lap for lap in laps if y_low <= lap.time_seconds <= y_high]


def _plot_pit_markers(
    ax,
    series: DriverSeries,
    series_colour: str,
    *,
    annotate: bool,
    y_low: float | None = None,
    y_high: float | None = None,
) -> None:
    for role, marker, annotation in (
        ("in", PIT_IN_MARKER, PIT_IN_ANNOTATION),
        ("out", PIT_OUT_MARKER, PIT_OUT_ANNOTATION),
    ):
        pit_laps = _laps_in_y_range(
            [lap for lap in series.laps if lap.pit_role == role],
            y_low,
            y_high,
        )
        if not pit_laps:
            continue
        ax.plot(
            [lap.lap_number for lap in pit_laps],
            [lap.time_seconds for lap in pit_laps],
            linestyle="None",
            marker=marker,
            markersize=PIT_MARKER_SIZE,
            color=series_colour,
            markerfacecolor="white",
            markeredgecolor=series_colour,
            markeredgewidth=PIT_MARKER_EDGE_WIDTH,
            zorder=PIT_MARKER_ZORDER,
        )
        if annotate:
            for lap in pit_laps:
                ax.annotate(
                    annotation,
                    xy=(lap.lap_number, lap.time_seconds),
                    xytext=(0, PIT_ANNOTATION_OFFSET_PT),
                    textcoords="offset points",
                    ha="center",
                    va="bottom",
                    fontsize=PIT_ANNOTATION_FONT_SIZE,
                    color=series_colour,
                )


def _plot_driver_series(
    ax,
    series: DriverSeries,
    *,
    with_label: bool,
    annotate_pits: bool,
    colour: str | None = None,
    y_low: float | None = None,
    y_high: float | None = None,
) -> str:
    lap_numbers = [lap.lap_number for lap in series.laps]
    times = [lap.time_seconds for lap in series.laps]
    label = series.label if with_label else None
    plot_kwargs = {"marker": "o", "markersize": LAP_MARKER_SIZE, "label": label}
    if colour is not None:
        plot_kwargs["color"] = colour
    line = ax.plot(lap_numbers, times, **plot_kwargs)[0]
    series_colour = line.get_color()
    if annotate_pits:
        _plot_pit_markers(
            ax,
            series,
            series_colour,
            annotate=True,
            y_low=y_low,
            y_high=y_high,
        )
    return series_colour


def _style_lap_axis(ax, *, show_xlabel: bool) -> None:
    ax.xaxis.set_major_locator(MaxNLocator(integer=True))
    ax.yaxis.set_major_formatter(FuncFormatter(format_axis_lap_time))
    ax.grid(True, linestyle=":", alpha=GRID_ALPHA)
    if show_xlabel:
        ax.set_xlabel("Lap")
    else:
        ax.tick_params(labelbottom=False)


def _apply_lap_xlim(ax, series_list: Sequence[DriverSeries]) -> None:
    max_lap = max(lap.lap_number for series in series_list for lap in series.laps)
    ax.set_xlim(0, max_lap)
    ticks = [int(tick) for tick in ax.get_xticks() if 0 <= tick <= max_lap]
    if not ticks or ticks[-1] != max_lap:
        ticks.append(max_lap)
    ax.set_xticks(ticks)


def _add_pit_legend(ax, has_pit_in: bool, has_pit_out: bool) -> None:
    handles, labels = ax.get_legend_handles_labels()
    if has_pit_in:
        handles.append(
            Line2D(
                [],
                [],
                linestyle="None",
                marker=PIT_IN_MARKER,
                markersize=PIT_MARKER_SIZE,
                markerfacecolor="white",
                markeredgecolor=PIT_LEGEND_COLOUR,
                markeredgewidth=PIT_MARKER_EDGE_WIDTH,
                label=PIT_IN_LEGEND_LABEL,
            )
        )
        labels.append(PIT_IN_LEGEND_LABEL)
    if has_pit_out:
        handles.append(
            Line2D(
                [],
                [],
                linestyle="None",
                marker=PIT_OUT_MARKER,
                markersize=PIT_MARKER_SIZE,
                markerfacecolor="white",
                markeredgecolor=PIT_LEGEND_COLOUR,
                markeredgewidth=PIT_MARKER_EDGE_WIDTH,
                label=PIT_OUT_LEGEND_LABEL,
            )
        )
        labels.append(PIT_OUT_LEGEND_LABEL)
    ax.legend(handles=handles, labels=labels)


def _draw_axis_break_marks(ax_top, ax_bottom) -> None:
    kwargs = dict(transform=ax_top.transAxes, color="k", clip_on=False, linewidth=0.8)
    ax_top.plot((-AXIS_BREAK_DIAGONAL_SIZE, AXIS_BREAK_DIAGONAL_SIZE), (-AXIS_BREAK_DIAGONAL_SIZE, AXIS_BREAK_DIAGONAL_SIZE), **kwargs)
    ax_top.plot(
        (1 - AXIS_BREAK_DIAGONAL_SIZE, 1 + AXIS_BREAK_DIAGONAL_SIZE),
        (-AXIS_BREAK_DIAGONAL_SIZE, AXIS_BREAK_DIAGONAL_SIZE),
        **kwargs,
    )
    kwargs = dict(transform=ax_bottom.transAxes, color="k", clip_on=False, linewidth=0.8)
    ax_bottom.plot((-AXIS_BREAK_DIAGONAL_SIZE, AXIS_BREAK_DIAGONAL_SIZE), (1 - AXIS_BREAK_DIAGONAL_SIZE, 1 + AXIS_BREAK_DIAGONAL_SIZE), **kwargs)
    ax_bottom.plot(
        (1 - AXIS_BREAK_DIAGONAL_SIZE, 1 + AXIS_BREAK_DIAGONAL_SIZE),
        (1 - AXIS_BREAK_DIAGONAL_SIZE, 1 + AXIS_BREAK_DIAGONAL_SIZE),
        **kwargs,
    )


def build_lap_time_figure(series_list: Sequence[DriverSeries]) -> Figure:
    if not series_list:
        raise ValueError("At least one DriverSeries is required to build a plot.")
    figure = Figure(figsize=(PLOT_WIDTH_INCHES, PLOT_HEIGHT_INCHES), dpi=PLOT_DPI)
    axis_break = y_axis_break(series_list)

    has_pit_in = any(lap.pit_role == "in" for series in series_list for lap in series.laps)
    has_pit_out = any(lap.pit_role == "out" for series in series_list for lap in series.laps)
    if axis_break is None:
        ax = figure.add_subplot(1, 1, 1)
        for series in series_list:
            _plot_driver_series(ax, series, with_label=True, annotate_pits=True)
        ax.set_title(PLOT_TITLE)
        ax.set_ylabel("Lap time")
        _style_lap_axis(ax, show_xlabel=True)
        ax.margins(y=PLOT_Y_MARGIN)
        _add_pit_legend(ax, has_pit_in, has_pit_out)
        _apply_lap_xlim(ax, series_list)
        figure.tight_layout()
        return figure

    grid = gridspec.GridSpec(2, 1, height_ratios=BROKEN_AXIS_HEIGHT_RATIOS, hspace=BROKEN_AXIS_HSPACE)
    ax_top = figure.add_subplot(grid[0])
    ax_bottom = figure.add_subplot(grid[1], sharex=ax_top)
    for series in series_list:
        colour = _plot_driver_series(
            ax_bottom,
            series,
            with_label=True,
            annotate_pits=True,
            y_low=axis_break.race_low,
            y_high=axis_break.race_high,
        )
        _plot_driver_series(
            ax_top,
            series,
            with_label=False,
            annotate_pits=True,
            colour=colour,
            y_low=axis_break.pit_low,
            y_high=axis_break.pit_high,
        )

    ax_top.set_ylim(axis_break.pit_low, axis_break.pit_high)
    ax_bottom.set_ylim(axis_break.race_low, axis_break.race_high)
    figure.suptitle(PLOT_TITLE)
    figure.supylabel("Lap time")
    _style_lap_axis(ax_top, show_xlabel=False)
    _style_lap_axis(ax_bottom, show_xlabel=True)
    ax_top.spines["bottom"].set_visible(False)
    ax_bottom.spines["top"].set_visible(False)
    ax_top.tick_params(bottom=False)
    ax_bottom.xaxis.tick_bottom()
    _draw_axis_break_marks(ax_top, ax_bottom)
    _add_pit_legend(ax_bottom, has_pit_in, has_pit_out)
    _apply_lap_xlim(ax_bottom, series_list)
    figure.subplots_adjust(hspace=BROKEN_AXIS_HSPACE, top=0.9, left=0.1)
    return figure


def write_lap_time_plot(series_list: Sequence[DriverSeries], output_path: str | Path) -> Path:
    target = Path(output_path)
    figure = build_lap_time_figure(series_list)
    figure.savefig(target, dpi=PLOT_DPI)
    return target


def run(
    video_paths: Sequence[str | Path],
    output_path: str | Path | None = None,
    pit_threshold_seconds: float = PIT_IN_THRESHOLD_SECONDS,
    index_race: Callable[[str], list[search.RaceLapRow]] = search.index_race_laps,
    pit_lane_visible: Callable[[float, float], bool] | None = None,
) -> Path:
    if not video_paths:
        raise ValueError("At least one video path is required.")
    if pit_threshold_seconds <= 0:
        raise ValueError(f"pit_threshold_seconds must be positive, got {pit_threshold_seconds}")
    target = Path(output_path) if output_path is not None else default_output_path(video_paths)
    require_paths_exist(video_paths, target)
    series_list = []
    for video_path in video_paths:
        try:
            rows = index_race(str(video_path))
            series = series_from_race_rows(
                series_label(video_path),
                rows,
                pit_threshold_seconds,
                video_path=None if pit_lane_visible is not None else video_path,
                pit_lane_visible=pit_lane_visible,
            )
        except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
            raise ValueError(search.failure_message(error, str(video_path))) from error
        series_list.append(series)
    return write_lap_time_plot(series_list, target)


def main():
    parser = argparse.ArgumentParser(
        description="Plot race lap times from one or more F1 race recordings.",
    )
    parser.add_argument(
        "video_paths",
        nargs="+",
        help="One or more race recording paths.",
    )
    parser.add_argument(
        "-o",
        "--output",
        default=None,
        help="Output PNG path (default: <first_input_stem>_lap_times.png next to the first input).",
    )
    parser.add_argument(
        "--pit-threshold",
        type=float,
        default=PIT_IN_THRESHOLD_SECONDS,
        help="Seconds slower than median lap time to mark a pit stop (default: %(default)s).",
    )
    args = parser.parse_args()
    try:
        saved_path = run(
            args.video_paths,
            output_path=args.output,
            pit_threshold_seconds=args.pit_threshold,
        )
    except (OSError, ValueError, RuntimeError) as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1) from error
    print(f"Wrote lap-time plot to {saved_path}")


if __name__ == "__main__":
    main()
