import argparse
import concurrent.futures
import queue
import re
import shutil
import statistics
import subprocess
import sys
import threading
import time
from typing import NamedTuple
import tkinter as tk
from tkinter import messagebox, Label, filedialog
import cv2
from PIL import Image, ImageTk
import os
import numpy as np

REFERENCE_FRAME_WIDTH = 1920
REFERENCE_FRAME_HEIGHT = 1080
LAP_CROP_X = 164
LAP_CROP_Y = 128
LAP_CROP_WIDTH = 80
LAP_CROP_HEIGHT = 28
LAP_LETTER_X = 1
LAP_LETTER_Y = 0
LAP_LETTER_WIDTH = 52
LAP_LETTER_HEIGHT = 28
LAP_DIGIT_X = 52
LAP_DIGIT_Y = 0
LAP_DIGIT_WIDTH = 24
LAP_DIGIT_HEIGHT = 28
LAP_INK_GRAY_THRESHOLD = 150
LAP_LETTER_INK_MIN = 80
LAP_LETTER_INK_MAX = 160
LAP_DARK_GRAY_THRESHOLD = 45
LAP_DARK_FRACTION_MIN = 0.70
LAP_DIGIT_TEMPLATE_WIDTH = 8
LAP_DIGIT_TEMPLATE_HEIGHT = 12
LAP_DIGIT_BIT_THRESHOLD = 0.3
LAP_DIGIT_MATCH_MAX_DISTANCE = 4
LAP_DIGIT_HOLD_FRAMES = 5
LAP_DIGIT_MAX_GAP_SECONDS = 20.0
LAP_REFINE_WORKERS = 4
LAP_PTS_ORIGIN_TOLERANCE_SECONDS = 0.1
INDEX_PROGRESS_STRIDE = 50
LAP_INDEX_POLL_MS = 100
LAP_TIME_MATCH_EPSILON_SECONDS = 0.0001
WINDOW_CONTROL_HEIGHT = 176
WINDOW_MARGIN_LEFT = 40
WINDOW_MARGIN_TOP = 48
WINDOW_MARGIN_BOTTOM = 64
WINDOW_CASCADE_STEP = 32
WINDOW_CASCADE_SLOTS = 6
TIMER_CROP_X = 1740
TIMER_CROP_Y = 80
TIMER_CROP_WIDTH = 120
TIMER_CROP_HEIGHT = 18
TIMER_INK_THRESHOLD = 170
TIMER_GLYPH_INK_MIN = 100
TIMER_GLYPH_INK_MAX = 400
TIMER_GLYPH_HEIGHT_MIN = 10
TIMER_GLYPH_HEIGHT_MAX = 14
TIMER_DASH_INK_MIN = 20
TIMER_DASH_INK_MAX = 80
TIMER_DASH_HEIGHT_MAX = 8
TIMER_LONG_LEFT_MAX = 16
TIMER_SHORT_LEFT_MIN = 40
TIMER_REVEAL_SECONDS = 20.0
TIMER_CHROME_COLUMN_FRACTION = 0.75
TIMER_SECONDARY_LINE_INK_MIN = 20
OVERLAY_TIME_CROP_X = 1680
OVERLAY_TIME_CROP_Y = 70
OVERLAY_TIME_CROP_WIDTH = 220
OVERLAY_TIME_CROP_HEIGHT = 40
OVERLAY_TIME_THRESHOLD = 180
OVERLAY_TIME_SCALE = 4
OVERLAY_TIME_LOOKBACK_SECONDS = 0.25
OVERLAY_TIME_LOOKAHEAD_SECONDS = 0.05
OVERLAY_TIME_TOLERANCE_MS = 80
OVERLAY_TIME_HOLD_MAX_MS = 10_000
OVERLAY_TIME_OCR_LIMIT = 6
OVERLAY_TIME_INK_MIN = 150
OVERLAY_TIME_PATTERN = re.compile(r"^(\d):(\d{2})\.(\d{3})\d?$")
OVERLAY_TIME_PAUSE_LOOKBACK_SECONDS = 15.0
OVERLAY_TIME_PAUSE_OCR_LIMIT = 24
OVERLAY_PAUSE_LOOKBACK_SECONDS = 8.0
OVERLAY_PAUSE_SAD_MAX = 40
OVERLAY_PAUSE_HARVEST_FRAMES = 80
OVERLAY_PAUSE_TICK_EARLY = 0.75
OVERLAY_PAUSE_TICK_LATE = 1.35
OVERLAY_DIGIT_CHROMA_MAX = 50
OVERLAY_DIGIT_COLUMN_MIN = 2
OVERLAY_DIGIT_PANEL_GAP = 16
OVERLAY_DIGIT_GLYPH_GAP = 3
OVERLAY_DIGIT_MIN_WIDTH = 4
OVERLAY_DIGIT_MAX_WIDTH = 16
OVERLAY_DIGIT_MIN_HEIGHT = 6
OVERLAY_DIGIT_NORM_WIDTH = 10
OVERLAY_DIGIT_NORM_HEIGHT = 14
OVERLAY_DIGIT_MATCH_MAX = 40
OVERLAY_DIGIT_MATCH_MARGIN = 15
OVERLAY_CLOCK_DIGITS = 6
PIT_LANE_CROP_X = 820
PIT_LANE_CROP_Y = 70
PIT_LANE_CROP_WIDTH = 280
PIT_LANE_CROP_HEIGHT = 130
PIT_LANE_THRESHOLD = 120
PIT_LANE_SCALE = 3
PIT_LANE_SAMPLE_STEP_SECONDS = 2.0
PIT_LANE_LABEL = "PITLANE"
PIT_LANE_OCR_WHITELIST = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789. "
TOWER_PENALTY_CROP_X = 400
TOWER_PENALTY_CROP_Y = 140
TOWER_PENALTY_CROP_WIDTH = 280
TOWER_PENALTY_CROP_HEIGHT = 300
TOWER_INTERVAL_WIDTH = 100
TOWER_PENALTY_INK = 150
TOWER_ROW_SPLIT_PX = 14
TOWER_ICON_MIN_HEIGHT = 18
TOWER_DIGIT_MIN_HEIGHT = 9
TOWER_DASH_MAX_HEIGHT = 4
TOWER_DASH_MIN_COUNT = 5
TOWER_FLAG_MIN_WIDTH = 26
TOWER_FLAG_MAX_WIDTH = 55
TOWER_FLAG_MIN_HEIGHT = 14
TOWER_FLAG_MAX_HEIGHT = 32
TOWER_FLAG_BRIGHT = 200
TOWER_FLAG_DARK = 45
TOWER_FLAG_BRIGHT_MIN = 0.28
TOWER_FLAG_DARK_MIN = 0.35
TOWER_FLAG_ROW_SLOP_PX = 18
TOWER_PENALTY_TEXT_WIDTH = 72
TOWER_PENALTY_TEXT_PAD_PX = 6
TOWER_PENALTY_OCR_SCALE = 5
PENALTY_SECONDS_PATTERN = re.compile(r"^(\d{1,2})s$", re.IGNORECASE)
RACE_PAUSE_EXCESS_MS = 8_000
RACE_PAUSE_PAIR_TOLERANCE_MS = 5_000
RACE_PAUSE_MAX_FASTER_MS = 3_000
OVERLAY_TENS_REPAIR_DIGITS = ("4", "5")
OVERLAY_TENS_REPAIR_TARGET = "3"

LAP_DIGIT_TEMPLATE_ROWS = {
    0: (
        "........",
        "........",
        "..####..",
        ".######.",
        ".##..##.",
        ".######.",
        ".###.##.",
        ".##..##.",
        ".######.",
        "..####..",
        "........",
        "........",
    ),
    1: (
        "........",
        "........",
        "..##....",
        "...##...",
        "...##...",
        "...##...",
        "...##...",
        "...##...",
        "...##...",
        "..####..",
        "........",
        "........",
    ),
    2: (
        "........",
        "........",
        "..####..",
        "..#####.",
        "....###.",
        "...###..",
        "..###...",
        ".###....",
        ".#####..",
        "..####..",
        "........",
        "........",
    ),
    3: (
        "........",
        "........",
        "..####..",
        "..####..",
        "....##..",
        "..####..",
        "..####..",
        "....##..",
        "..####..",
        "..###...",
        "........",
        "........",
    ),
    4: (
        "........",
        "........",
        "...###..",
        "...###..",
        "..####..",
        "..#.##..",
        ".##.##..",
        ".######.",
        ".######.",
        ".....#..",
        "........",
        "........",
    ),
    5: (
        "........",
        "........",
        "..####..",
        ".#####..",
        ".##.....",
        ".#####..",
        "..####..",
        "....##..",
        "..####..",
        "..###...",
        "........",
        "........",
    ),
}

RACE_COUNTER_X = 100
RACE_COUNTER_Y = 128
RACE_COUNTER_WIDTH = 220
RACE_COUNTER_HEIGHT = 28
RACE_INK_THRESHOLD = 170
RACE_COMPONENT_MIN_AREA = 8
RACE_DIGIT_MIN_HEIGHT = 16
RACE_DIGIT_MIN_WIDTH = 8
RACE_DIGIT_MAX_WIDTH = 20
RACE_DIGIT_CANVAS_HEIGHT = 18
RACE_DIGIT_CANVAS_WIDTH = 20
RACE_DIGIT_MATCH_MAX_DISTANCE = 44
RACE_DIGIT_MATCH_MARGIN = 8
RACE_DIGIT_GAP_MAX = 14
RACE_SLASH_ZONE_WIDTH = 12
RACE_SLASH_INK_MIN = 6
RACE_SLASH_INK_MAX = 30
RACE_TOTAL_LOOKAHEAD = 48
RACE_TOTAL_INK_MIN = 20
RACE_LAP_NUMBER_MAX = 99
RACE_FORMATION_INK_MIN = 250
RACE_FORMATION_INK_MAX = 550
RACE_FORMATION_MIN_WIDTH = 150
RACE_FORMATION_MIN_HEIGHT = 10
RACE_FORMATION_MAX_HEIGHT = 16
RACE_MIN_LAP_READS = 8
RACE_REFINE_TAIL_SECONDS = 0.25
RACE_LIGHTS_LOOKAHEAD_SECONDS = 20.0
RED_LIGHT_LOOKBACK_SECONDS = 4.0
RED_LIGHT_AFTER_SECONDS = 1.0
RED_SCORE_CLOSENESS_WEIGHT = 0.4
RED_SCORE_DOMINANCE_WEIGHT = 0.6
RED_NEARBY_PENALTY_WEIGHT = 0.35
RED_NEARBY_PENALTY_RADIUS_PX = 10
RED_DROP_RATIO = 0.70
RED_DROP_ABSOLUTE = 0.07
RED_DROP_HOLD_FRAMES = 2
RACE_FORMATION_KIND = "formation"
RACE_LAP_KIND = "lap"
RACE_COOLDOWN_KIND = "cool down"
RACE_FINISH_GONE_SECONDS = 10.0
RACE_FINISH_HOLD_MIN_EXCESS_MS = 3_000
RACE_FINISH_REFINE_LOOKBACK_SECONDS = 25.0
OVERLAY_FINISH_PADDING_SECONDS = 0.5
RUNNING_LAP_CLOCK_STATES = frozenset({"long", "short", "mid"})

RACE_DIGIT_TEMPLATE_ROWS = {
    0: (
        ".....#########......",
        "...#############....",
        "..##############....",
        "..#####.....#####...",
        "..####.......####...",
        ".#####.......#####..",
        ".####.......######..",
        ".####....#########..",
        ".####...##########..",
        ".##########...####..",
        ".#########....####..",
        ".######.......####..",
        ".#####........####..",
        "..####.......####...",
        "..#####.....#####...",
        "...#############....",
        "....############....",
        ".....#########......",
    ),
    1: (
        "....#######.........",
        "....########........",
        "....########........",
        "........####........",
        "........####........",
        "........####........",
        "........####........",
        "........####........",
        "........####........",
        "........####........",
        "........####........",
        "........####........",
        "........####........",
        "........####........",
        "........#####.......",
        "....############....",
        "....############....",
        "....############....",
    ),
    2: (
        "....###########.....",
        "....#############...",
        "....#############...",
        ".............####...",
        ".............####...",
        ".............####...",
        "............#####...",
        "..........######....",
        "........#######.....",
        "......#######.......",
        ".....######.........",
        "....#####...........",
        "....####............",
        "...#####............",
        "...#####............",
        "...##############...",
        "...##############...",
        "...##############...",
    ),
    3: (
        "...###########......",
        "...############.....",
        "...#############....",
        "............####....",
        "............####....",
        "............####....",
        "............####....",
        "....############....",
        "....###########.....",
        "....###########.....",
        "...........#####....",
        "............####....",
        "............####....",
        "............####....",
        "...........#####....",
        "...#############....",
        "...############.....",
        "...#########........",
    ),
    4: (
        ".........#####......",
        "........#######.....",
        ".......########.....",
        "......##########....",
        ".....#####..####....",
        "....#####...####....",
        "....####....####....",
        "...####.....####....",
        "..#####.....####....",
        ".#####......####....",
        ".####.......####....",
        ".####.......####....",
        ".#################..",
        ".#################..",
        "..################..",
        "............####....",
        "............####....",
        "............####....",
    ),
    5: (
        "...##############...",
        "...##############...",
        "...##############...",
        "...####.............",
        "...####.............",
        "...####.............",
        "...####.............",
        "...############.....",
        "...#############....",
        "....############....",
        "............#####...",
        ".............####...",
        ".............####...",
        "............#####...",
        "...........######...",
        "...#############....",
        "...############.....",
        "...##########.......",
    ),
    6: (
        "......##########....",
        "....############....",
        "...#############....",
        "...####.............",
        "..####..............",
        "..####..............",
        "..####..............",
        "..#############.....",
        "..##############....",
        "..###############...",
        "..####.......####...",
        "..####.......####...",
        "..####.......####...",
        "..####.......####...",
        "..#####.....#####...",
        "...#############....",
        "....############....",
        "......########......",
    ),
    7: (
        "...#############....",
        "...#############....",
        "...##############...",
        "............####....",
        "............####....",
        "...........#####....",
        "...........####.....",
        "..........#####.....",
        "..........####......",
        ".........#####......",
        ".........####.......",
        "........####........",
        "........####........",
        ".......####.........",
        "......#####.........",
        "......####..........",
        ".....#####..........",
        ".....####...........",
    ),
    8: (
        "....##########......",
        "...#############....",
        "..##############....",
        "..####......####....",
        "..####.......###....",
        "..####.......###....",
        "..####......####....",
        "...#############....",
        "....###########.....",
        "....###########.....",
        "..#####.....####....",
        "..####.......####...",
        "..####.......####...",
        "..####.......####...",
        "..####.......####...",
        "..###############...",
        "...#############....",
        "....##########......",
    ),
    9: (
        ".....#########......",
        "....############....",
        "...##############...",
        "...####......####...",
        "..#####......####...",
        "..####.......####...",
        "..#####......####...",
        "..#####......####...",
        "...##############...",
        "....#############...",
        ".....############...",
        ".............####...",
        ".............####...",
        ".............####...",
        "............#####...",
        "...#############....",
        "...############.....",
        "...###########......",
    ),
}

SHOWINFO_PTS_PATTERN = re.compile(r"pts_time:(-?[0-9]*\.?[0-9]+)")


def window_origin(window_width, window_height, screen_width, screen_height, slot=0):
    """Return a top-left corner that keeps the window on screen."""
    step = (slot % WINDOW_CASCADE_SLOTS) * WINDOW_CASCADE_STEP
    x = WINDOW_MARGIN_LEFT + step
    y = WINDOW_MARGIN_TOP + step
    max_x = max(0, screen_width - window_width)
    max_y = max(0, screen_height - WINDOW_MARGIN_BOTTOM - window_height)
    return min(max(x, 0), max_x), min(max(y, 0), max_y)


def next_lap_start(starts, current_seconds, half_frame):
    threshold = current_seconds + half_frame
    for start in starts:
        if start > threshold:
            return start
    return None


