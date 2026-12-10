import argparse
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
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
PENALTY_SAMPLE_FRACTIONS = (0.4, 0.7)
PENALTY_ANNOTATION_OFFSET_PT = (-6, 5)
PENALTY_ANNOTATION_FONT_SIZE = 8
GAP_LINE_COLOUR = "#6a3d9a"
GAP_LINE_WIDTH = 1.4
GAP_ZERO_ALPHA = 0.35
GAP_AXIS_LABEL = "Time gap"
GAP_RIGHT_MARGIN = 0.88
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
    time_without_penalty: float | None = None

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


def agreed_penalty(reads: Sequence[int | None]) -> int | None:
    confident = [value for value in reads if value is not None]
    if not confident:
        return None
    if any(value != confident[0] for value in confident):
        return None
    return confident[0]


def outstanding_penalties(
    lap_windows: Mapping[int, tuple[float, float]],
    read_penalty: Callable[[float], int | None],
) -> dict[int, int | None]:
    samples: list[tuple[int, float]] = []
    for lap_number, (start, end) in lap_windows.items():
        if end <= start:
            continue
        span = end - start
        for fraction in PENALTY_SAMPLE_FRACTIONS:
            samples.append((lap_number, start + (fraction * span)))
    if not samples:
        return {}
    jobs = [lambda time_seconds=time_seconds: read_penalty(time_seconds) for _lap_number, time_seconds in samples]
    values = search.map_refinements(jobs, None, "Reading penalties")
    grouped: dict[int, list[int | None]] = {}
    for (lap_number, _time_seconds), value in zip(samples, values, strict=True):
        grouped.setdefault(lap_number, []).append(value)
    return {lap_number: agreed_penalty(reads) for lap_number, reads in grouped.items()}


def lap_receiving_penalty(laps: Sequence[TimedLap], earlier_number: int, later_number: int) -> int:
    """Put a cleared penalty on the pit-out lap in the span, or on the lap where it cleared."""
    span = [lap for lap in laps if earlier_number < lap.lap_number <= later_number]
    pit_outs = [lap for lap in span if lap.pit_role == "out"]
    if pit_outs:
        return pit_outs[0].lap_number
    if not span:
        return later_number
    return span[-1].lap_number


def penalties_included_in_laps(
    laps: Sequence[TimedLap],
    readings: Mapping[int, int | None],
) -> dict[int, int]:
    """Map a lap to the tower penalty, in seconds, included in its stored time.

    A penalty still on the player's row at the end is included in the final lap.
    One that disappears is included in the pit-out lap of that span when the stop
    is marked, otherwise in the lap where the badge is gone.
    """
    applied: dict[int, int] = {}
    outstanding = None
    seen_lap = None
    for lap in laps:
        reading = readings.get(lap.lap_number)
        if reading is None:
            continue
        if outstanding is not None and seen_lap is not None and reading < outstanding:
            target = lap_receiving_penalty(laps, seen_lap, lap.lap_number)
            applied[target] = applied.get(target, 0) + (outstanding - reading)
        outstanding = reading
        seen_lap = lap.lap_number
    if outstanding and laps:
        last_lap = laps[-1].lap_number
        applied[last_lap] = applied.get(last_lap, 0) + outstanding
    return applied


def _pace_seconds(laps: Sequence[TimedLap], skip_number: int) -> float | None:
    times = [
        lap.time_seconds
        for lap in laps
        if lap.lap_number != skip_number and lap.pit_role != "out"
    ]
    if not times:
        return None
    return statistics.median(times)


def with_penalty_times(laps: Sequence[TimedLap], applied: Mapping[int, int]) -> tuple[TimedLap, ...]:
    """Keep the penalized time and record the same lap before the penalty.

    The stored time is the one that already includes the penalty when removing
    it lands nearer race pace. Otherwise the stored time is the raw lap and the
    penalty is added for the second point.
    """
    updated = []
    for lap in laps:
        penalty = applied.get(lap.lap_number, 0)
        if penalty <= 0 or penalty >= lap.time_seconds:
            updated.append(lap)
            continue
        before = lap.time_seconds - penalty
        typical = _pace_seconds(laps, lap.lap_number)
        stored_includes_penalty = typical is None or abs(before - typical) <= abs(lap.time_seconds - typical)
        if stored_includes_penalty:
            updated.append(replace(lap, time_without_penalty=before))
            continue
        updated.append(replace(lap, time_seconds=lap.time_seconds + penalty, time_without_penalty=lap.time_seconds))
    return tuple(updated)