def previous_lap_start(starts, current_seconds, half_frame):
    threshold = current_seconds - half_frame
    chosen = None
    for start in starts:
        if start >= threshold:
            break
        chosen = start
    return chosen


def lap_under_playhead(starts, current_seconds, duration, half_frame=0.0):
    """Return (lap_index, start_seconds, end_seconds, lap_count) for the playhead.

    lap_index is None before the first start. Each lap runs from its start to
    the next start, and the last lap runs to duration. A playhead within
    half_frame before a start still belongs to that lap, so a frame that
    rounded down from the indexed time stays on it.
    """
    if duration <= 0:
        return None
    ordered = [start for start in starts if start is not None and 0 <= start < duration]
    if not ordered:
        return None
    lap_count = len(ordered)
    threshold = current_seconds + half_frame + LAP_TIME_MATCH_EPSILON_SECONDS
    if threshold < ordered[0]:
        return None, 0.0, ordered[0], lap_count
    lap_index = 0
    for index, start in enumerate(ordered):
        if start > threshold:
            break
        lap_index = index
    start_seconds = ordered[lap_index]
    if lap_index + 1 < lap_count:
        end_seconds = ordered[lap_index + 1]
    else:
        end_seconds = duration
    return lap_index, start_seconds, end_seconds, lap_count


def lap_frame_bounds(start_seconds, end_seconds, fps, total_frames):
    """Return inclusive frame indexes covering [start_seconds, end_seconds)."""
    if fps <= 0:
        raise ValueError(f"fps must be positive, got {fps}")
    if total_frames <= 0:
        raise ValueError(f"total_frames must be positive, got {total_frames}")
    start_frame = int(round(start_seconds * fps))
    end_frame = int(round(end_seconds * fps)) - 1
    last_frame = total_frames - 1
    start_frame = min(max(start_frame, 0), last_frame)
    end_frame = min(max(end_frame, start_frame), last_frame)
    return start_frame, end_frame


def format_scrub_clock(seconds):
    seconds = max(0.0, float(seconds))
    minutes = int(seconds // 60)
    remainder = seconds - minutes * 60
    return f"{minutes:02d}:{remainder:06.3f}"


def lap_scrub_caption(lap_index, lap_count, current_seconds, start_seconds, end_seconds):
    offset = format_scrub_clock(current_seconds - start_seconds)
    length = format_scrub_clock(end_seconds - start_seconds)
    if lap_index is None:
        return f"Before laps  {offset} / {length}"
    return f"Lap {lap_index + 1}/{lap_count}  {offset} / {length}"


def scale_reference_px(value, frame_size, reference_size):
    return int(round(value * frame_size / reference_size))


def even_length(value):
    if value % 2:
        return max(value - 1, 0)
    return value


def lap_crop_for_frame(frame_width, frame_height):
    x = scale_reference_px(LAP_CROP_X, frame_width, REFERENCE_FRAME_WIDTH)
    y = scale_reference_px(LAP_CROP_Y, frame_height, REFERENCE_FRAME_HEIGHT)
    width = even_length(scale_reference_px(LAP_CROP_WIDTH, frame_width, REFERENCE_FRAME_WIDTH))
    height = even_length(scale_reference_px(LAP_CROP_HEIGHT, frame_height, REFERENCE_FRAME_HEIGHT))
    return width, height, x, y


def scale_reference_box(x, y, width, height, frame_width, frame_height):
    return (
        scale_reference_px(x, frame_width, REFERENCE_FRAME_WIDTH),
        scale_reference_px(y, frame_height, REFERENCE_FRAME_HEIGHT),
        scale_reference_px(width, frame_width, REFERENCE_FRAME_WIDTH),
        scale_reference_px(height, frame_height, REFERENCE_FRAME_HEIGHT),
    )


def probe_video_geometry(video_path):
    command = [
        "ffprobe", "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1",
        video_path,
    ]
    result = subprocess.run(command, capture_output=True, text=True, check=True)
    fields = {}
    for line in result.stdout.splitlines():
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        fields[key] = value
    try:
        return int(fields["width"]), int(fields["height"]), float(fields["duration"])
    except (KeyError, ValueError):
        raise ValueError(f"ffprobe returned no frame size for {video_path}") from None


def count_keyframes(video_path):
    command = [
        "ffprobe", "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "packet=flags",
        "-of", "csv=p=0",
        video_path,
    ]
    result = subprocess.run(command, capture_output=True, text=True, check=True)
    return sum(1 for line in result.stdout.splitlines() if "K" in line)


def showinfo_pts_times(stderr_text):
    times = []
    for line in stderr_text.splitlines():
        if "showinfo" not in line or "pts_time:" not in line:
            continue
        match = SHOWINFO_PTS_PATTERN.search(line)
        if match is not None:
            times.append(float(match.group(1)))
    return times


def read_exact(stream, size):
    chunks = []
    remaining = size
    while remaining > 0:
        chunk = stream.read(remaining)
        if not chunk:
            return b"".join(chunks)
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def index_progress_message(done, total, stage):
    if total:
        return f"{stage}… {done}/{total}"
    return f"{stage}…"


def digit_rows_to_mask(rows):
    height = LAP_DIGIT_TEMPLATE_HEIGHT
    width = LAP_DIGIT_TEMPLATE_WIDTH
    if len(rows) != height:
        raise ValueError(f"lap digit template has {len(rows)} rows")
    mask = np.empty((height, width), dtype=bool)
    for row_index, row in enumerate(rows):
        if len(row) != width:
            raise ValueError(f"lap digit template row has {len(row)} columns")
        mask[row_index] = [cell == "#" for cell in row]
    return mask


LAP_DIGIT_TEMPLATES = {
    digit: digit_rows_to_mask(rows) for digit, rows in LAP_DIGIT_TEMPLATE_ROWS.items()
}


def rows_to_mask(rows):
    height = len(rows)
    width = len(rows[0]) if rows else 0
    if height == 0 or width == 0:
        raise ValueError("mask rows are empty")
    mask = np.empty((height, width), dtype=bool)
    for row_index, row in enumerate(rows):
        if len(row) != width:
            raise ValueError(f"mask row has {len(row)} columns")
        mask[row_index] = [cell == "#" for cell in row]
    return mask


RACE_DIGIT_TEMPLATES = {
    digit: rows_to_mask(rows) for digit, rows in RACE_DIGIT_TEMPLATE_ROWS.items()
}


def lap_digit_template(digit):
    return LAP_DIGIT_TEMPLATES[digit]


def lap_digit_distance(left, right):
    return int(np.count_nonzero(left != right))


def match_lap_digit(mask):
    best_digit = None
    best_distance = LAP_DIGIT_MATCH_MAX_DISTANCE + 1
    for digit, template in LAP_DIGIT_TEMPLATES.items():
        distance = lap_digit_distance(mask, template)
        if distance < best_distance:
            best_distance = distance
            best_digit = digit
    if best_distance <= LAP_DIGIT_MATCH_MAX_DISTANCE:
        return best_digit
    return None


def is_lap_letter_present(ink_count, dark_fraction):
    has_letter_ink = LAP_LETTER_INK_MIN <= ink_count <= LAP_LETTER_INK_MAX
    has_dark_background = dark_fraction >= LAP_DARK_FRACTION_MIN
    return has_letter_ink and has_dark_background


def gray_region(gray, box):
    x, y, width, height = box
    if width <= 0 or height <= 0 or x < 0 or y < 0:
        return None
    region = gray[y:y + height, x:x + width]
    if region.shape[0] != height or region.shape[1] != width:
        return None
    return region


def lap_digit_mask_from_gray(gray):
    ink = (gray > LAP_INK_GRAY_THRESHOLD).astype(np.float32)
    resized = cv2.resize(
        ink,
        (LAP_DIGIT_TEMPLATE_WIDTH, LAP_DIGIT_TEMPLATE_HEIGHT),
        interpolation=cv2.INTER_AREA,
    )
    return resized > LAP_DIGIT_BIT_THRESHOLD


def classify_lap_image(bgr, letter_box, digit_box):
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    letter = gray_region(gray, letter_box)
    if letter is None:
        return None
    ink_count = int(np.count_nonzero(letter > LAP_INK_GRAY_THRESHOLD))
    dark_fraction = float(np.count_nonzero(letter < LAP_DARK_GRAY_THRESHOLD)) / letter.size
    if not is_lap_letter_present(ink_count, dark_fraction):
        return None
    digit = gray_region(gray, digit_box)
    if digit is None:
        return None
    return match_lap_digit(lap_digit_mask_from_gray(digit))


def classify_raw_frames(raw_frames, crop, letter_box, digit_box):
    crop_width, crop_height, _, _ = crop
    digits = []
    for index, data in enumerate(raw_frames):
        image = np.frombuffer(data, dtype=np.uint8).reshape((crop_height, crop_width, 3))
        digits.append(classify_lap_image(image, letter_box, digit_box))
        raw_frames[index] = None
    return digits


def lap_digit_samples(raw_frames, pts_times, crop, letter_box, digit_box):
    digits = classify_raw_frames(raw_frames, crop, letter_box, digit_box)
    return list(zip(pts_times, digits, strict=True))


def lap_brackets_from_digits(samples):
    """Return (previous_time, new_time, new_digit) for each plus-one step.

    Each sample is (time_seconds, digit). `digit` is 0-5 or None.
    """
    brackets = []
    remembered_digit = None
    remembered_time = None
    for time_seconds, digit in samples:
        if digit is None:
            is_gap_too_long = (
                remembered_time is not None
                and time_seconds - remembered_time > LAP_DIGIT_MAX_GAP_SECONDS
            )
            if is_gap_too_long:
                remembered_digit = None
                remembered_time = None
            continue
        is_next_digit = (
            remembered_digit is not None
            and digit == remembered_digit + 1
            and time_seconds - remembered_time <= LAP_DIGIT_MAX_GAP_SECONDS
        )
        if is_next_digit:
            brackets.append((remembered_time, time_seconds, digit))
        remembered_digit = digit
        remembered_time = time_seconds
    return brackets


def held_lap_start_time(frames, new_digit):
    """Return the first time in a run of the new digit, or None.

    `frames` is a sequence of (time_seconds, digit).
    """
    run_length = 0
    run_start = None
    for time_seconds, digit in frames:
        if digit != new_digit:
            run_length = 0
            continue
        if run_length == 0:
            run_start = time_seconds
        run_length += 1
        if run_length >= LAP_DIGIT_HOLD_FRAMES:
            return run_start
    return None


def first_held_time(frames, predicate, hold_frames):
    run_length = 0
    run_start = None
    for time_seconds, value in frames:
        if not predicate(value):
            run_length = 0
            continue
        if run_length == 0:
            run_start = time_seconds
        run_length += 1
        if run_length >= hold_frames:
            return run_start
    return None


def reference_measure(measured, actual_size, reference_size):
    if actual_size <= 0:
        return 0
    return measured * reference_size / actual_size


def strip_timer_chrome(gray):
    """Zero full-height UI borders that otherwise blow past the glyph ink cap."""
    ink = gray > TIMER_INK_THRESHOLD
    cleaned = gray.copy()
    column_height = gray.shape[0]
    for column, count in enumerate(np.count_nonzero(ink, axis=0)):
        if count >= column_height * TIMER_CHROME_COLUMN_FRACTION:
            cleaned[:, column] = 0
    if np.count_nonzero(cleaned > TIMER_INK_THRESHOLD) == 0:
        return gray
    return cleaned


def primary_timer_gray(gray):
    """Keep the live lap clock when a held previous time sits under it."""
    cleaned = strip_timer_chrome(gray)
    ink = cleaned > TIMER_INK_THRESHOLD
    row_ink = np.count_nonzero(ink, axis=1)
    if not np.any(row_ink):
        return cleaned
    start = int(np.argmax(row_ink > 0))
    bottom_third = row_ink[(2 * len(row_ink)) // 3:]
    if start <= 2 and int(bottom_third.sum()) >= TIMER_SECONDARY_LINE_INK_MIN:
        trimmed = cleaned.copy()
        trimmed[start + 12:] = 0
        return trimmed
    return cleaned


def timer_glyph_state(gray):
    """Classify the top-right lap clock as absent, dashes, long, short, mid, or other."""
    if gray.size == 0 or gray.shape[0] == 0 or gray.shape[1] == 0:
        return "absent"
    gray = primary_timer_gray(gray)
    ink = gray > TIMER_INK_THRESHOLD
    count = reference_measure(
        int(np.count_nonzero(ink)), gray.size, TIMER_CROP_WIDTH * TIMER_CROP_HEIGHT,
    )
    if count < TIMER_DASH_INK_MIN:
        return "absent"
    vertical = np.zeros_like(ink)
    vertical[1:-1] = ink[:-2] & ink[2:]
    vertical_count = int(np.count_nonzero(vertical))
    rows, columns = np.where(ink)
    left = reference_measure(int(columns.min()), gray.shape[1], TIMER_CROP_WIDTH)
    height = reference_measure(int(rows.max() - rows.min() + 1), gray.shape[0], TIMER_CROP_HEIGHT)
    is_dash = (
        vertical_count == 0
        and height <= TIMER_DASH_HEIGHT_MAX
        and count <= TIMER_DASH_INK_MAX
    )
    if is_dash:
        return "dashes"
    is_glyph = (
        TIMER_GLYPH_INK_MIN <= count <= TIMER_GLYPH_INK_MAX
        and TIMER_GLYPH_HEIGHT_MIN <= height <= TIMER_GLYPH_HEIGHT_MAX
    )
    if not is_glyph:
        return "other"
    if left <= TIMER_LONG_LEFT_MAX:
        return "long"
    if left >= TIMER_SHORT_LEFT_MIN:
        return "short"
    return "mid"


def timer_crop_for_frame(frame_width, frame_height):
    x = scale_reference_px(TIMER_CROP_X, frame_width, REFERENCE_FRAME_WIDTH)
    y = scale_reference_px(TIMER_CROP_Y, frame_height, REFERENCE_FRAME_HEIGHT)
    width = even_length(scale_reference_px(TIMER_CROP_WIDTH, frame_width, REFERENCE_FRAME_WIDTH))
    height = even_length(scale_reference_px(TIMER_CROP_HEIGHT, frame_height, REFERENCE_FRAME_HEIGHT))
    return width, height, x, y


def overlay_time_crop_for_frame(frame_width, frame_height):
    x = scale_reference_px(OVERLAY_TIME_CROP_X, frame_width, REFERENCE_FRAME_WIDTH)
    y = scale_reference_px(OVERLAY_TIME_CROP_Y, frame_height, REFERENCE_FRAME_HEIGHT)
    width = even_length(scale_reference_px(OVERLAY_TIME_CROP_WIDTH, frame_width, REFERENCE_FRAME_WIDTH))
    height = even_length(scale_reference_px(OVERLAY_TIME_CROP_HEIGHT, frame_height, REFERENCE_FRAME_HEIGHT))
    return width, height, x, y


def pit_lane_crop_for_frame(frame_width, frame_height):
    x = scale_reference_px(PIT_LANE_CROP_X, frame_width, REFERENCE_FRAME_WIDTH)
    y = scale_reference_px(PIT_LANE_CROP_Y, frame_height, REFERENCE_FRAME_HEIGHT)
    width = even_length(scale_reference_px(PIT_LANE_CROP_WIDTH, frame_width, REFERENCE_FRAME_WIDTH))
    height = even_length(scale_reference_px(PIT_LANE_CROP_HEIGHT, frame_height, REFERENCE_FRAME_HEIGHT))
    return width, height, x, y


def mentions_pit_lane(text):
    letters = re.sub(r"[^A-Za-z]", "", text).upper()
    return PIT_LANE_LABEL in letters


def garage_exit_brackets(samples):
    """Return (previous_time, appearance_time) for each out-lap garage exit.

    `samples` are (time_seconds, digit, timer_state). The tower has to return
    with the dashed out-lap clock after the digit has been gone for longer than
    LAP_DIGIT_MAX_GAP_SECONDS.
    """
    brackets = []
    last_digit_time = None
    previous_time = None
    is_armed = True
    for time_seconds, digit, timer_state in samples:
        if digit is None:
            is_long_gap = (
                last_digit_time is not None
                and time_seconds - last_digit_time > LAP_DIGIT_MAX_GAP_SECONDS
            )
            if is_long_gap:
                is_armed = True
                last_digit_time = None
            previous_time = time_seconds
            continue
        if is_armed and previous_time is not None and timer_state == "dashes":
            brackets.append((previous_time, time_seconds))
        is_armed = False
        last_digit_time = time_seconds
        previous_time = time_seconds
    return brackets


def is_flying_timer_reveal(short_time, flying_brackets):
    for _previous_time, new_time, _new_digit in flying_brackets:
        earliest = new_time - TIMER_REVEAL_SECONDS
        latest = new_time + TIMER_REVEAL_SECONDS
        if earliest < short_time <= latest:
            return True
    return False


def digit_reading_at(digit_samples, time_seconds):
    """Return the latest digit sample at or before time_seconds."""
    chosen = None
    for sample_time, digit in digit_samples:
        if sample_time > time_seconds:
            break
        chosen = digit
    return chosen


def long_to_short_brackets(timer_samples, flying_brackets):
    brackets = []
    previous = None
    for time_seconds, state in timer_samples:
        if previous is not None and previous[1] == "long" and state == "short":
            if not is_flying_timer_reveal(time_seconds, flying_brackets):
                brackets.append((previous[0], time_seconds))
        previous = (time_seconds, state)
    return brackets


def in_lap_brackets(timer_samples, flying_brackets, digit_samples):
    """Return spans where the lap clock restarts and the lap digit does not step.

    After a flying lap starts, the clock keeps the finished time for a few
    seconds and then shows the live lap. That hand-off is not an in-lap.
    When the tower digit is already gone (session over), the same long-to-short
    hand-off is another flying lap, not an in-lap.
    """
    return [
        bracket
        for bracket in long_to_short_brackets(timer_samples, flying_brackets)
        if digit_reading_at(digit_samples, bracket[1]) is not None
    ]


def timer_hot_lap_brackets(timer_samples, flying_brackets, digit_samples):
    """Return long-to-short restarts that continue flying after the lap digit drops."""
    return [
        bracket
        for bracket in long_to_short_brackets(timer_samples, flying_brackets)
        if digit_reading_at(digit_samples, bracket[1]) is None
    ]


def overlay_gone_finish_brackets(timer_samples, digit_samples):
    """Return (last_running, first_gone) when a hot lap ends because the HUD leaves.

    Session time can run out on a flying lap. The tower digit drops while the
    lap clock is still going. Once that clock shows a minute, it can leave at
    the line and stay away, instead of restarting into another lap.
    """
    brackets = []
    has_minute_clock = False
    last_running = None
    departed = None
    paired = zip(timer_samples, digit_samples, strict=True)
    for (time_seconds, state), (_digit_time, digit) in paired:
        if state in RUNNING_LAP_CLOCK_STATES:
            absence = None if departed is None else time_seconds - departed
            if absence is not None and absence >= RACE_FINISH_GONE_SECONDS:
                brackets.append((last_running, departed))
                has_minute_clock = False
            departed = None
            if digit is not None or state == "short":
                has_minute_clock = False
            elif state == "long":
                has_minute_clock = True
            last_running = time_seconds
            continue
        if has_minute_clock and last_running is not None and departed is None:
            departed = time_seconds
    if departed is not None and last_running is not None:
        brackets.append((last_running, departed))
    return brackets


def opening_out_lap_digit(digit_samples, garage_brackets):
    """Return the first lap digit before any garage exit, or None.

    A clip that opens mid-out-lap never shows the garage dash reveal.
    """
    first_garage = garage_brackets[0][1] if garage_brackets else None
    for time_seconds, digit in digit_samples:
        if first_garage is not None and time_seconds >= first_garage:
            return None
        if digit is not None:
            return digit
    return None


def take_final_digit_step_as_in_lap(flying_brackets, has_opening_out_lap):
    """When the file opened mid-out-lap, the last plus-one is the in-lap start.

    Out-lap -> hot (first plus-one) -> in-lap (final plus-one). Extra hot laps in
    between stay on the flying path.
    """
    if not has_opening_out_lap or len(flying_brackets) < 2:
        return flying_brackets, []
    return flying_brackets[:-1], [flying_brackets[-1]]


def opening_lap_start_in_span(video_path, crop, letter_box, digit_box, opening_digit, end_seconds):
    raw_frames, times = read_span_crop(video_path, crop, 0.0, end_seconds)
    digits = classify_raw_frames(raw_frames, crop, letter_box, digit_box)
    return held_lap_start_time(zip(times, digits, strict=True), opening_digit)


def format_clock_milliseconds(total_milliseconds):
    if total_milliseconds <= 0:
        raise ValueError(f"hot lap duration must be positive, got {total_milliseconds} ms")
    minutes, remainder = divmod(total_milliseconds, 60_000)
    seconds, milliseconds = divmod(remainder, 1000)
    if minutes:
        return f"{minutes}:{seconds:02d}.{milliseconds:03d}"
    return f"{seconds}.{milliseconds:03d}"


def format_hot_lap_time(duration_seconds):
    return format_clock_milliseconds(int(round(duration_seconds * 1000)))


def _next_event_time(events, index, kinds):
    for later_time, later_kind in events[index + 1:]:
        if later_kind in kinds:
            return later_time
        if later_kind == "out":
            return None
    return None


def lap_events(flying_starts, garage_exits, in_lap_starts, finish_times=()):
    kind_order = {"out": 0, "hot": 1, "in": 2, "finish": 3}
    events = [(start, "out") for start in garage_exits]
    events.extend((start, "hot") for start in flying_starts)
    events.extend((start, "in") for start in in_lap_starts)
    events.extend((start, "finish") for start in finish_times)
    events.sort(key=lambda item: (item[0], kind_order[item[1]]))
    return events


def hot_lap_spans(flying_starts, garage_exits, in_lap_starts, finish_times=()):
    """Return (start_seconds, end_seconds, video_milliseconds) for each finished hot lap."""
    events = lap_events(flying_starts, garage_exits, in_lap_starts, finish_times)
    spans = []
    for index, (time_seconds, kind) in enumerate(events):
        if kind != "hot":
            continue
        end = _next_event_time(events, index, {"hot", "in", "finish"})
        if end is None:
            continue
        if ends_at_overlay_finish(end, finish_times):
            spans.append((time_seconds, end, None))
            continue
        duration_ms = int(round(end * 1000)) - int(round(time_seconds * 1000))
        if duration_ms <= 0:
            continue
        spans.append((time_seconds, end, duration_ms))
    return spans


def parse_overlay_clock(text):
    match = OVERLAY_TIME_PATTERN.fullmatch(text.strip())
    if match is None:
        return None
    minutes, seconds, milliseconds = (int(group) for group in match.groups()[:3])
    if seconds >= 60:
        return None
    return minutes * 60_000 + seconds * 1000 + milliseconds


def overlay_clock_text(parsed_ms):
    minutes, remainder = divmod(parsed_ms, 60_000)
    seconds, milliseconds = divmod(remainder, 1000)
    return f"{minutes}:{seconds:02d}.{milliseconds:03d}"


def overlay_tens_digit_repairs(parsed_ms):
    """Yield shorter clocks from misread 4/5 digits that should have been 3."""
    chars = list(overlay_clock_text(parsed_ms))
    repairs = []
    for index, char in enumerate(chars):
        if char not in OVERLAY_TENS_REPAIR_DIGITS:
            continue
        trial = chars.copy()
        trial[index] = OVERLAY_TENS_REPAIR_TARGET
        trial_ms = parse_overlay_clock("".join(trial))
        if trial_ms is not None and trial_ms < parsed_ms:
            repairs.append(trial_ms)
    return repairs


def match_overlay_to_video(parsed_ms, video_ms):
    """Keep an overlay read that agrees with the video gap, repairing a 3 read as 4 or 5."""
    if parsed_ms is None:
        return None
    if abs(parsed_ms - video_ms) <= OVERLAY_TIME_TOLERANCE_MS:
        return parsed_ms
    repaired = [
        trial_ms
        for trial_ms in overlay_tens_digit_repairs(parsed_ms)
        if abs(trial_ms - video_ms) <= OVERLAY_TIME_TOLERANCE_MS
    ]
    if len(repaired) == 1:
        return repaired[0]
    return None


def _most_common_latest_milliseconds(candidates):
    counts = {}
    latest = {}
    for index, milliseconds in enumerate(candidates):
        counts[milliseconds] = counts.get(milliseconds, 0) + 1
        latest[milliseconds] = index
    best_count = max(counts.values())
    if best_count >= 2:
        return max(
            (milliseconds for milliseconds, count in counts.items() if count == best_count),
            key=lambda milliseconds: latest[milliseconds],
        )
    return candidates[-1]


def closer_overlay_tens_repair(chosen_ms, target_ms):
    """Prefer a 4/5→3 digit repair when it sits near the expected lap time."""
    best_ms = chosen_ms
    best_distance = abs(chosen_ms - target_ms)
    for repair_ms in overlay_tens_digit_repairs(chosen_ms):
        distance = abs(repair_ms - target_ms)
        if distance < best_distance and distance <= OVERLAY_TIME_HOLD_MAX_MS:
            best_ms = repair_ms
            best_distance = distance
    return best_ms


def choose_official_hot_lap_time(ocr_texts, video_ms, allow_held=True):
    """Pick an overlay lap time, preferring a held clock when the video gap includes a pause.

    A warning/resume can freeze the top-right clock while wall time keeps growing.
    OCR then often shows both the real held time (1:34.x) and a 4/5 misread that
    matches the inflated gap (1:44.x). Prefer the shorter reading when it appears
    in the same OCR window, or when a tens-digit repair is closer to race pace.
    """
    matched = []
    held = []
    opening = []
    parsed_reads = []
    for text in ocr_texts:
        first = text.strip().split()
        parsed = parse_overlay_clock(first[0]) if first else None
        if parsed is not None:
            parsed_reads.append(parsed)
        hit = match_overlay_to_video(parsed, video_ms)
        if hit is not None:
            matched.append(hit)
            continue
        if parsed is None:
            continue
        lag = video_ms - parsed
        if 0 <= lag <= OVERLAY_TIME_HOLD_MAX_MS:
            held.append(parsed)
            continue
        if parsed > video_ms:
            opening.append(parsed)
    if matched:
        best_matched = _most_common_latest_milliseconds(matched)
        if allow_held:
            repair_hits = [
                repair
                for repair in overlay_tens_digit_repairs(best_matched)
                if repair in parsed_reads or repair in held
            ]
            if repair_hits:
                return format_clock_milliseconds(_most_common_latest_milliseconds(repair_hits))
        return format_clock_milliseconds(closer_overlay_tens_repair(best_matched, video_ms))
    if held and allow_held:
        best_held = _most_common_latest_milliseconds(held)
        return format_clock_milliseconds(closer_overlay_tens_repair(best_held, video_ms))
    if len(opening) >= 2:
        best_opening = _most_common_latest_milliseconds(opening)
        return format_clock_milliseconds(closer_overlay_tens_repair(best_opening, video_ms))
    return None


def classify_finished_laps(flying_starts, garage_exits, in_lap_starts, finish_times=()):
    """Return (label, start_seconds) for finished out laps, hot laps, and in laps."""
    events = lap_events(flying_starts, garage_exits, in_lap_starts, finish_times)
    lines = []
    for index, (time_seconds, kind) in enumerate(events):
        if kind == "out":
            if _next_event_time(events, index, {"hot"}) is None:
                continue
            lines.append(("out lap", time_seconds))
            continue
        if kind == "in":
            lines.append(("in lap", time_seconds))
            continue
        if kind != "hot":
            continue
        end = _next_event_time(events, index, {"hot", "in", "finish"})
        if end is None:
            continue
        if ends_at_overlay_finish(end, finish_times):
            lines.append((None, time_seconds))
            continue
        duration_ms = int(round(end * 1000)) - int(round(time_seconds * 1000))
        if duration_ms <= 0:
            continue
        lines.append((format_clock_milliseconds(duration_ms), time_seconds))
    return lines


LAP_REPORT_COLUMN_GAP = "  "
LAP_TIME_COLUMN_MIN_WIDTH = 8
OUT_LAP_LABEL = "out lap"
HOT_LAP_LABEL = "hot lap"
IN_LAP_LABEL = "in lap"
FASTEST_HOT_LAP_COLOUR = "\033[1;38;5;226m"
ANSI_RESET = "\033[0m"


def _lap_report_row(label, start_seconds):
    if label in (OUT_LAP_LABEL, IN_LAP_LABEL):
        return label, "", start_seconds
    return HOT_LAP_LABEL, label, start_seconds


def _time_index_parts(start_seconds):
    seconds_text = f"{start_seconds:.3f}"
    total_milliseconds = int(seconds_text.replace(".", ""))
    minutes, remainder_milliseconds = divmod(total_milliseconds, 60_000)
    seconds, milliseconds = divmod(remainder_milliseconds, 1000)
    return minutes, seconds, milliseconds, seconds_text


def format_time_index(start_seconds, minute_width, seconds_width):
    minutes, seconds, milliseconds, seconds_text = _time_index_parts(start_seconds)
    return (
        f"{minutes:>{minute_width}}:{seconds:02d}.{milliseconds:03d} "
        f"({seconds_text:>{seconds_width}})"
    )


def lap_time_milliseconds(lap_time):
    if ":" in lap_time:
        minutes_text, seconds_text = lap_time.split(":", 1)
    else:
        minutes_text, seconds_text = "0", lap_time
    seconds_text, milliseconds_text = seconds_text.split(".", 1)
    return int(minutes_text) * 60_000 + int(seconds_text) * 1000 + int(milliseconds_text)


def colour_fastest_hot_lap(line, lap_type, lap_time, fastest_milliseconds):
    if lap_type != HOT_LAP_LABEL or not lap_time:
        return line
    if lap_time_milliseconds(lap_time) != fastest_milliseconds:
        return line
    return f"{FASTEST_HOT_LAP_COLOUR}{line}{ANSI_RESET}"


def format_lap_report(entries):
    rows = [_lap_report_row(label, start_seconds) for label, start_seconds in entries]
    type_width = max(len(OUT_LAP_LABEL), len(HOT_LAP_LABEL), len(IN_LAP_LABEL))
    time_width = LAP_TIME_COLUMN_MIN_WIDTH
    minute_width = 0
    seconds_width = 0
    hot_lap_milliseconds = []
    for lap_type, lap_time, start_seconds in rows:
        time_width = max(time_width, len(lap_time))
        minutes, _, _, seconds_text = _time_index_parts(start_seconds)
        minute_width = max(minute_width, len(str(minutes)))
        seconds_width = max(seconds_width, len(seconds_text))
        if lap_type == HOT_LAP_LABEL and lap_time:
            hot_lap_milliseconds.append(lap_time_milliseconds(lap_time))
    fastest_milliseconds = min(hot_lap_milliseconds) if hot_lap_milliseconds else None
    gap = LAP_REPORT_COLUMN_GAP
    lines = []
    for lap_type, lap_time, start_seconds in rows:
        line = (
            f"{lap_type:<{type_width}}{gap}{lap_time:<{time_width}}{gap}"
            f"{format_time_index(start_seconds, minute_width, seconds_width)}"
        )
        lines.append(colour_fastest_hot_lap(line, lap_type, lap_time, fastest_milliseconds))
    return lines


def crop_showinfo_filter(crop):
    crop_width, crop_height, crop_x, crop_y = crop
    return f"crop={crop_width}:{crop_height}:{crop_x}:{crop_y},showinfo"


def read_rawvideo_crop(command, crop, video_path, progress=None, keyframe_count=None, stage="Reading keyframes"):
    crop_width, crop_height, _, _ = crop
    if crop_width < 2 or crop_height < 2:
        raise ValueError(f"crop is too small for {video_path}")
    process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    stderr_lines = []

    def read_stderr():
        for line in process.stderr:
            stderr_lines.append(line)

    stderr_thread = threading.Thread(target=read_stderr, daemon=True)
    stderr_thread.start()
    frame_bytes = crop_width * crop_height * 3
    frames = []
    while True:
        data = read_exact(process.stdout, frame_bytes)
        if len(data) != frame_bytes:
            break
        frames.append(data)
        frame_number = len(frames)
        if progress is not None and frame_number % INDEX_PROGRESS_STRIDE == 0:
            progress(index_progress_message(frame_number, keyframe_count, stage))
    if progress is not None and frames and len(frames) % INDEX_PROGRESS_STRIDE != 0:
        progress(index_progress_message(len(frames), keyframe_count, stage))
    stderr_thread.join()
    return_code = process.wait()
    stderr_text = b"".join(stderr_lines).decode("utf-8", errors="replace")
    if return_code != 0:
        raise subprocess.CalledProcessError(return_code, command, stderr=stderr_text)
    pts_times = showinfo_pts_times(stderr_text)
    if len(pts_times) != len(frames):
        raise ValueError(
            f"ffmpeg returned {len(frames)} frames but {len(pts_times)} pts times for {video_path}"
        )
    return frames, pts_times


def read_keyframe_crop(video_path, crop, progress, keyframe_count):
    command = [
        "ffmpeg", "-hide_banner", "-loglevel", "info",
        "-skip_frame", "nokey",
        "-i", video_path,
        "-vf", crop_showinfo_filter(crop),
        "-vsync", "vfr",
        "-f", "rawvideo",
        "-pix_fmt", "bgr24",
        "pipe:1",
    ]
    return read_rawvideo_crop(command, crop, video_path, progress, keyframe_count)


def absolute_span_times(pts_times, start_seconds, video_path):
    if not pts_times:
        return []
    first = pts_times[0]
    if abs(first) <= LAP_PTS_ORIGIN_TOLERANCE_SECONDS:
        return [start_seconds + pts_time for pts_time in pts_times]
    if abs(first - start_seconds) <= LAP_PTS_ORIGIN_TOLERANCE_SECONDS:
        return list(pts_times)
    raise ValueError(
        f"ffmpeg pts_time {first} is not near 0 or {start_seconds} for {video_path}"
    )


def read_span_crop(video_path, crop, start_seconds, end_seconds):
    command = [
        "ffmpeg", "-hide_banner", "-loglevel", "info",
        "-ss", f"{start_seconds:.6f}",
        "-to", f"{end_seconds:.6f}",
        "-i", video_path,
        "-vf", crop_showinfo_filter(crop),
        "-vsync", "vfr",
        "-f", "rawvideo",
        "-pix_fmt", "bgr24",
        "pipe:1",
    ]
    frames, pts_times = read_rawvideo_crop(command, crop, video_path)
    return frames, absolute_span_times(pts_times, start_seconds, video_path)


def lap_start_in_bracket(video_path, bracket, crop, letter_box, digit_box):
    previous_time, new_time, new_digit = bracket
    raw_frames, times = read_span_crop(video_path, crop, previous_time, new_time)
    digits = classify_raw_frames(raw_frames, crop, letter_box, digit_box)
    return held_lap_start_time(zip(times, digits, strict=True), new_digit)


def hud_keyframe_filter(lap_crop, timer_crop):
    lap_width, lap_height, lap_x, lap_y = lap_crop
    timer_width, timer_height, timer_x, timer_y = timer_crop
    stacked_height = max(lap_height, timer_height)
    return (
        "split[lap][timer];"
        f"[lap]crop={lap_width}:{lap_height}:{lap_x}:{lap_y},"
        f"pad={lap_width}:{stacked_height}:0:0[lap_out];"
        f"[timer]crop={timer_width}:{timer_height}:{timer_x}:{timer_y},"
        f"pad={timer_width}:{stacked_height}:0:0[timer_out];"
        "[lap_out][timer_out]hstack,showinfo"
    )


def split_hud_frame(frame, lap_crop, timer_crop):
    lap_width, lap_height, _, _ = lap_crop
    timer_width, timer_height, _, _ = timer_crop
    lap = frame[:lap_height, :lap_width]
    timer = frame[:timer_height, lap_width:lap_width + timer_width]
    return lap, timer


def read_hud_keyframe_samples(
    video_path, lap_crop, timer_crop, letter_box, digit_box, progress, keyframe_count,
):
    lap_width, lap_height, _, _ = lap_crop
    timer_width, timer_height, _, _ = timer_crop
    stacked_height = max(lap_height, timer_height)
    stacked_width = lap_width + timer_width
    command = [
        "ffmpeg", "-hide_banner", "-loglevel", "info",
        "-skip_frame", "nokey",
        "-i", video_path,
        "-vf", hud_keyframe_filter(lap_crop, timer_crop),
        "-vsync", "vfr",
        "-f", "rawvideo",
        "-pix_fmt", "bgr24",
        "pipe:1",
    ]
    raw_frames, pts_times = read_rawvideo_crop(
        command, (stacked_width, stacked_height, 0, 0), video_path, progress, keyframe_count,
    )
    digit_samples = []
    timer_samples = []
    race_samples = []
    for index, data in enumerate(raw_frames):
        frame = np.frombuffer(data, dtype=np.uint8).reshape((stacked_height, stacked_width, 3))
        lap, timer = split_hud_frame(frame, lap_crop, timer_crop)
        lap_image = np.ascontiguousarray(lap)
        digit = classify_lap_image(lap_image, letter_box, digit_box)
        gray_lap = cv2.cvtColor(lap_image, cv2.COLOR_BGR2GRAY)
        state = timer_glyph_state(cv2.cvtColor(np.ascontiguousarray(timer), cv2.COLOR_BGR2GRAY))
        digit_samples.append((pts_times[index], digit))
        timer_samples.append((pts_times[index], state))
        race_samples.append((pts_times[index], read_race_counter(gray_lap)))
        raw_frames[index] = None
    return digit_samples, timer_samples, race_samples


def timer_states_from_raw(raw_frames, crop):
    crop_width, crop_height, _, _ = crop
    states = []
    for index, data in enumerate(raw_frames):
        image = np.frombuffer(data, dtype=np.uint8).reshape((crop_height, crop_width, 3))
        states.append(timer_glyph_state(cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)))
        raw_frames[index] = None
    return states


def garage_exit_in_bracket(video_path, bracket, crop, letter_box, digit_box):
    previous_time, appearance_time = bracket
    raw_frames, times = read_span_crop(video_path, crop, previous_time, appearance_time)
    digits = classify_raw_frames(raw_frames, crop, letter_box, digit_box)
    return first_held_time(
        zip(times, digits, strict=True),
        lambda digit: digit is not None,
        LAP_DIGIT_HOLD_FRAMES,
    )


def timer_restart_time(frames):
    has_seen_long = False
    run_length = 0
    run_start = None
    for time_seconds, state in frames:
        if state == "long":
            has_seen_long = True
            run_length = 0
            continue
        if not has_seen_long or state != "short":
            run_length = 0
            continue
        if run_length == 0:
            run_start = time_seconds
        run_length += 1
        if run_length >= LAP_DIGIT_HOLD_FRAMES:
            return run_start
    return None


def ocr_overlay_time(bgr, tesseract_path):
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    _, black_on_white = cv2.threshold(gray, OVERLAY_TIME_THRESHOLD, 255, cv2.THRESH_BINARY_INV)
    scaled = cv2.resize(
        black_on_white, None,
        fx=OVERLAY_TIME_SCALE, fy=OVERLAY_TIME_SCALE, interpolation=cv2.INTER_CUBIC,
    )
    padded = cv2.copyMakeBorder(scaled, 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=255)
    ok, encoded = cv2.imencode(".png", padded)
    if not ok:
        return ""
    result = subprocess.run(
        [
            tesseract_path, "stdin", "stdout", "--psm", "7", "--oem", "1",
            "-c", "tessedit_char_whitelist=0123456789:.",
        ],
        input=encoded.tobytes(), capture_output=True, check=False,
    )
    words = result.stdout.decode("utf-8", errors="replace").split()
    return words[0] if words else ""


def ocr_pit_lane_label(bgr, tesseract_path):
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    _, white_on_black = cv2.threshold(gray, PIT_LANE_THRESHOLD, 255, cv2.THRESH_BINARY)
    scaled = cv2.resize(
        white_on_black, None,
        fx=PIT_LANE_SCALE, fy=PIT_LANE_SCALE, interpolation=cv2.INTER_CUBIC,
    )
    padded = cv2.copyMakeBorder(scaled, 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=0)
    ok, encoded = cv2.imencode(".png", padded)
    if not ok:
        return ""
    result = subprocess.run(
        [
            tesseract_path, "stdin", "stdout", "--psm", "7", "--oem", "1",
            "-c", f"tessedit_char_whitelist={PIT_LANE_OCR_WHITELIST}",
        ],
        input=encoded.tobytes(), capture_output=True, check=False,
    )
    return " ".join(result.stdout.decode("utf-8", errors="replace").split())


def frame_shows_pit_lane(bgr, tesseract_path):
    return mentions_pit_lane(ocr_pit_lane_label(bgr, tesseract_path))


def read_crop_at_time(video_path, crop, time_seconds):
    crop_width, crop_height, crop_x, crop_y = crop
    command = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-an",
        "-ss", f"{max(0.0, float(time_seconds)):.3f}",
        "-i", video_path,
        "-vf", f"crop={crop_width}:{crop_height}:{crop_x}:{crop_y}",
        "-frames:v", "1",
        "-f", "rawvideo", "-pix_fmt", "bgr24",
        "pipe:1",
    ]
    raw = subprocess.run(command, capture_output=True, check=True).stdout
    expected = crop_width * crop_height * 3
    if len(raw) != expected:
        raise ValueError(f"expected {expected} crop bytes from {video_path}, got {len(raw)}")
    return np.frombuffer(raw, dtype=np.uint8).reshape((crop_height, crop_width, 3))