def attach_penalties(
    laps: Sequence[TimedLap],
    lap_windows: Mapping[int, tuple[float, float]],
    read_penalty: Callable[[float], int | None],
) -> tuple[TimedLap, ...]:
    readings = outstanding_penalties(lap_windows, read_penalty)
    applied = penalties_included_in_laps(laps, readings)
    if not applied:
        return tuple(laps)
    return with_penalty_times(laps, applied)


def series_from_race_rows(
    label: str,
    rows: Sequence[search.RaceLapRow],
    pit_threshold_seconds: float = PIT_IN_THRESHOLD_SECONDS,
    video_path: str | Path | None = None,
    pit_lane_visible: Callable[[float, float], bool] | None = None,
    player_penalty_at: Callable[[float], int | None] | None = None,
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
    windows = race_lap_windows(rows)
    if any(lap.pit_role is not None for lap in flagged):
        checker = pit_lane_visible
        if checker is None and video_path is not None:
            path = str(video_path)
            checker = lambda start, end, video=path: search.pit_lane_visible_in_span(video, start, end)
        if checker is not None:
            flagged = confirm_pit_roles(flagged, windows, checker)
    if player_penalty_at is not None:
        flagged = attach_penalties(flagged, windows, player_penalty_at)
    return DriverSeries(label=label, laps=flagged)


def _race_time_through(laps: Sequence[TimedLap], lap_number: int, *, include_penalty: bool) -> float | None:
    total = 0.0
    found = False
    for lap in laps:
        if lap.lap_number > lap_number:
            break
        if lap.lap_number == lap_number:
            found = True
            if not include_penalty and lap.time_without_penalty is not None:
                total += lap.time_without_penalty
                continue
        total += lap.time_seconds
    if not found:
        return None
    return total


def race_time_gap(reference: DriverSeries, other: DriverSeries) -> tuple[tuple[int, float], ...]:
    """Return the race-time gap after each lap both drivers have completed.

    The value is ``other`` minus ``reference``, in seconds. Positive means
    ``other`` is behind. A penalized lap contributes the gap before that
    penalty, then the gap after it.
    """
    reference_numbers = {lap.lap_number for lap in reference.laps}
    other_numbers = {lap.lap_number for lap in other.laps}
    penalized = {
        lap.lap_number
        for series in (reference, other)
        for lap in series.laps
        if lap.time_without_penalty is not None
    }
    points = []
    for lap_number in sorted(reference_numbers & other_numbers):
        phases = (False, True) if lap_number in penalized else (True,)
        for include_penalty in phases:
            reference_time = _race_time_through(reference.laps, lap_number, include_penalty=include_penalty)
            other_time = _race_time_through(other.laps, lap_number, include_penalty=include_penalty)
            if reference_time is None or other_time is None:
                continue
            points.append((lap_number, other_time - reference_time))
    return tuple(points)


def format_time_gap(seconds: float, _position: object = None) -> str:
    tenths = int(round(seconds * TENTHS_PER_SECOND))
    if tenths == 0:
        return "0.0"
    sign = "-" if tenths < 0 else "+"
    whole_seconds, tenth = divmod(abs(tenths), TENTHS_PER_SECOND)
    return f"{sign}{whole_seconds}.{tenth}"


def gap_legend_label(reference: DriverSeries, other: DriverSeries) -> str:
    return f"{other.label} - {reference.label}"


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
    return _expand_break_for_penalties(
        YAxisBreak(
            race_low=race_low - PLOT_Y_PAD_SECONDS,
            race_high=race_high + PLOT_Y_PAD_SECONDS,
            pit_low=pit_low - PIT_Y_PAD_SECONDS,
            pit_high=pit_high + PIT_Y_PAD_SECONDS,
        ),
        series_list,
    )


def _expand_break_for_penalties(axis_break: YAxisBreak, series_list: Sequence[DriverSeries]) -> YAxisBreak | None:
    """Stretch a broken axis so a before-penalty time is not left in the gap."""
    race_low, race_high, pit_low, pit_high = axis_break
    for series in series_list:
        for lap in series.laps:
            extra = lap.time_without_penalty
            if extra is None:
                continue
            if race_low <= extra <= race_high or pit_low <= extra <= pit_high:
                continue
            if extra < race_low:
                race_low = extra - PLOT_Y_PAD_SECONDS
            elif extra > pit_high:
                pit_high = extra + PIT_Y_PAD_SECONDS
            elif extra - race_high <= pit_low - extra:
                race_high = extra + PLOT_Y_PAD_SECONDS
            else:
                pit_low = extra - PIT_Y_PAD_SECONDS
    if race_high >= pit_low:
        return None
    return YAxisBreak(race_low, race_high, pit_low, pit_high)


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


def _in_y_range(value: float, y_low: float | None, y_high: float | None) -> bool:
    if y_low is None or y_high is None:
        return True
    return y_low <= value <= y_high


def _series_line_points(series: DriverSeries) -> tuple[list[int], list[float]]:
    """Lap numbers and times, with the pre-penalty time inserted before the penalized one."""
    lap_numbers = []
    times = []
    for lap in series.laps:
        if lap.time_without_penalty is not None:
            lap_numbers.append(lap.lap_number)
            times.append(lap.time_without_penalty)
        lap_numbers.append(lap.lap_number)
        times.append(lap.time_seconds)
    return lap_numbers, times


def _plot_penalty_annotations(
    ax,
    series: DriverSeries,
    series_colour: str,
    *,
    y_low: float | None = None,
    y_high: float | None = None,
) -> None:
    for lap in series.laps:
        if lap.time_without_penalty is None:
            continue
        if not _in_y_range(lap.time_seconds, y_low, y_high):
            continue
        seconds = int(round(abs(lap.time_seconds - lap.time_without_penalty)))
        ax.annotate(
            f"+{seconds}s",
            xy=(lap.lap_number, lap.time_seconds),
            xytext=PENALTY_ANNOTATION_OFFSET_PT,
            textcoords="offset points",
            ha="right",
            va="bottom",
            fontsize=PENALTY_ANNOTATION_FONT_SIZE,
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
    lap_numbers, times = _series_line_points(series)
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
        _plot_penalty_annotations(ax, series, series_colour, y_low=y_low, y_high=y_high)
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


def _add_pit_legend(ax, has_pit_in: bool, has_pit_out: bool, gap_line=None, legend_ax=None) -> None:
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
    if gap_line is not None:
        handles.append(gap_line)
        labels.append(gap_line.get_label())
    # The broken chart's upper panel is empty beside the pit spikes, so the
    # legend sits there instead of on top of the race-pace and gap lines.
    (legend_ax or ax).legend(handles=handles, labels=labels, loc="upper left")


def _plot_race_gap(ax, series_list: Sequence[DriverSeries]):
    """Plot the race-time gap on a right-hand axis. Returns the gap line, or None."""
    if len(series_list) != 2:
        return None
    reference, other = series_list
    points = race_time_gap(reference, other)
    if len(points) < 2:
        return None
    gap_ax = ax.twinx()
    gap_line = gap_ax.plot(
        [lap_number for lap_number, _gap in points],
        [gap for _lap_number, gap in points],
        color=GAP_LINE_COLOUR,
        linestyle="--",
        linewidth=GAP_LINE_WIDTH,
        label=gap_legend_label(reference, other),
        zorder=1,
    )[0]
    gap_ax.axhline(0.0, color=GAP_LINE_COLOUR, linewidth=0.6, alpha=GAP_ZERO_ALPHA, zorder=0)
    gap_ax.set_ylabel(GAP_AXIS_LABEL)
    gap_ax.yaxis.set_major_formatter(FuncFormatter(format_time_gap))
    gap_ax.tick_params(axis="y", colors=GAP_LINE_COLOUR)
    gap_ax.tick_params(axis="x", labelbottom=False, bottom=False)
    gap_ax.yaxis.label.set_color(GAP_LINE_COLOUR)
    gap_ax.spines["right"].set_color(GAP_LINE_COLOUR)
    for edge in ("left", "top", "bottom"):
        gap_ax.spines[edge].set_visible(False)
    return gap_line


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
        gap_line = _plot_race_gap(ax, series_list)
        _add_pit_legend(ax, has_pit_in, has_pit_out, gap_line)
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
    gap_line = _plot_race_gap(ax_bottom, series_list)
    _add_pit_legend(ax_bottom, has_pit_in, has_pit_out, gap_line, legend_ax=ax_top)
    _apply_lap_xlim(ax_bottom, series_list)
    adjust = {"hspace": BROKEN_AXIS_HSPACE, "top": 0.9, "left": 0.1}
    if gap_line is not None:
        adjust["right"] = GAP_RIGHT_MARGIN
    figure.subplots_adjust(**adjust)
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
            use_video = pit_lane_visible is None
            series = series_from_race_rows(
                series_label(video_path),
                rows,
                pit_threshold_seconds,
                video_path=None if not use_video else video_path,
                pit_lane_visible=pit_lane_visible,
                player_penalty_at=search.player_penalty_reader(str(video_path)) if use_video else None,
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