def pit_lane_sample_times(start_seconds, end_seconds, step_seconds=PIT_LANE_SAMPLE_STEP_SECONDS):
    if step_seconds <= 0:
        raise ValueError(f"step_seconds must be positive, got {step_seconds}")
    if end_seconds < start_seconds:
        return ()
    times = []
    sample = float(start_seconds)
    while sample <= end_seconds:
        times.append(sample)
        sample += step_seconds
    if not times or times[-1] < end_seconds:
        times.append(float(end_seconds))
    return tuple(times)


def tower_penalty_crop_for_frame(frame_width, frame_height):
    x, y, width, height = scale_reference_box(
        TOWER_PENALTY_CROP_X,
        TOWER_PENALTY_CROP_Y,
        TOWER_PENALTY_CROP_WIDTH,
        TOWER_PENALTY_CROP_HEIGHT,
        frame_width,
        frame_height,
    )
    return even_length(width), even_length(height), x, y


def parse_penalty_seconds(text):
    """Return the whole seconds in a tower badge such as 3s, 5s, 10s, or 15s."""
    match = PENALTY_SECONDS_PATTERN.fullmatch(text.strip())
    if match is None:
        return None
    seconds = int(match.group(1))
    if seconds <= 0:
        return None
    return seconds


def _interval_rows(gray):
    white = (gray > TOWER_PENALTY_INK).astype(np.uint8)
    count, _labels, stats, _centroids = cv2.connectedComponentsWithStats(white, connectivity=8)
    components = []
    for index in range(1, count):
        _x, y, _width, height, area = (int(value) for value in stats[index])
        if area < 3 or height >= TOWER_ICON_MIN_HEIGHT:
            continue
        components.append((y, height))
    components.sort()
    rows = []
    for y, height in components:
        if not rows or y - rows[-1][0][0] > TOWER_ROW_SPLIT_PX:
            rows.append([(y, height)])
            continue
        rows[-1].append((y, height))
    return rows


def _player_row_span(rows):
    best = None
    for group in rows:
        dash_count = sum(1 for _y, height in group if height <= TOWER_DASH_MAX_HEIGHT)
        digit_count = sum(1 for _y, height in group if height >= TOWER_DIGIT_MIN_HEIGHT)
        if dash_count < TOWER_DASH_MIN_COUNT or digit_count:
            continue
        y0 = min(y for y, _height in group)
        y1 = max(y + height for y, height in group)
        if best is None or dash_count > best[0]:
            best = (dash_count, y0, y1)
    if best is None:
        return None
    return best[1], best[2]


def _penalty_flags(gray, min_x):
    dark = (gray < TOWER_FLAG_DARK).astype(np.uint8)
    count, _labels, stats, _centroids = cv2.connectedComponentsWithStats(dark, connectivity=8)
    flags = []
    for index in range(1, count):
        x, y, width, height, _area = (int(value) for value in stats[index])
        if x < min_x:
            continue
        if width < TOWER_FLAG_MIN_WIDTH or width > TOWER_FLAG_MAX_WIDTH:
            continue
        if height < TOWER_FLAG_MIN_HEIGHT or height > TOWER_FLAG_MAX_HEIGHT:
            continue
        roi = gray[y:y + height, x:x + width]
        bright_fraction = float((roi > TOWER_FLAG_BRIGHT).mean())
        dark_fraction = float((roi < TOWER_FLAG_DARK).mean())
        if bright_fraction < TOWER_FLAG_BRIGHT_MIN or dark_fraction < TOWER_FLAG_DARK_MIN:
            continue
        flags.append((x, y, width, height))
    return flags


def _clip_box(image, x0, y0, x1, y1):
    height, width = image.shape[:2]
    x0 = max(0, x0)
    y0 = max(0, y0)
    x1 = min(width, x1)
    y1 = min(height, y1)
    if x1 <= x0 or y1 <= y0:
        return None
    return image[y0:y1, x0:x1]


def ocr_penalty_text(bgr, tesseract_path):
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    _threshold, ink = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    if float((ink > 0).mean()) < 0.5:
        ink = 255 - ink
    scaled = cv2.resize(
        ink, None,
        fx=TOWER_PENALTY_OCR_SCALE, fy=TOWER_PENALTY_OCR_SCALE, interpolation=cv2.INTER_CUBIC,
    )
    padded = cv2.copyMakeBorder(scaled, 24, 24, 24, 24, cv2.BORDER_CONSTANT, value=255)
    ok, encoded = cv2.imencode(".png", padded)
    if not ok:
        return ""
    result = subprocess.run(
        [
            tesseract_path, "stdin", "stdout", "--psm", "7", "--oem", "1",
            "-c", "tessedit_char_whitelist=0123456789sS",
        ],
        input=encoded.tobytes(), capture_output=True, check=False,
    )
    return "".join(result.stdout.decode("utf-8", errors="replace").split())


def player_penalty_seconds(bgr, read_text=None):
    """Return the penalty on the player's tower row.

    The player's interval is the dotted row. Other rows show a signed gap, so a
    badge beside another driver is ignored. None means the player row was not
    readable. 0 means that row is visible and has no penalty badge.
    """
    if bgr.size == 0:
        return None
    interval_width = max(1, int(round(bgr.shape[1] * TOWER_INTERVAL_WIDTH / TOWER_PENALTY_CROP_WIDTH)))
    interval_width = min(interval_width, bgr.shape[1])
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    player = _player_row_span(_interval_rows(gray[:, :interval_width]))
    if player is None:
        return None
    if read_text is None:
        tesseract_path = shutil.which("tesseract")
        read_text = (
            (lambda image, path=tesseract_path: ocr_penalty_text(image, path))
            if tesseract_path is not None
            else (lambda _image: "")
        )
    amounts = []
    saw_flag = False
    y0, y1 = player
    for x, y, width, height in _penalty_flags(gray, interval_width - TOWER_FLAG_ROW_SLOP_PX):
        centre = y + (height / 2)
        if centre < y0 - TOWER_FLAG_ROW_SLOP_PX or centre > y1 + TOWER_FLAG_ROW_SLOP_PX:
            continue
        saw_flag = True
        text_box = _clip_box(
            bgr,
            x + width + 1,
            y - TOWER_PENALTY_TEXT_PAD_PX,
            x + width + 1 + TOWER_PENALTY_TEXT_WIDTH,
            y + height + TOWER_PENALTY_TEXT_PAD_PX,
        )
        if text_box is None:
            continue
        seconds = parse_penalty_seconds(read_text(text_box))
        if seconds is not None:
            amounts.append(seconds)
    if not saw_flag:
        return 0
    if not amounts:
        return None
    return sum(dict.fromkeys(amounts))


def player_penalty_reader(video_path):
    """Return a function that reads the player's outstanding penalty at one time."""
    frame_width, frame_height, _duration = probe_video_geometry(video_path)
    crop = tower_penalty_crop_for_frame(frame_width, frame_height)

    def read(time_seconds, video=str(video_path), penalty_crop=crop):
        frame = read_crop_at_time(video, penalty_crop, time_seconds)
        return player_penalty_seconds(frame)

    return read


def pit_lane_visible_in_span(
    video_path,
    start_seconds,
    end_seconds,
    tesseract_path=None,
    step_seconds=PIT_LANE_SAMPLE_STEP_SECONDS,
):
    """True when the upper-middle PIT LANE stop box is readable in the span.

    Missing tesseract skips verification and returns True so time-based pit
    candidates stay available.
    """
    if end_seconds < start_seconds:
        return False
    resolved = tesseract_path or shutil.which("tesseract")
    if resolved is None:
        return True
    frame_width, frame_height, _duration = probe_video_geometry(video_path)
    crop = pit_lane_crop_for_frame(frame_width, frame_height)
    for sample_time in pit_lane_sample_times(start_seconds, end_seconds, step_seconds):
        if frame_shows_pit_lane(read_crop_at_time(video_path, crop, sample_time), resolved):
            return True
    return False


def choose_overlay_ocr_frames(bright_frames, limit):
    """Keep the newest frames, and when the window is long also sample earlier holds."""
    if limit <= 0 or len(bright_frames) <= limit:
        return list(bright_frames)
    if limit == OVERLAY_TIME_OCR_LIMIT:
        return bright_frames[-limit:]
    newest_count = min(OVERLAY_TIME_OCR_LIMIT, limit)
    newest = bright_frames[-newest_count:]
    earlier = bright_frames[:-newest_count]
    earlier_budget = limit - len(newest)
    if earlier_budget <= 0 or not earlier:
        return newest
    if len(earlier) <= earlier_budget:
        sampled_earlier = earlier
    else:
        step = len(earlier) / earlier_budget
        sampled_earlier = [earlier[min(len(earlier) - 1, int(index * step))] for index in range(earlier_budget)]
    return sampled_earlier + newest


def overlay_time_texts(raw_frames, crop, tesseract_path, limit=OVERLAY_TIME_OCR_LIMIT):
    crop_width, crop_height, _, _ = crop
    bright_frames = []
    for data in raw_frames:
        image = np.frombuffer(data, dtype=np.uint8).reshape((crop_height, crop_width, 3))
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        if int(np.count_nonzero(gray > OVERLAY_TIME_THRESHOLD)) < OVERLAY_TIME_INK_MIN:
            continue
        bright_frames.append(image.copy())
    chosen = choose_overlay_ocr_frames(bright_frames, limit)
    return [ocr_overlay_time(image, tesseract_path) for image in chosen]


def overlay_digit_mask(bgr):
    """White lap-time digits, with the panel to their right removed."""
    blue, green, red = cv2.split(bgr)
    peak = np.maximum(np.maximum(red, green), blue).astype(np.int16)
    floor = np.minimum(np.minimum(red, green), blue).astype(np.int16)
    mask = ((peak > OVERLAY_TIME_THRESHOLD) & ((peak - floor) < OVERLAY_DIGIT_CHROMA_MAX)).copy()
    columns = mask.sum(axis=0)
    seen = False
    gap = 0
    last = 0
    for index, count in enumerate(columns):
        if count >= OVERLAY_DIGIT_COLUMN_MIN:
            seen = True
            last = index
            gap = 0
            continue
        if not seen:
            continue
        gap += 1
        if gap > OVERLAY_DIGIT_PANEL_GAP:
            mask[:, last + 1:] = False
            break
    return mask


def digit_mask_difference(left, right):
    return int(np.logical_xor(left, right).sum())


def stable_frame_spans(sads, sad_max, hold_frames):
    """Return inclusive frame spans where successive masks stay within sad_max.

    `sads[i]` is the difference between frame i and frame i + 1. A span is kept
    when it covers at least hold_frames.
    """
    spans = []
    run_start = None
    last_frame = len(sads)

    def close(end_frame):
        nonlocal run_start
        if run_start is None:
            return
        if end_frame - run_start + 1 >= hold_frames:
            spans.append((run_start, end_frame))
        run_start = None

    for index, sad in enumerate(sads):
        if sad <= sad_max:
            if run_start is None:
                run_start = index
            continue
        close(index)
    close(last_frame)
    return spans


def harvest_is_ticking(sads, first, pause_start, sad_max, hold_frames):
    region = sads[first:pause_start]
    changes = sum(sad > sad_max for sad in region)
    return changes >= hold_frames


def clock_tick_bounds(frame_step_ms):
    return frame_step_ms * OVERLAY_PAUSE_TICK_EARLY, frame_step_ms * OVERLAY_PAUSE_TICK_LATE


def is_one_frame_clock_tick(previous_ms, current_ms, low_ms, high_ms):
    if previous_ms is None or current_ms is None:
        return False
    delta = current_ms - previous_ms
    return low_ms <= delta <= high_ms


def clock_glyph_patches(mask):
    columns = mask.sum(axis=0)
    spans = []
    start = None
    gap = 0
    last = None
    for index, count in enumerate(columns):
        if count >= OVERLAY_DIGIT_COLUMN_MIN:
            if start is None:
                start = index
            last = index
            gap = 0
            continue
        if start is None:
            continue
        gap += 1
        if gap >= OVERLAY_DIGIT_GLYPH_GAP:
            spans.append((start, last + 1))
            start = None
    if start is not None:
        spans.append((start, last + 1))
    patches = []
    for left, right in spans:
        width = right - left
        if width < OVERLAY_DIGIT_MIN_WIDTH or width > OVERLAY_DIGIT_MAX_WIDTH:
            continue
        patch = mask[:, left:right]
        rows = np.where(patch.any(axis=1))[0]
        if len(rows) < OVERLAY_DIGIT_MIN_HEIGHT:
            continue
        patches.append(patch[int(rows.min()):int(rows.max()) + 1])
    return patches


def normalize_clock_glyph(patch):
    image = patch.astype(np.uint8) * 255
    size = (OVERLAY_DIGIT_NORM_WIDTH, OVERLAY_DIGIT_NORM_HEIGHT)
    return cv2.resize(image, size, interpolation=cv2.INTER_AREA).astype(np.float32)


def overlay_clock_from_digits(digits):
    if len(digits) != OVERLAY_CLOCK_DIGITS:
        return None
    text = f"{digits[0]}:{digits[1]}{digits[2]}.{digits[3]}{digits[4]}{digits[5]}"
    if parse_overlay_clock(text) is None:
        return None
    return text


def read_clock_from_glyphs(patches, templates):
    """Read six lap-time digits by nearest glyph template.

    `templates` maps a digit character to its average normalised patch.
    """
    if len(patches) != OVERLAY_CLOCK_DIGITS or len(templates) < 2:
        return None
    digits = []
    for patch in patches:
        sample = normalize_clock_glyph(patch)
        scores = sorted(
            (float(np.abs(sample - average).mean()), character)
            for character, average in templates.items()
        )
        best_distance, best_digit = scores[0]
        second_distance = scores[1][0]
        if best_distance > OVERLAY_DIGIT_MATCH_MAX:
            return None
        if second_distance - best_distance < OVERLAY_DIGIT_MATCH_MARGIN:
            return None
        digits.append(best_digit)
    return overlay_clock_from_digits(digits)


def clock_digit_templates(frames, masks, times, pause_start, tesseract_path):
    first = max(0, pause_start - OVERLAY_PAUSE_HARVEST_FRAMES)
    if pause_start - first < 2:
        return None
    steps = [
        (times[index + 1] - times[index]) * 1000
        for index in range(first, pause_start - 1)
        if times[index + 1] > times[index]
    ]
    if not steps:
        return None
    low_ms, high_ms = clock_tick_bounds(statistics.median(steps))
    buckets = {}
    previous_ms = None
    for index in range(first, pause_start):
        parsed = parse_overlay_clock(ocr_overlay_time(frames[index], tesseract_path))
        if not is_one_frame_clock_tick(previous_ms, parsed, low_ms, high_ms):
            previous_ms = parsed if parsed is not None else previous_ms
            continue
        previous_ms = parsed
        digits = [character for character in overlay_clock_text(parsed) if character.isdigit()]
        patches = clock_glyph_patches(masks[index])
        if len(patches) != len(digits):
            continue
        for digit, patch in zip(digits, patches, strict=True):
            buckets.setdefault(digit, []).append(normalize_clock_glyph(patch))
    if len(buckets) < 2:
        return None
    return {digit: np.mean(patches, axis=0) for digit, patches in buckets.items()}


def read_paused_overlay_time(video_path, crop, end_seconds, tesseract_path):
    """Return the lap time the tower holds until the clock disappears.

    After the line the tower stops on the official time and stays on it until
    the block goes. A flash during that hold is not the clock advancing.
    Digit shapes come from the lap before the hold.
    """
    start = max(0.0, end_seconds - OVERLAY_PAUSE_LOOKBACK_SECONDS)
    raw_frames, times = read_span_crop(video_path, crop, start, end_seconds)
    if len(raw_frames) <= LAP_DIGIT_HOLD_FRAMES:
        return None
    width, height, _, _ = crop
    frames = []
    for data in raw_frames:
        frames.append(np.frombuffer(data, dtype=np.uint8).reshape((height, width, 3)).copy())
    masks = [overlay_digit_mask(frame) for frame in frames]
    sads = [digit_mask_difference(left, right) for left, right in zip(masks, masks[1:])]
    spans = stable_frame_spans(sads, OVERLAY_PAUSE_SAD_MAX, LAP_DIGIT_HOLD_FRAMES)
    for pause_start, pause_end in reversed(spans):
        harvest_start = max(0, pause_start - OVERLAY_PAUSE_HARVEST_FRAMES)
        if not harvest_is_ticking(sads, harvest_start, pause_start, OVERLAY_PAUSE_SAD_MAX, LAP_DIGIT_HOLD_FRAMES):
            continue
        templates = clock_digit_templates(frames, masks, times, pause_start, tesseract_path)
        if templates is None:
            continue
        reading = read_clock_from_glyphs(clock_glyph_patches(masks[pause_end]), templates)
        if reading is not None:
            return reading
    return None


def ends_at_overlay_finish(end_seconds, finish_times):
    return any(abs(end_seconds - finish) <= LAP_TIME_MATCH_EPSILON_SECONDS for finish in finish_times)


def hot_lap_overlay_label(
    video_path, crop, end_seconds, video_ms, tesseract_path, allow_held, match_ms, lookback_seconds, finish_times,
):
    if ends_at_overlay_finish(end_seconds, finish_times):
        return read_paused_overlay_time(video_path, crop, end_seconds, tesseract_path)
    return official_hot_lap_label(
        video_path, crop, end_seconds, video_ms, tesseract_path, allow_held, match_ms, lookback_seconds,
    )


def apply_overlay_labels(entries, labels):
    """Use a tower reading when one exists. A missing finish time is not the wall gap."""
    merged = []
    for label, start in entries:
        if start in labels:
            merged.append((labels[start], start))
            continue
        if label is None:
            continue
        merged.append((label, start))
    return merged


def official_hot_lap_label(
    video_path,
    crop,
    end_seconds,
    video_ms,
    tesseract_path,
    allow_held=True,
    match_ms=None,
    lookback_seconds=OVERLAY_TIME_LOOKBACK_SECONDS,
):
    match_target = video_ms if match_ms is None else match_ms
    window_start = max(0.0, end_seconds - lookback_seconds)
    window_end = end_seconds + OVERLAY_TIME_LOOKAHEAD_SECONDS
    raw_frames, _times = read_span_crop(video_path, crop, window_start, window_end)
    ocr_limit = (
        OVERLAY_TIME_PAUSE_OCR_LIMIT
        if lookback_seconds > OVERLAY_TIME_LOOKBACK_SECONDS
        else OVERLAY_TIME_OCR_LIMIT
    )
    texts = overlay_time_texts(raw_frames, crop, tesseract_path, ocr_limit)
    return choose_official_hot_lap_time(texts, match_target, allow_held)


def with_overlay_hot_lap_times(
    video_path,
    entries,
    spans,
    crop,
    progress=None,
    unheld_starts=(),
    match_ms_by_start=None,
    lookback_by_start=None,
    finish_times=(),
):
    """Replace each span's label with the overlay lap time read at its end.

    Spans whose start is in `unheld_starts` only take an overlay read that
    agrees with the video gap, never one the overlay held from earlier.
    """
    tesseract_path = shutil.which("tesseract")
    if tesseract_path is None or not spans:
        return entries
    match_ms_by_start = match_ms_by_start or {}
    lookback_by_start = lookback_by_start or {}
    jobs = [
        lambda start=start, end=end, video_ms=video_ms: (
            start,
            hot_lap_overlay_label(
                video_path,
                crop,
                end,
                video_ms,
                tesseract_path,
                start not in unheld_starts,
                match_ms_by_start.get(start),
                lookback_by_start.get(start, OVERLAY_TIME_LOOKBACK_SECONDS),
                finish_times,
            ),
        )
        for start, end, video_ms in spans
    ]
    labels = {
        start: label
        for start, label in map_refinements(jobs, progress, "Reading lap times")
        if label is not None
    }
    return apply_overlay_labels(entries, labels)


def in_lap_in_bracket(video_path, bracket, crop):
    previous_time, short_time = bracket
    raw_frames, times = read_span_crop(video_path, crop, previous_time, short_time)
    states = timer_states_from_raw(raw_frames, crop)
    return timer_restart_time(zip(times, states, strict=True))


def kept_times(starts, duration):
    kept = []
    for start in starts:
        if start is None or start < 0:
            continue
        if duration is not None and start > duration:
            continue
        kept.append(start)
    kept.sort()
    return kept


def map_refinements(jobs, progress, stage="Finding lap changes"):
    job_count = len(jobs)
    if job_count == 0:
        return []
    done_count = 0
    done_lock = threading.Lock()

    def run_one(job):
        nonlocal done_count
        result = job()
        with done_lock:
            done_count += 1
            if progress is not None:
                progress(index_progress_message(done_count, job_count, stage))
        return result

    with concurrent.futures.ThreadPoolExecutor(max_workers=LAP_REFINE_WORKERS) as executor:
        futures = [executor.submit(run_one, job) for job in jobs]
        return [future.result() for future in futures]


def counter_crop_for_frame(frame_width, frame_height):
    x = scale_reference_px(RACE_COUNTER_X, frame_width, REFERENCE_FRAME_WIDTH)
    y = scale_reference_px(RACE_COUNTER_Y, frame_height, REFERENCE_FRAME_HEIGHT)
    width = even_length(scale_reference_px(RACE_COUNTER_WIDTH, frame_width, REFERENCE_FRAME_WIDTH))
    height = even_length(scale_reference_px(RACE_COUNTER_HEIGHT, frame_height, REFERENCE_FRAME_HEIGHT))
    return width, height, x, y


def quali_boxes_in_counter_crop(frame_width, frame_height):
    _width, _height, origin_x, origin_y = counter_crop_for_frame(frame_width, frame_height)
    lap_x = scale_reference_px(LAP_CROP_X, frame_width, REFERENCE_FRAME_WIDTH)
    lap_y = scale_reference_px(LAP_CROP_Y, frame_height, REFERENCE_FRAME_HEIGHT)

    def box(x, y, width, height):
        return (
            lap_x + scale_reference_px(x, frame_width, REFERENCE_FRAME_WIDTH) - origin_x,
            lap_y + scale_reference_px(y, frame_height, REFERENCE_FRAME_HEIGHT) - origin_y,
            scale_reference_px(width, frame_width, REFERENCE_FRAME_WIDTH),
            scale_reference_px(height, frame_height, REFERENCE_FRAME_HEIGHT),
        )

    letter_box = box(LAP_LETTER_X, LAP_LETTER_Y, LAP_LETTER_WIDTH, LAP_LETTER_HEIGHT)
    digit_box = box(LAP_DIGIT_X, LAP_DIGIT_Y, LAP_DIGIT_WIDTH, LAP_DIGIT_HEIGHT)
    if letter_box[0] < 0 or digit_box[0] < 0:
        raise ValueError("race counter crop does not cover the qualifying lap label")
    return letter_box, digit_box


def race_digit_template(digit):
    return RACE_DIGIT_TEMPLATES[digit]


def race_digit_canvas(patch):
    height, width = patch.shape
    canvas = np.zeros((RACE_DIGIT_CANVAS_HEIGHT, RACE_DIGIT_CANVAS_WIDTH), dtype=bool)
    y0 = max(0, (RACE_DIGIT_CANVAS_HEIGHT - height) // 2)
    x0 = max(0, (RACE_DIGIT_CANVAS_WIDTH - width) // 2)
    copy_height = min(height, RACE_DIGIT_CANVAS_HEIGHT)
    copy_width = min(width, RACE_DIGIT_CANVAS_WIDTH)
    canvas[y0:y0 + copy_height, x0:x0 + copy_width] = patch[:copy_height, :copy_width]
    return canvas


def match_race_digit(canvas):
    best_digit = None
    best_distance = RACE_DIGIT_CANVAS_HEIGHT * RACE_DIGIT_CANVAS_WIDTH
    second_distance = best_distance
    for digit, template in RACE_DIGIT_TEMPLATES.items():
        distance = int(np.count_nonzero(canvas != template))
        if distance < best_distance:
            second_distance = best_distance
            best_distance = distance
            best_digit = digit
        elif distance < second_distance:
            second_distance = distance
    is_close = best_distance <= RACE_DIGIT_MATCH_MAX_DISTANCE
    has_margin = second_distance >= best_distance + RACE_DIGIT_MATCH_MARGIN
    if is_close and has_margin:
        return best_digit
    return None


def race_components(gray):
    ink = (gray > RACE_INK_THRESHOLD).astype(np.uint8)
    count, _labels, stats, _centroids = cv2.connectedComponentsWithStats(ink, 8)
    components = []
    image_height, image_width = gray.shape
    for index in range(1, count):
        x, y, width, height, area = (int(value) for value in stats[index])
        touches_border = (
            x <= 0 or y <= 0 or x + width >= image_width or y + height >= image_height
        )
        if area < RACE_COMPONENT_MIN_AREA or touches_border:
            continue
        patch = gray[y:y + height, x:x + width] > RACE_INK_THRESHOLD
        components.append((x, y, width, height, area, patch))
    return components


def is_race_lap_glyph(component):
    _x, _y, width, height, _area, _patch = component
    return (
        height >= RACE_DIGIT_MIN_HEIGHT
        and RACE_DIGIT_MIN_WIDTH <= width <= RACE_DIGIT_MAX_WIDTH
    )


def race_digit_groups(digits):
    groups = []
    current = []
    for digit in sorted(digits, key=lambda item: item[0]):
        if not current:
            current.append(digit)
            continue
        previous = current[-1]
        gap = digit[0] - (previous[0] + previous[2])
        if 0 <= gap <= RACE_DIGIT_GAP_MAX and len(current) < 2:
            current.append(digit)
            continue
        groups.append(current)
        current = [digit]
    if current:
        groups.append(current)
    return groups


def has_race_total(gray, group):
    right = group[-1][0] + group[-1][2]
    slash = gray[:, right + 1:right + 1 + RACE_SLASH_ZONE_WIDTH]
    if slash.size == 0:
        return False
    slash_ink = int(np.count_nonzero(slash > RACE_INK_THRESHOLD))
    if slash_ink < RACE_SLASH_INK_MIN or slash_ink > RACE_SLASH_INK_MAX:
        return False
    total_start = right + 1 + RACE_SLASH_ZONE_WIDTH
    total = gray[:, total_start:total_start + RACE_TOTAL_LOOKAHEAD]
    if total.size == 0:
        return False
    return int(np.count_nonzero(total > RACE_INK_THRESHOLD)) >= RACE_TOTAL_INK_MIN


def race_lap_number_from_digits(digits):
    matched = []
    for _x, _y, _width, _height, _area, patch in digits:
        digit = match_race_digit(race_digit_canvas(patch))
        if digit is None:
            return None
        matched.append(digit)
    if len(matched) == 1:
        number = matched[0]
    else:
        number = matched[0] * 10 + matched[1]
    if number <= 0 or number > RACE_LAP_NUMBER_MAX:
        return None
    return number


def read_race_lap_number(gray, components):
    digits = [component for component in components if is_race_lap_glyph(component)]
    groups = race_digit_groups(digits)
    groups.sort(key=len, reverse=True)
    for group in groups:
        if not has_race_total(gray, group):
            continue
        number = race_lap_number_from_digits(group)
        if number is not None:
            return number
    return None


def is_formation_banner(gray):
    ink = gray > RACE_INK_THRESHOLD
    count = int(np.count_nonzero(ink))
    if count < RACE_FORMATION_INK_MIN or count > RACE_FORMATION_INK_MAX:
        return False
    rows, columns = np.where(ink)
    if len(columns) == 0:
        return False
    width = int(columns.max() - columns.min() + 1)
    height = int(rows.max() - rows.min() + 1)
    has_banner_shape = (
        width >= RACE_FORMATION_MIN_WIDTH
        and RACE_FORMATION_MIN_HEIGHT <= height <= RACE_FORMATION_MAX_HEIGHT
    )
    return has_banner_shape


def read_race_counter(gray):
    """Return ("lap", number), ("formation",), or None for one counter crop."""
    if gray.ndim != 2:
        raise ValueError("race counter expects a grayscale crop")
    components = race_components(gray)
    number = read_race_lap_number(gray, components)
    if number is not None:
        return (RACE_LAP_KIND, number)
    if is_formation_banner(gray):
        return (RACE_FORMATION_KIND,)
    return None


def is_race_session(samples):
    lap_reads = 0
    for _time_seconds, reading in samples:
        if reading is not None and reading[0] == RACE_LAP_KIND:
            lap_reads += 1
    return lap_reads >= RACE_MIN_LAP_READS


def race_reading_value(reading):
    if reading is None:
        return None
    if reading[0] == RACE_FORMATION_KIND:
        return RACE_FORMATION_KIND
    return reading[1]


def race_change_brackets(samples):
    """Return spans that can contain a formation start or a new race lap."""
    brackets = []
    highest = 0
    formation_seen = False
    last_value_time = None
    previous_time = None
    for time_seconds, reading in samples:
        value = race_reading_value(reading)
        if value is None:
            previous_time = time_seconds
            continue
        if value == RACE_FORMATION_KIND:
            if not formation_seen and highest == 0:
                if last_value_time is not None:
                    start = last_value_time
                elif previous_time is not None:
                    start = previous_time
                else:
                    start = time_seconds
                brackets.append((start, time_seconds, highest, formation_seen))
                formation_seen = True
            last_value_time = time_seconds
            continue
        if value > highest:
            if last_value_time is not None:
                start = last_value_time
            elif previous_time is not None:
                start = previous_time
            else:
                start = time_seconds
            brackets.append((start, time_seconds, highest, formation_seen))
            highest = value
        if value >= highest:
            last_value_time = time_seconds
    return brackets


def advancing_race_holds(frames, highest, formation_seen):
    """Return the first held time of formation, then each new lap number."""
    events = []
    run_value = None
    run_length = 0
    run_start = None
    for time_seconds, reading in frames:
        value = race_reading_value(reading)
        if value != run_value:
            run_value = value
            run_length = 0
            run_start = time_seconds
        if value is None:
            continue
        run_length += 1
        if run_length != LAP_DIGIT_HOLD_FRAMES:
            continue
        if value == RACE_FORMATION_KIND:
            if not formation_seen and highest == 0:
                events.append((run_start, RACE_FORMATION_KIND))
                formation_seen = True
            continue
        if value > highest:
            events.append((run_start, value))
            highest = value
    return events


def merge_race_events(groups):
    merged = []
    highest = 0
    formation_seen = False
    for events in groups:
        for time_seconds, kind in events:
            if kind == RACE_FORMATION_KIND:
                if not formation_seen and highest == 0:
                    merged.append((time_seconds, kind))
                    formation_seen = True
                continue
            if kind > highest:
                merged.append((time_seconds, kind))
                highest = kind
    return merged


def running_clock_time(frames):
    """Return when a dashed clock becomes a running short clock and holds."""
    seen_dashes = False
    run_length = 0
    run_start = None
    for time_seconds, state in frames:
        if state == "dashes":
            seen_dashes = True
            run_length = 0
            continue
        if not seen_dashes or state != "short":
            run_length = 0
            continue
        if run_length == 0:
            run_start = time_seconds
        run_length += 1
        if run_length == LAP_DIGIT_HOLD_FRAMES:
            return run_start
    return None


def race_lights_out_time(video_path, counter_time, crop):
    raw_frames, times = read_span_crop(
        video_path, crop, counter_time, counter_time + RACE_LIGHTS_LOOKAHEAD_SECONDS,
    )
    states = timer_states_from_raw(raw_frames, crop)
    return running_clock_time(zip(times, states, strict=True))


def default_mask_path():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "mask.png")


def load_red_mask(frame_width, frame_height, mask_path, penalty_radius_px=RED_NEARBY_PENALTY_RADIUS_PX):
    mask = cv2.imread(mask_path, cv2.IMREAD_GRAYSCALE)
    if mask is None:
        return None, None
    resized_mask = cv2.resize(mask, (frame_width, frame_height), interpolation=cv2.INTER_NEAREST)
    _, binary_mask = cv2.threshold(resized_mask, 127, 255, cv2.THRESH_BINARY)
    mask_pixels = binary_mask > 0
    if not np.any(mask_pixels):
        return None, None
    kernel_size = max(3, (2 * penalty_radius_px) + 1)
    penalty_kernel = np.ones((kernel_size, kernel_size), dtype=np.uint8)
    dilated_mask = cv2.dilate(binary_mask, penalty_kernel, iterations=1) > 0
    nearby_pixels = np.logical_and(dilated_mask, np.logical_not(mask_pixels))
    if not np.any(nearby_pixels):
        nearby_pixels = None
    return mask_pixels, nearby_pixels


def red_frame_score(frame, mask_pixels, nearby_pixels, penalty_weight=RED_NEARBY_PENALTY_WEIGHT):
    if mask_pixels is None or not np.any(mask_pixels):
        return -1.0
    rgb_frame = frame.astype(np.float32) / 255.0
    red_channel = rgb_frame[:, :, 2]
    green_channel = rgb_frame[:, :, 1]
    blue_channel = rgb_frame[:, :, 0]
    distance_to_red = np.sqrt((1.0 - red_channel) ** 2 + green_channel ** 2 + blue_channel ** 2)
    closeness_to_red = 1.0 - (distance_to_red / np.sqrt(3.0))
    red_dominance = np.clip(red_channel - np.maximum(green_channel, blue_channel), 0.0, 1.0)
    combined_score = (RED_SCORE_CLOSENESS_WEIGHT * closeness_to_red) + (RED_SCORE_DOMINANCE_WEIGHT * red_dominance)
    in_mask_score = float(np.mean(combined_score[mask_pixels]))
    nearby_penalty_score = 0.0
    if nearby_pixels is not None and np.any(nearby_pixels):
        nearby_penalty_score = float(np.mean(red_dominance[nearby_pixels]))
    final_score = in_mask_score - (penalty_weight * nearby_penalty_score)
    return float(np.clip(final_score, -1.0, 1.0))


def is_significant_red_drop(score, peak_score):
    return (
        score <= peak_score * RED_DROP_RATIO
        and (peak_score - score) >= RED_DROP_ABSOLUTE
    )


def red_light_drop(scores):
    """Return (last lit index, first drop index) for scores that start at the peak.

    The first drop index is None until the drop holds for RED_DROP_HOLD_FRAMES.
    Without that hold, the last lit index stays on the peak.
    """
    if len(scores) < 2:
        return 0, None
    peak_score = scores[0]
    last_lit = 0
    drop_streak = 0
    first_drop = None
    for index, score in enumerate(scores[1:], start=1):
        if is_significant_red_drop(score, peak_score):
            if drop_streak == 0:
                first_drop = index
            drop_streak += 1
            if drop_streak >= RED_DROP_HOLD_FRAMES:
                return last_lit, first_drop
            continue
        drop_streak = 0
        first_drop = None
        last_lit = index
    return 0, None


def red_light_search_span(counter_time, clock_start):
    """Return the short span to score, ending just after the race clock starts."""
    if clock_start is not None and clock_start > counter_time:
        return (
            max(0.0, clock_start - RED_LIGHT_LOOKBACK_SECONDS),
            clock_start + RED_LIGHT_AFTER_SECONDS,
        )
    return counter_time, counter_time + RACE_LIGHTS_LOOKAHEAD_SECONDS


def last_red_light_frame(video_path, start_seconds, end_seconds, mask_path, progress=None):
    """Return the last frame index where the five start lights are still lit."""
    capture = cv2.VideoCapture(video_path)
    if not capture.isOpened():
        raise ValueError(f"Cannot open video file: {video_path}")
    try:
        fps = capture.get(cv2.CAP_PROP_FPS)
        frame_width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
        frame_height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
        total_frames = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
        if fps <= 0 or total_frames <= 0:
            return None
        mask_pixels, nearby_pixels = load_red_mask(frame_width, frame_height, mask_path)
        if mask_pixels is None:
            return None
        start_frame = min(total_frames, max(0, int(round(start_seconds * fps))))
        end_frame = min(total_frames, max(start_frame + 1, int(round(end_seconds * fps))))
        if not capture.set(cv2.CAP_PROP_POS_FRAMES, start_frame):
            return None
        scores = []
        frame_numbers = []
        frame_count = end_frame - start_frame
        if progress is not None:
            progress(index_progress_message(0, frame_count, "Finding the red lights"))
        for offset, frame_number in enumerate(range(start_frame, end_frame), start=1):
            read_ok, frame = capture.read()
            if not read_ok:
                break
            scores.append(red_frame_score(frame, mask_pixels, nearby_pixels))
            frame_numbers.append(frame_number)
            if progress is not None and (offset % 30 == 0 or offset == frame_count):
                progress(index_progress_message(offset, frame_count, "Finding the red lights"))
        if not scores:
            return None
        peak_index = max(range(len(scores)), key=lambda index: scores[index])
        last_lit, _first_drop = red_light_drop(scores[peak_index:])
        return frame_numbers[peak_index + last_lit], fps
    finally:
        capture.release()


def last_red_light_time(video_path, start_seconds, end_seconds, mask_path, progress=None):
    found = last_red_light_frame(video_path, start_seconds, end_seconds, mask_path, progress)
    if found is None:
        return None
    frame_number, fps = found
    if fps <= 0:
        return None
    return frame_number / fps


def shift_race_start_to_lights_out(video_path, events, timer_crop, mask_path=None, progress=None):
    if mask_path is None:
        mask_path = default_mask_path()
    shifted = []
    for time_seconds, kind in events:
        if kind != 1:
            shifted.append((time_seconds, kind))
            continue
        clock_start = race_lights_out_time(video_path, time_seconds, timer_crop)
        search_start, search_end = red_light_search_span(time_seconds, clock_start)
        red_time = last_red_light_time(video_path, search_start, search_end, mask_path, progress)
        if red_time is not None:
            time_seconds = red_time
        elif clock_start is not None and clock_start > time_seconds:
            time_seconds = clock_start
        shifted.append((time_seconds, kind))
    return shifted


def lights_search_window(events):
    """Return (formation_time, lap_one_time) when both ends of the grid exist."""
    formation_time = None
    lap_one_time = None
    for time_seconds, kind in events:
        if kind == RACE_FORMATION_KIND and formation_time is None:
            formation_time = time_seconds
        elif kind == 1 and lap_one_time is None:
            lap_one_time = time_seconds
    if formation_time is None or lap_one_time is None:
        return None
    if lap_one_time <= formation_time:
        return None
    return formation_time, lap_one_time


def race_lap_name(kind):
    if kind in (RACE_FORMATION_KIND, RACE_COOLDOWN_KIND):
        return kind
    return f"lap {kind:>2}"


class RaceLapRow(NamedTuple):
    name: str
    lap_time: str
    start: float
    end: float | None


def race_lap_rows(events, finish_end=None):
    """Return (name, lap time, start, end) for the formation lap and each race lap.

    `finish_end` is when the final lap's clock last ran. The lap before the
    cool down ends there instead of at the cool down event.
    """
    rows = []
    for index, (time_seconds, kind) in enumerate(events):
        end = None
        for later_time, later_kind in events[index + 1:]:
            if later_kind != RACE_FORMATION_KIND:
                end = later_time
                if later_kind == RACE_COOLDOWN_KIND and finish_end is not None:
                    end = finish_end
                break
        if kind in (RACE_FORMATION_KIND, RACE_COOLDOWN_KIND) or end is None:
            rows.append(RaceLapRow(race_lap_name(kind), "", time_seconds, end))
            continue
        duration_ms = int(round(end * 1000)) - int(round(time_seconds * 1000))
        lap_time = format_clock_milliseconds(duration_ms) if duration_ms > 0 else ""
        rows.append(RaceLapRow(race_lap_name(kind), lap_time, time_seconds, end))
    return rows


def colour_fastest_race_lap(line, lap_time, fastest_milliseconds):
    if not lap_time or fastest_milliseconds is None:
        return line
    if lap_time_milliseconds(lap_time) != fastest_milliseconds:
        return line
    return f"{FASTEST_HOT_LAP_COLOUR}{line}{ANSI_RESET}"


def format_race_lap_report(rows):
    named = [(name, lap_time, start) for name, lap_time, start, _end in rows]
    if not named:
        return []
    name_width = max(len(name) for name, _lap_time, _start in named)
    time_width = LAP_TIME_COLUMN_MIN_WIDTH
    minute_width = 0
    seconds_width = 0
    lap_milliseconds = []
    for _name, lap_time, start_seconds in named:
        time_width = max(time_width, len(lap_time))
        minutes, _seconds, _milliseconds, seconds_text = _time_index_parts(start_seconds)
        minute_width = max(minute_width, len(str(minutes)))
        seconds_width = max(seconds_width, len(seconds_text))
        if lap_time:
            lap_milliseconds.append(lap_time_milliseconds(lap_time))
    fastest = min(lap_milliseconds) if lap_milliseconds else None
    gap = LAP_REPORT_COLUMN_GAP
    lines = []
    for name, lap_time, start_seconds in named:
        line = (
            f"{name:<{name_width}}{gap}{lap_time:<{time_width}}{gap}"
            f"{format_time_index(start_seconds, minute_width, seconds_width)}"
        )
        lines.append(colour_fastest_race_lap(line, lap_time, fastest))
    return lines


def race_readings_from_raw(raw_frames, crop):
    crop_width, crop_height, _, _ = crop
    readings = []
    for index, data in enumerate(raw_frames):
        image = np.frombuffer(data, dtype=np.uint8).reshape((crop_height, crop_width, 3))
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        readings.append(read_race_counter(gray))
        raw_frames[index] = None
    return readings


def refine_race_bracket(video_path, bracket, crop):
    start, end, highest, formation_seen = bracket
    if end < start:
        return []
    raw_frames, times = read_span_crop(
        video_path, crop, start, end + RACE_REFINE_TAIL_SECONDS,
    )
    readings = race_readings_from_raw(raw_frames, crop)
    return advancing_race_holds(zip(times, readings, strict=True), highest, formation_seen)


def final_lap_may_hold(final_ms, other_lap_ms):
    """Trust a held overlay on the final lap only when its video gap runs long.

    A clock that ran up to the finish leaves a race-length gap, so a held read
    there is an OCR slip such as a 9 read as 3. A finish screen that froze the
    clock stretches the gap well past the race's usual lap.
    """
    if not other_lap_ms:
        return True
    return final_ms - statistics.median(other_lap_ms) > RACE_FINISH_HOLD_MIN_EXCESS_MS


def pause_split_lap_starts(timed_laps, typical_ms):
    """Return starts of a long+short pair whose gaps sum to about two race laps.

    A warning/resume freezes the overlay and shifts the lap-counter boundary, so
    one racing lap looks long and the next looks short. Real pit stops are only
    long on one side, so their pair sum stays well above two race laps.
    """
    pause_starts = set()
    for index in range(len(timed_laps) - 1):
        start_a, _end_a, ms_a = timed_laps[index]
        start_b, _end_b, ms_b = timed_laps[index + 1]
        if ms_a < typical_ms + RACE_PAUSE_EXCESS_MS:
            continue
        if ms_b > typical_ms - RACE_PAUSE_EXCESS_MS:
            continue
        if abs((ms_a + ms_b) - (2 * typical_ms)) > RACE_PAUSE_PAIR_TOLERANCE_MS:
            continue
        pause_starts.add(start_a)
        pause_starts.add(start_b)
    return pause_starts


def accept_pause_overlay_time(label, typical_ms):
    """Keep a pause-window overlay read only when it still looks like race pace."""
    if label is None:
        return False
    official_ms = lap_time_milliseconds(label)
    if official_ms - typical_ms > RACE_PAUSE_EXCESS_MS:
        return False
    if typical_ms - official_ms > RACE_PAUSE_MAX_FASTER_MS:
        return False
    return True


def apply_official_race_times(video_path, rows, crop, progress=None):
    final_start = None
    for row, following in zip(rows, rows[1:]):
        if following.name == RACE_COOLDOWN_KIND:
            final_start = row.start
    timed = [
        (row.start, row.end, int(round(row.end * 1000)) - int(round(row.start * 1000)))
        for row in rows
        if row.lap_time and row.end is not None
    ]
    if not timed:
        return rows
    other_lap_ms = [video_ms for start, _end, video_ms in timed if start != final_start]
    unheld_starts = {
        start
        for start, _end, video_ms in timed
        if start == final_start and not final_lap_may_hold(video_ms, other_lap_ms)
    }
    match_ms_by_start = {}
    lookback_by_start = {}
    pause_starts = set()
    typical_ms = statistics.median(other_lap_ms) if other_lap_ms else None
    if typical_ms is not None:
        pause_starts = pause_split_lap_starts(timed, typical_ms)
        for start in pause_starts:
            match_ms_by_start[start] = typical_ms
            lookback_by_start[start] = OVERLAY_TIME_PAUSE_LOOKBACK_SECONDS
    labelled = with_overlay_hot_lap_times(
        video_path,
        [(row.lap_time, row.start) for row in rows if row.end is not None and row.lap_time],
        timed,
        crop,
        progress,
        unheld_starts,
        match_ms_by_start,
        lookback_by_start,
    )
    official = {start: label for label, start in labelled if label is not None}
    if typical_ms is not None:
        typical_label = format_clock_milliseconds(int(round(typical_ms)))
        for start in pause_starts:
            label = official.get(start)
            if accept_pause_overlay_time(label, typical_ms):
                continue
            official[start] = typical_label
    return [row._replace(lap_time=official.get(row.start, row.lap_time)) for row in rows]


def cool_down_time(frames):
    """Return the first held frame after the lap clock leaves.

    `frames` are (time_seconds, timer_state). The clock has to have been
    running, then stay off for LAP_DIGIT_HOLD_FRAMES.
    """
    seen_clock = False
    run_length = 0
    run_start = None
    for time_seconds, state in frames:
        if state in RUNNING_LAP_CLOCK_STATES:
            seen_clock = True
            run_length = 0
            run_start = None
            continue
        if not seen_clock:
            continue
        if run_length == 0:
            run_start = time_seconds
        run_length += 1
        if run_length >= LAP_DIGIT_HOLD_FRAMES:
            return run_start
    return None


def cool_down_bracket(timer_samples, earliest):
    """Return the span from the last running lap clock to the sample after it.

    The finish is the first time after `earliest` that the clock leaves and
    stays gone for RACE_FINISH_GONE_SECONDS, or through the end of the
    recording. A shorter gap the clock comes back from is not the finish, and
    post-race HUD that looks like a clock later on does not move it.

    Coarse session samples can skip the whole absence. A gap of at least
    RACE_FINISH_GONE_SECONDS between the last running clock and the next
    non-running sample is treated as that finish, so a later penalty banner
    that looks like a lap clock cannot pull the bracket forward.
    """
    last_clock = None
    departed = None
    for time_seconds, state in timer_samples:
        if state in RUNNING_LAP_CLOCK_STATES:
            if departed is not None and time_seconds - departed >= RACE_FINISH_GONE_SECONDS:
                return last_clock, departed
            last_clock = time_seconds
            departed = None
            continue
        if last_clock is None or last_clock < earliest:
            continue
        if departed is None:
            departed = time_seconds
            if departed - last_clock >= RACE_FINISH_GONE_SECONDS:
                return last_clock, departed
    if departed is None:
        return None
    return last_clock, departed


class RaceFinish(NamedTuple):
    lap_end: float
    cool_down: float


def refine_overlay_finish(video_path, bracket, crop):
    start, end = bracket
    if end <= start:
        return None
    raw_frames, times = read_span_crop(
        video_path, crop, start, end + OVERLAY_FINISH_PADDING_SECONDS,
    )
    states = timer_states_from_raw(raw_frames, crop)
    finish = race_finish(zip(times, states, strict=True))
    if finish is None:
        return start
    return finish.lap_end


def overlay_finish_times(video_path, timer_samples, digit_samples, timer_crop, duration, progress):
    brackets = overlay_gone_finish_brackets(timer_samples, digit_samples)
    jobs = [
        lambda bracket=bracket: refine_overlay_finish(video_path, bracket, timer_crop)
        for bracket in brackets
    ]
    return kept_times(map_refinements(jobs, progress, "Finding the finish"), duration)


def race_finish(frames):
    """Return when the final lap's clock last ran and when it was first gone.

    The lap ends on the frame before the clock leaves, or before the finish
    screen restarts it long to short, whichever comes first.
    """
    frames = list(frames)
    cool_down = cool_down_time(frames)
    if cool_down is None:
        return None
    restart = timer_restart_time(frames)
    boundary = cool_down if restart is None else min(restart, cool_down)
    lap_end = max(
        (time_seconds for time_seconds, _state in frames if time_seconds < boundary),
        default=boundary,
    )
    return RaceFinish(lap_end, cool_down)


def race_finish_refine_bracket(bracket, earliest):
    """Widen a coarse cool-down bracket so refine can see the true finish.

    Session timer samples are sparse. A post-race penalty banner that looks
    like a lap clock can push the bracket a few seconds past the finish, so
    refine starts earlier — back to `earliest` at most.
    """
    start, end = bracket
    return max(earliest, start - RACE_FINISH_REFINE_LOOKBACK_SECONDS), end


def refine_race_finish(video_path, bracket, crop):
    start, end = bracket
    if end <= start:
        return None
    raw_frames, times = read_span_crop(video_path, crop, start, end)
    states = timer_states_from_raw(raw_frames, crop)
    return race_finish(zip(times, states, strict=True))


def with_cool_down(events, cool_down_at):
    if cool_down_at is None or not events:
        return events
    if cool_down_at <= events[-1][0]:
        return events
    return events + [(cool_down_at, RACE_COOLDOWN_KIND)]


class LapSessionSamples(NamedTuple):
    duration: float
    counter_crop: tuple
    timer_crop: tuple
    overlay_crop: tuple
    letter_box: tuple
    digit_box: tuple
    digit_samples: list
    timer_samples: list
    race_samples: list


def race_rows_from_samples(video_path, samples, progress=None):
    timer_crop = samples.timer_crop
    brackets = race_change_brackets(samples.race_samples)
    jobs = [
        lambda bracket=bracket: refine_race_bracket(video_path, bracket, samples.counter_crop)
        for bracket in brackets
    ]
    events = merge_race_events(map_refinements(jobs, progress, "Finding lap changes"))
    events = shift_race_start_to_lights_out(video_path, events, timer_crop, progress=progress)
    events = [
        (time_seconds, kind)
        for time_seconds, kind in events
        if 0 <= time_seconds <= samples.duration
    ]
    final_laps = [time_seconds for time_seconds, kind in events if isinstance(kind, int)]
    finish = None
    if final_laps:
        if progress is not None:
            progress(index_progress_message(0, None, "Finding cool down"))
        earliest = final_laps[-1]
        bracket = cool_down_bracket(samples.timer_samples, earliest)
        if bracket is not None:
            finish = refine_race_finish(
                video_path,
                race_finish_refine_bracket(bracket, earliest),
                timer_crop,
            )
        events = with_cool_down(events, finish.cool_down if finish else None)
    rows = race_lap_rows(events, finish.lap_end if finish else None)
    return apply_official_race_times(video_path, rows, samples.overlay_crop, progress)


def index_race_from_samples(video_path, samples, progress=None):
    rows = race_rows_from_samples(video_path, samples, progress)
    starts = [start for _name, _lap_time, start, _end in rows]
    return starts, format_race_lap_report(rows)


def read_lap_session_samples(video_path, progress=None):
    frame_width, frame_height, duration = probe_video_geometry(video_path)
    counter_crop = counter_crop_for_frame(frame_width, frame_height)
    timer_crop = timer_crop_for_frame(frame_width, frame_height)
    overlay_crop = overlay_time_crop_for_frame(frame_width, frame_height)
    letter_box, digit_box = quali_boxes_in_counter_crop(frame_width, frame_height)
    keyframe_count = count_keyframes(video_path)
    digit_samples, timer_samples, race_samples = read_hud_keyframe_samples(
        video_path, counter_crop, timer_crop, letter_box, digit_box, progress, keyframe_count,
    )
    return LapSessionSamples(
        duration, counter_crop, timer_crop, overlay_crop, letter_box, digit_box,
        digit_samples, timer_samples, race_samples,
    )


def index_race_laps(video_path, progress=None):
    samples = read_lap_session_samples(video_path, progress)
    if not is_race_session(samples.race_samples):
        raise ValueError(f"Not a race session: {video_path}")
    return race_rows_from_samples(video_path, samples, progress)


def index_lap_session(video_path, progress=None):
    """Return lap starts and the console classification lines.

    A race recording is indexed from the current/total counter. Anything else
    uses the qualifying lap digit.
    """
    samples = read_lap_session_samples(video_path, progress)
    if is_race_session(samples.race_samples):
        return index_race_from_samples(video_path, samples, progress)
    flying_brackets = lap_brackets_from_digits(samples.digit_samples)
    paired = [
        (time_seconds, digit, state)
        for (time_seconds, digit), (_timer_time, state)
        in zip(samples.digit_samples, samples.timer_samples, strict=True)
    ]
    garage_brackets = garage_exit_brackets(paired)
    opening_digit = opening_out_lap_digit(samples.digit_samples, garage_brackets)
    flying_brackets, digit_in_brackets = take_final_digit_step_as_in_lap(
        flying_brackets, opening_digit is not None,
    )
    in_brackets = in_lap_brackets(samples.timer_samples, flying_brackets, samples.digit_samples)
    timer_hot_brackets = timer_hot_lap_brackets(samples.timer_samples, flying_brackets, samples.digit_samples)
    opening_end = None
    if opening_digit is not None:
        if flying_brackets:
            opening_end = flying_brackets[0][1]
        elif digit_in_brackets:
            opening_end = digit_in_brackets[0][1]
    opening_jobs = []
    if opening_digit is not None and opening_end is not None:
        opening_jobs = [
            lambda: opening_lap_start_in_span(
                video_path, samples.counter_crop, samples.letter_box, samples.digit_box, opening_digit, opening_end,
            ),
        ]
    flying_jobs = [
        lambda bracket=bracket: lap_start_in_bracket(
            video_path, bracket, samples.counter_crop, samples.letter_box, samples.digit_box,
        )
        for bracket in flying_brackets
    ]
    garage_jobs = [
        lambda bracket=bracket: garage_exit_in_bracket(
            video_path, bracket, samples.counter_crop, samples.letter_box, samples.digit_box,
        )
        for bracket in garage_brackets
    ]
    digit_in_jobs = [
        lambda bracket=bracket: lap_start_in_bracket(
            video_path, bracket, samples.counter_crop, samples.letter_box, samples.digit_box,
        )
        for bracket in digit_in_brackets
    ]
    in_jobs = [
        lambda bracket=bracket: in_lap_in_bracket(video_path, bracket, samples.timer_crop)
        for bracket in in_brackets
    ]
    timer_hot_jobs = [
        lambda bracket=bracket: in_lap_in_bracket(video_path, bracket, samples.timer_crop)
        for bracket in timer_hot_brackets
    ]
    refined = map_refinements(
        opening_jobs + flying_jobs + garage_jobs + digit_in_jobs + in_jobs + timer_hot_jobs,
        progress,
    )
    opening_count = len(opening_jobs)
    flying_count = len(flying_jobs)
    garage_count = len(garage_jobs)
    digit_in_count = len(digit_in_jobs)
    in_count = len(in_jobs)
    cursor = 0
    opening_exits = kept_times(refined[cursor:cursor + opening_count], samples.duration)
    cursor += opening_count
    digit_flying = kept_times(refined[cursor:cursor + flying_count], samples.duration)
    cursor += flying_count
    garage_exits = kept_times(refined[cursor:cursor + garage_count], samples.duration)
    cursor += garage_count
    digit_in_laps = kept_times(refined[cursor:cursor + digit_in_count], samples.duration)
    cursor += digit_in_count
    in_laps = kept_times(refined[cursor:cursor + in_count], samples.duration)
    cursor += in_count
    timer_flying = kept_times(refined[cursor:], samples.duration)
    flying_starts = kept_times(digit_flying + timer_flying, samples.duration)
    garage_exits = kept_times(opening_exits + garage_exits, samples.duration)
    in_laps = kept_times(digit_in_laps + in_laps, samples.duration)
    finish_times = overlay_finish_times(
        video_path,
        samples.timer_samples,
        samples.digit_samples,
        samples.timer_crop,
        samples.duration,
        progress,
    )
    entries = classify_finished_laps(flying_starts, garage_exits, in_laps, finish_times)
    spans = hot_lap_spans(flying_starts, garage_exits, in_laps, finish_times)
    entries = with_overlay_hot_lap_times(
        video_path, entries, spans, samples.overlay_crop, progress, finish_times=finish_times,
    )
    return flying_starts, format_lap_report(entries)


def failure_message(error, video_path):
    message = str(error)
    if video_path not in message:
        return f"{message} ({video_path})"
    return message


def print_lap_report(report_lines):
    for line in report_lines:
        print(line, file=sys.stderr)


def print_lap_starts(video_path):
    started = time.perf_counter()
    try:
        starts, report_lines = index_lap_session(video_path)
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        print(failure_message(error, video_path), file=sys.stderr)
        raise SystemExit(1) from error
    elapsed = time.perf_counter() - started
    print_lap_report(report_lines)
    print(f"indexed {len(starts)} laps in {elapsed:.1f} s", file=sys.stderr)


class VideoFrameExtractor(tk.Tk):
    def __init__(self, file_path):
        super().__init__()
        self.title("Frame Extractor")

        self.video_path = file_path
        self.vid_cap = None
        self.current_frame = None
        self.total_frames = 0
        self.current_image = None
        self.display_image = None
        self.fps = 0  # Frames per second of the video
        self.lap_starts = []
        self.has_lap_index = False
        self.is_indexing_laps = False
        self.is_syncing_slider = False
        self.lap_slider_bounds = None
        self.lap_index_queue = queue.Queue()

        self.canvas = tk.Canvas(self)
        self.canvas.pack(fill=tk.BOTH, expand=True)

        control_frame = tk.Frame(self)
        control_frame.pack(side=tk.TOP, fill=tk.X)

        btn_prev_frame = tk.Button(control_frame, text="<< Prev Frame", command=self.prev_frame)
        btn_prev_frame.pack(side=tk.LEFT)

        btn_next_frame = tk.Button(control_frame, text="Next Frame >>", command=self.next_frame)
        btn_next_frame.pack(side=tk.LEFT)

        jump_label = tk.Label(control_frame, text="Jump to frame/time:")
        jump_label.pack(side=tk.LEFT)

        self.jump_entry = tk.Entry(control_frame)
        self.jump_entry.bind("<Return>", self.jump_to_frame)
        self.jump_entry.pack(side=tk.LEFT)

        btn_save_frame = tk.Button(control_frame, text="Save Frame", command=self.save_frame)
        btn_save_frame.pack(side=tk.RIGHT)

        lap_control_frame = tk.Frame(self)
        lap_control_frame.pack(side=tk.TOP, fill=tk.X)

        btn_prev_lap = tk.Button(lap_control_frame, text="Prev lap start", command=self.show_previous_lap_start)
        btn_prev_lap.pack(side=tk.LEFT)

        btn_next_lap = tk.Button(lap_control_frame, text="Next lap start", command=self.show_next_lap_start)
        btn_next_lap.pack(side=tk.LEFT)

        scrub_frame = tk.Frame(self)
        scrub_frame.pack(side=tk.TOP, fill=tk.X)

        self.lap_scrub_label = tk.Label(scrub_frame, text="Indexing laps", anchor=tk.W, width=36)
        self.lap_scrub_label.pack(side=tk.LEFT)

        self.lap_slider = tk.Scale(
            scrub_frame,
            from_=0,
            to=1,
            resolution=1,
            orient=tk.HORIZONTAL,
            showvalue=False,
            state=tk.DISABLED,
            command=self.on_lap_slider,
        )
        self.lap_slider.pack(side=tk.LEFT, fill=tk.X, expand=True)

        # Label to display the current frame and time
        self.status_label = Label(self, text="Frame: 0 Time: 0s")
        self.status_label.pack(side=tk.BOTTOM, fill=tk.X, anchor=tk.CENTER)

        self.bind("<Configure>", self.on_resize)

        # Load video from the given file path
        self.load_video(file_path)

    def update_status(self):
        if self.vid_cap is not None:
            time_in_seconds = self.current_frame / self.fps
            hours = int(time_in_seconds // 3600)
            minutes = int((time_in_seconds % 3600) // 60)
            seconds = time_in_seconds % 60

            if hours > 0:
                time_str = f"{hours:02}:{minutes:02}:{seconds:06.4f}"
            else:
                time_str = f"{minutes:02}:{seconds:06.4f}"

            self.status_label.config(text=f"Frame: {self.current_frame} Time: {time_str} ({time_in_seconds:06.4f}s)")
            self.jump_entry.delete(0, tk.END)
            self.jump_entry.insert(0, time_str)
            self.sync_lap_slider()

    def load_video(self, file_path):
        self.vid_cap = cv2.VideoCapture(file_path)
        if not self.vid_cap.isOpened():
            messagebox.showerror("Error", f"Cannot open video file: {file_path}")
            self.destroy()
            return

        self.total_frames = int(self.vid_cap.get(cv2.CAP_PROP_FRAME_COUNT))
        self.fps = self.vid_cap.get(cv2.CAP_PROP_FPS)
        self.current_frame = 0

        # Set the width to 1280 pixels and calculate the height to maintain 16:9 aspect ratio
        self.width = 960
        self.height = int(self.width * 9 / 16)

        window_width = self.width
        window_height = self.height + WINDOW_CONTROL_HEIGHT
        self.update_idletasks()
        origin_x, origin_y = window_origin(
            window_width,
            window_height,
            self.winfo_screenwidth(),
            self.winfo_screenheight(),
            os.getpid(),
        )
        self.geometry(f"{window_width}x{window_height}+{origin_x}+{origin_y}")
        self.canvas.config(width=self.width, height=self.height)

        self.show_frame()
        self.start_index_laps()

    def show_frame(self):
        if self.vid_cap is not None:
            self.vid_cap.set(cv2.CAP_PROP_POS_FRAMES, self.current_frame)
            ret, frame = self.vid_cap.read()
            if ret:
                # Keep the UI frame index aligned with the actual decoded frame index.
                actual_frame = int(self.vid_cap.get(cv2.CAP_PROP_POS_FRAMES)) - 1
                if actual_frame >= 0:
                    self.current_frame = actual_frame

                self.current_image = frame

                if self.width > 0 and self.height > 0:
                    display_frame = cv2.resize(frame, (self.width, self.height), interpolation=cv2.INTER_AREA)
                    display_frame = cv2.cvtColor(display_frame, cv2.COLOR_BGR2RGB)

                    self.display_image = Image.fromarray(display_frame)
                    self.photo = ImageTk.PhotoImage(image=self.display_image)
                    self.canvas.create_image(0, 0, image=self.photo, anchor=tk.NW)

                self.update_status()  # Update the status label with the current frame and time

    def next_frame(self):
        if self.vid_cap is not None and self.current_frame < self.total_frames - 1:
            self.current_frame += 1
            self.show_frame()

    def prev_frame(self):
        if self.vid_cap is not None and self.current_frame > 0:
            self.current_frame -= 1
            self.show_frame()

    def jump_to_frame(self, event=None):
        input_value = self.jump_entry.get()
        if self.vid_cap is not None and input_value:
            try:
                if ':' in input_value:
                    # Input is time in format HH:MM:SS or MM:SS
                    time_parts = input_value.split(':')
                    if len(time_parts) == 3:
                        hours, minutes, seconds = map(float, time_parts)
                    elif len(time_parts) == 2:
                        hours = 0
                        minutes, seconds = map(float, time_parts)
                    else:
                        raise ValueError("Invalid time format.")

                    time_in_seconds = hours * 3600 + minutes * 60 + seconds
                    frame_number = int(time_in_seconds * self.fps)
                else:
                    # Input is frame number
                    frame_number = int(input_value)

                if 0 <= frame_number < self.total_frames:
                    self.current_frame = frame_number
                    self.show_frame()
                else:
                    raise ValueError("Invalid frame number.")
            except ValueError as e:
                messagebox.showerror("Error", f"Invalid input: {e}")

    def save_frame(self):
        if self.current_image is not None:
            image = cv2.cvtColor(self.current_image, cv2.COLOR_BGR2RGB)
            image = Image.fromarray(image)
            file_path = filedialog.asksaveasfilename(defaultextension=".jpg", filetypes=[("JPEG files", "*.jpg"), ("All files", "*.*")])
            if file_path:
                image.save(file_path)

    def start_index_laps(self):
        if self.is_indexing_laps:
            return
        self.is_indexing_laps = True
        self.status_label.config(text="Indexing laps")
        worker = threading.Thread(target=self.index_laps_worker, daemon=True)
        worker.start()
        self.after(LAP_INDEX_POLL_MS, self.poll_lap_index)

    def index_laps_worker(self):
        video_path = self.video_path

        def progress(message):
            self.lap_index_queue.put(("progress", message))

        try:
            starts, report_lines = index_lap_session(video_path, progress=progress)
        except Exception as error:
            self.lap_index_queue.put(("error", failure_message(error, video_path)))
            return
        print_lap_report(report_lines)
        self.lap_index_queue.put(("done", starts))

    def poll_lap_index(self):
        if not self.is_indexing_laps:
            return
        try:
            while True:
                kind, payload = self.lap_index_queue.get_nowait()
                if kind == "progress":
                    self.status_label.config(text=payload)
                elif kind == "done":
                    self.finish_lap_index(payload)
                    return
                elif kind == "error":
                    self.fail_lap_index(payload)
                    return
        except queue.Empty:
            pass
        self.after(LAP_INDEX_POLL_MS, self.poll_lap_index)

    def finish_lap_index(self, starts):
        self.lap_starts = starts
        self.has_lap_index = True
        self.is_indexing_laps = False
        self.sync_lap_slider()
        if starts:
            self.status_label.config(text=f"Indexed {len(starts)} laps")
        else:
            self.status_label.config(text="No lap starts found")

    def fail_lap_index(self, message):
        self.is_indexing_laps = False
        self.lap_scrub_label.config(text="No lap index")
        messagebox.showerror("Error", message)

    def on_lap_slider(self, value):
        if self.is_syncing_slider or self.vid_cap is None:
            return
        frame_number = int(round(float(value)))
        if frame_number == self.current_frame:
            return
        if not 0 <= frame_number < self.total_frames:
            return
        self.current_frame = frame_number
        self.show_frame()

    def sync_lap_slider(self):
        if not self.has_lap_index or not self.fps or not self.total_frames:
            return
        duration = self.total_frames / self.fps
        current_seconds = self.current_frame / self.fps
        placed = lap_under_playhead(
            self.lap_starts,
            current_seconds,
            duration,
            half_frame=0.5 / self.fps,
        )
        if placed is None:
            self.lap_scrub_label.config(text="No lap to scrub")
            self.disable_lap_slider()
            return
        lap_index, start_seconds, end_seconds, lap_count = placed
        self.lap_scrub_label.config(text=lap_scrub_caption(
            lap_index, lap_count, current_seconds, start_seconds, end_seconds,
        ))
        start_frame, end_frame = lap_frame_bounds(
            start_seconds, end_seconds, self.fps, self.total_frames,
        )
        self.apply_lap_slider(start_frame, end_frame, self.current_frame)

    def apply_lap_slider(self, start_frame, end_frame, frame_number):
        end_frame = max(end_frame, start_frame)
        frame_number = min(max(frame_number, start_frame), end_frame)
        bounds = (start_frame, end_frame)
        self.is_syncing_slider = True
        try:
            shown = int(round(float(self.lap_slider.get())))
            if bounds != self.lap_slider_bounds:
                self.lap_slider.config(
                    from_=min(start_frame, shown),
                    to=max(end_frame, shown),
                    state=tk.NORMAL,
                )
                self.lap_slider.set(frame_number)
                self.lap_slider.config(from_=start_frame, to=end_frame)
                self.lap_slider_bounds = bounds
            elif shown != frame_number:
                self.lap_slider.set(frame_number)
        finally:
            self.is_syncing_slider = False

    def disable_lap_slider(self):
        self.is_syncing_slider = True
        try:
            self.lap_slider.config(state=tk.DISABLED)
            self.lap_slider_bounds = None
        finally:
            self.is_syncing_slider = False

    def show_next_lap_start(self):
        self.show_lap_start(next_lap_start, "No later lap start")

    def show_previous_lap_start(self):
        self.show_lap_start(previous_lap_start, "No earlier lap start")

    def show_lap_start(self, choose_start, missing_message):
        if not self.has_lap_index:
            if self.is_indexing_laps:
                self.status_label.config(text="Indexing laps")
            else:
                self.status_label.config(text="No lap index")
            return
        if self.vid_cap is None or not self.fps:
            return
        current_seconds = self.current_frame / self.fps
        half_frame = 0.5 / self.fps
        start_seconds = choose_start(self.lap_starts, current_seconds, half_frame)
        if start_seconds is None:
            self.status_label.config(text=missing_message)
            return
        frame_number = int(round(start_seconds * self.fps))
        frame_number = min(max(frame_number, 0), self.total_frames - 1)
        self.current_frame = frame_number
        self.show_frame()

    def on_resize(self, event):
        if event.widget is not self:
            return
        if self.vid_cap is not None and event.width > 1 and event.height > 1:
            # Maintain 16:9 aspect ratio
            new_width = event.width
            new_height = int(new_width * 9 / 16)
            
            if new_height > event.height - WINDOW_CONTROL_HEIGHT:
                new_height = event.height - WINDOW_CONTROL_HEIGHT
                new_width = int(new_height * 16 / 9)
            
            self.width = new_width
            self.height = new_height
            self.canvas.config(width=self.width, height=self.height)
            self.show_frame()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("video_file_path")
    parser.add_argument("--index-laps", action="store_true")
    args = parser.parse_args()
    if args.index_laps:
        print_lap_starts(args.video_file_path)
        return
    app = VideoFrameExtractor(args.video_file_path)
    app.mainloop()


if __name__ == "__main__":
    main()

