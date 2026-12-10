import numpy as np
import pytest

import f1_search_frame as search


LAP_STARTS = [194.277, 270.787, 364.798]
OBSERVED_LAP_DIGIT_ROWS = {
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
}


def observed_lap_digit_mask(digit):
    return search.digit_rows_to_mask(OBSERVED_LAP_DIGIT_ROWS[digit])


def test_lap_navigation_from_between_starts():
    assert search.next_lap_start(LAP_STARTS, 300, 0.008) == 364.798
    assert search.previous_lap_start(LAP_STARTS, 300, 0.008) == 270.787


def test_lap_navigation_on_a_start_steps_to_the_neighbour():
    assert search.next_lap_start(LAP_STARTS, 270.787, 0.008) == 364.798
    assert search.previous_lap_start(LAP_STARTS, 270.787, 0.008) == 194.277


def test_lap_navigation_stops_at_the_ends():
    assert search.previous_lap_start(LAP_STARTS, 0, 0.008) is None
    assert search.next_lap_start(LAP_STARTS, 364.798, 0.008) is None


def test_lap_under_playhead_spans_the_lap_containing_the_time():
    assert search.lap_under_playhead(LAP_STARTS, 300, 500) == (1, 270.787, 364.798, 3)
    assert search.lap_under_playhead(LAP_STARTS, 270.787, 500) == (1, 270.787, 364.798, 3)
    assert search.lap_under_playhead(LAP_STARTS, 0, 500) == (None, 0.0, 194.277, 3)
    assert search.lap_under_playhead(LAP_STARTS, 400, 500) == (2, 364.798, 500, 3)


def test_lap_under_playhead_keeps_a_rounded_down_start_frame():
    assert search.lap_under_playhead(LAP_STARTS, 270.783, 500, half_frame=0.008) == (
        1, 270.787, 364.798, 3,
    )
    assert search.lap_under_playhead(LAP_STARTS, 270.783, 500) == (0, 194.277, 270.787, 3)


def test_lap_under_playhead_requires_a_start_inside_the_video():
    assert search.lap_under_playhead([], 10, 500) is None
    assert search.lap_under_playhead(LAP_STARTS, 10, 0) is None
    assert search.lap_under_playhead([600], 10, 500) is None


def test_lap_frame_bounds_stop_before_the_next_lap():
    assert search.lap_frame_bounds(10.0, 11.0, 60, 10000) == (600, 659)


def test_lap_frame_bounds_keep_a_short_lap_on_one_frame():
    assert search.lap_frame_bounds(10.0, 10.001, 60, 10000) == (600, 600)


def test_lap_frame_bounds_reject_a_non_positive_rate():
    with pytest.raises(ValueError, match="fps must be positive"):
        search.lap_frame_bounds(0, 1, 0, 10)


def test_lap_scrub_caption_names_the_lap_and_the_offset():
    assert search.lap_scrub_caption(1, 3, 300, 270.787, 364.798) == "Lap 2/3  00:29.213 / 01:34.011"
    assert search.lap_scrub_caption(None, 3, 12.5, 0, 194.277) == "Before laps  00:12.500 / 03:14.277"


def test_lap_digit_templates_match_themselves_and_stay_apart():
    digits = sorted(search.LAP_DIGIT_TEMPLATES)
    masks = {digit: search.lap_digit_template(digit) for digit in digits}
    for digit, mask in masks.items():
        assert search.lap_digit_distance(mask, mask) == 0
        assert search.match_lap_digit(mask) == digit
    for index, left in enumerate(digits):
        for right in digits[index + 1:]:
            # Stay above LAP_DIGIT_MATCH_MAX_DISTANCE so neighbours do not collide.
            assert search.lap_digit_distance(masks[left], masks[right]) > search.LAP_DIGIT_MATCH_MAX_DISTANCE
    assert search.lap_digit_distance(masks[0], masks[1]) == 31
    assert search.lap_digit_distance(masks[2], masks[3]) == 11
    assert search.lap_digit_distance(masks[3], masks[4]) == 17
    assert search.lap_digit_distance(masks[3], masks[5]) == 6


def test_observed_lap_glyphs_match_their_digits():
    for digit in range(4):
        mask = observed_lap_digit_mask(digit)
        own_distance = search.lap_digit_distance(mask, search.lap_digit_template(digit))
        assert own_distance == 0
        assert search.match_lap_digit(mask) == digit
        for other in range(4):
            if other == digit:
                continue
            other_distance = search.lap_digit_distance(mask, search.lap_digit_template(other))
            assert other_distance >= own_distance + 4


def test_observed_glyph_plus_one_produces_a_lap_start():
    samples = []
    time_seconds = 10.0
    for digit in range(4):
        samples.append((time_seconds, search.match_lap_digit(observed_lap_digit_mask(digit))))
        time_seconds += 5.0
    brackets = search.lap_brackets_from_digits(samples)
    assert [bracket[2] for bracket in brackets] == [1, 2, 3]
    for _previous_time, new_time, new_digit in brackets:
        frames = [
            (new_time + index / 50, new_digit)
            for index in range(search.LAP_DIGIT_HOLD_FRAMES)
        ]
        assert search.held_lap_start_time(frames, new_digit) == new_time


def test_lap_digit_match_accepts_distance_four_and_rejects_five():
    near = search.lap_digit_template(2).copy()
    flat = near.reshape(-1)
    flat[:4] = ~flat[:4]
    assert search.lap_digit_distance(near, search.lap_digit_template(2)) == 4
    assert search.match_lap_digit(near) == 2

    flat[4] = ~flat[4]
    assert search.lap_digit_distance(near, search.lap_digit_template(2)) == 5
    assert search.match_lap_digit(near) is None


def test_lap_brackets_from_digits():
    assert search.lap_brackets_from_digits([(10, 0), (15, 1)]) == [(10, 15, 1)]
    assert search.lap_brackets_from_digits([(100, 3), (106, 3)]) == []
    assert search.lap_brackets_from_digits([(0, None), (200, 1)]) == []
    assert search.lap_brackets_from_digits([(10, 1), (40, None), (50, 2)]) == []
    assert search.lap_brackets_from_digits([(10, 2), (16, 3)]) == [(10, 16, 3)]
    assert search.lap_brackets_from_digits([(10, 3), (16, 0)]) == []


def test_one_missed_keyframe_still_brackets_the_step():
    samples = [(10, 0), (15, None), (20, 1)]
    assert search.lap_brackets_from_digits(samples) == [(10, 20, 1)]


def test_digit_step_survives_a_short_flicker_past_twelve_seconds():
    samples = [(10.0, 2), (15.5, None), (23.6, 3)]
    assert search.lap_brackets_from_digits(samples) == [(10.0, 23.6, 3)]


def test_lap_brackets_include_steps_to_digits_four_and_five():
    assert search.lap_brackets_from_digits([(10.0, 3), (14.6, 4)]) == [(10.0, 14.6, 4)]
    assert search.lap_brackets_from_digits([(70.0, 4), (79.2, 5)]) == [(70.0, 79.2, 5)]


def test_opening_out_lap_then_hot_then_digit_step_in_lap():
    assert search.opening_out_lap_digit([(1.5, 3), (14.6, 4), (79.2, 5)], []) == 3
    assert search.opening_out_lap_digit([(100.0, 1)], [(0.0, 95.0)]) is None
    flying = [(10.0, 14.6, 4), (70.0, 79.2, 5)]
    remaining, in_lap = search.take_final_digit_step_as_in_lap(flying, True)
    assert remaining == [(10.0, 14.6, 4)]
    assert in_lap == [(70.0, 79.2, 5)]
    assert search.take_final_digit_step_as_in_lap(flying, False) == (flying, [])
    assert search.take_final_digit_step_as_in_lap([(10.0, 14.6, 4)], True) == (
        [(10.0, 14.6, 4)], [],
    )
    entries = search.classify_finished_laps([14.615], [1.535], [79.229])
    assert entries == [
        ("out lap", 1.535),
        ("1:04.614", 14.615),
        ("in lap", 79.229),
    ]


def test_five_frame_hold_returns_the_first_frame_of_the_run():
    frames = [(0.0, 1), (0.1, 2), (0.2, 2), (0.3, 2), (0.4, 2)]
    assert search.held_lap_start_time(frames, 2) is None
    frames.append((0.5, 2))
    assert search.held_lap_start_time(frames, 2) == 0.1


def test_single_frame_digit_blip_is_not_a_hold():
    frames = [(0.0, 1), (0.1, 2), (0.2, 1)]
    assert search.held_lap_start_time(frames, 2) is None


def test_lap_letter_presence():
    assert search.is_lap_letter_present(107, 0.82) is True
    assert search.is_lap_letter_present(0, 0.82) is False
    assert search.is_lap_letter_present(240, 0.82) is False
    assert search.is_lap_letter_present(313, 0.18) is False


def test_lap_crop_at_reference_size():
    assert search.lap_crop_for_frame(1920, 1080) == (80, 28, 164, 128)


def blank_timer():
    return np.zeros((search.TIMER_CROP_HEIGHT, search.TIMER_CROP_WIDTH), dtype=np.uint8)


def test_timer_glyph_states():
    dashes = blank_timer()
    dashes[10, 47:81] = 255
    assert search.timer_glyph_state(dashes) == "dashes"

    long_time = blank_timer()
    long_time[3:15, 10:30] = 255
    assert search.timer_glyph_state(long_time) == "long"

    short_time = blank_timer()
    short_time[3:15, 43:58] = 255
    assert search.timer_glyph_state(short_time) == "short"

    mid_time = blank_timer()
    mid_time[3:15, 29:47] = 255
    assert search.timer_glyph_state(mid_time) == "mid"

    assert search.timer_glyph_state(blank_timer()) == "absent"
    assert search.timer_glyph_state(np.full_like(blank_timer(), 255)) == "other"


def test_timer_glyph_ignores_full_height_chrome_and_a_lower_held_time():
    dual = blank_timer()
    dual[2:4, 10:28] = 255
    dual[5:7, 10:14] = 255
    dual[5:7, 24:28] = 255
    dual[8:10, 10:28] = 255
    dual[11:13, 10:28] = 255
    dual[14:17, 5:80] = 220
    dual[:, -6:] = 255
    assert int(np.count_nonzero(dual > search.TIMER_INK_THRESHOLD)) > search.TIMER_GLYPH_INK_MAX
    assert search.timer_glyph_state(dual) == "long"


def test_garage_exit_brackets_ignore_short_gaps_and_a_running_clock():
    samples = [
        (93.594, None, "absent"),
        (99.099, 0, "dashes"),
        (104.605, 0, "dashes"),
        (110.110, None, "running"),
        (115.615, 0, "running"),
        (200.0, None, "absent"),
        (950.0, None, "absent"),
        (952.452, 2, "dashes"),
        (1360.0, None, "absent"),
        (1365.364, 0, "running"),
    ]
    assert search.garage_exit_brackets(samples) == [(93.594, 99.099), (950.0, 952.452)]


def test_in_lap_brackets_skip_the_flying_lap_clock_reveal():
    flying = [(335.836, 368.868, 3)]
    samples = [
        (368.868, "long"),
        (374.374, "short"),
        (451.451, "long"),
        (456.957, "short"),
    ]
    digits = [(368.868, 3), (374.374, 3), (451.451, 3), (456.957, 3)]
    assert search.is_flying_timer_reveal(374.374, flying) is True
    assert search.is_flying_timer_reveal(456.957, flying) is False
    assert search.in_lap_brackets(samples, flying, digits) == [(451.451, 456.957)]
    assert search.in_lap_brackets([(90.0, "dashes"), (99.0, "short")], flying, digits) == []


def test_timer_restart_without_lap_digit_is_a_hot_lap_not_an_in_lap():
    flying = [(2642.64, 2656.24, 3)]
    timer_samples = [
        (2708.0, "long"),
        (2727.625, "short"),
        (2785.0, "long"),
        (2807.138, "short"),
        (2862.0, "long"),
        (2872.403, "short"),
    ]
    digits = [
        (2708.0, 3),
        (2725.0, None),
        (2727.625, None),
        (2807.138, None),
        (2872.403, None),
    ]
    assert search.in_lap_brackets(timer_samples, flying, digits) == []
    assert search.timer_hot_lap_brackets(timer_samples, flying, digits) == [
        (2708.0, 2727.625),
        (2785.0, 2807.138),
        (2862.0, 2872.403),
    ]
    entries = search.classify_finished_laps(
        [2645.426, 2727.625, 2807.138, 2872.403], [2560.358], [],
    )
    assert entries == [
        ("out lap", 2560.358),
        ("1:22.199", 2645.426),
        ("1:19.513", 2727.625),
        ("1:05.265", 2807.138),
    ]
    report = search.format_lap_report(entries)
    assert report[-1] == (
        f"{search.FASTEST_HOT_LAP_COLOUR}"
        f"hot lap  1:05.265  46:47.138 (2807.138)"
        f"{search.ANSI_RESET}"
    )


def test_timer_restart_needs_a_five_frame_hold_after_a_long_clock():
    frames = [(1.0, "long")]
    frames.extend((1.0 + index / 50, "short") for index in range(1, 5))
    assert search.timer_restart_time(frames) is None
    frames.append((1.1, "short"))
    assert search.timer_restart_time(frames) == 1.0 + 1 / 50
    assert search.timer_restart_time([(0.0, "short")] * 6) is None


def test_hot_lap_time_format():
    assert search.format_hot_lap_time(76.510) == "1:16.510"
    assert search.format_hot_lap_time(94.011) == "1:34.011"
    assert search.format_hot_lap_time(87.737) == "1:27.737"
    assert search.format_hot_lap_time(45.5) == "45.500"
    assert search.format_hot_lap_time(60) == "1:00.000"


def test_stable_frame_spans_keep_a_held_clock_and_drop_a_short_blip():
    ticking_then_pause = [100, 0, 0, 0, 0]
    assert search.stable_frame_spans(ticking_then_pause, sad_max=40, hold_frames=5) == [(1, 5)]
    blip_then_pause = [100, 0, 0, 100, 0, 0, 0, 0, 0]
    assert search.stable_frame_spans(blip_then_pause, sad_max=40, hold_frames=5) == [(4, 9)]
    assert search.stable_frame_spans([100, 100, 100], sad_max=40, hold_frames=5) == []


def test_one_frame_clock_tick_follows_the_frame_step():
    low_ms, high_ms = search.clock_tick_bounds(16.7)
    assert search.is_one_frame_clock_tick(86_650, 86_666, low_ms, high_ms)
    assert not search.is_one_frame_clock_tick(86_716, 86_743, low_ms, high_ms)
    assert not search.is_one_frame_clock_tick(None, 86_666, low_ms, high_ms)


def test_paused_clock_reads_matching_glyphs_and_rejects_a_distant_one():
    def column(index):
        patch = np.zeros((14, 10), dtype=bool)
        patch[:, index] = True
        return patch

    digits = ["1", "2", "6", "4", "8", "9"]
    templates = {
        digit: search.normalize_clock_glyph(column(index))
        for index, digit in enumerate(digits)
    }
    assert search.read_clock_from_glyphs([column(index) for index in range(6)], templates) == "1:26.489"
    distant = np.ones((14, 10), dtype=bool)
    patches = [column(index) for index in range(5)] + [distant]
    assert search.read_clock_from_glyphs(patches, templates) is None
    assert search.overlay_clock_from_digits(["1", "6", "0", "0", "0", "0"]) is None


def test_overlay_clock_replaces_a_near_video_gap_and_repairs_a_three():
    video_ms = 75_843
    assert search.parse_overlay_clock("1:15.840") == 75_840
    assert search.parse_overlay_clock("1:15.8409") == 75_840
    assert search.parse_overlay_clock("0.016") is None
    assert search.match_overlay_to_video(75_840, video_ms) == 75_840
    assert search.match_overlay_to_video(94_013, 94_011) == 94_013
    assert search.match_overlay_to_video(114_013, 94_011) == 94_013
    assert search.match_overlay_to_video(80_000, video_ms) is None
    assert search.choose_official_hot_lap_time(
        ["1:13.435", "1:15.840", "1:15.840", "0.016"],
        video_ms,
    ) == "1:15.840"
    assert search.choose_official_hot_lap_time(["1:54.013", "1:54.013"], 94_011) == "1:34.013"
    assert search.choose_official_hot_lap_time(["0.053", ""], video_ms) is None
    assert search.choose_official_hot_lap_time(
        ["1:17.192", "1:17.192", "0.016"], 82_199,
    ) == "1:17.192"
    assert search.choose_official_hot_lap_time(
        ["1:40.964", "1:40.964", "0.016"], 13_115,
    ) == "1:40.964"


def coloured(line):
    return f"{search.FASTEST_HOT_LAP_COLOUR}{line}{search.ANSI_RESET}"


def visible(line):
    return line.replace(search.FASTEST_HOT_LAP_COLOUR, "").replace(search.ANSI_RESET, "")


def test_first_stint_classification_keeps_the_in_lap_off_the_flying_starts():
    flying = [194.277, 270.787, 364.798]
    entries = search.classify_finished_laps(flying, [95.762], [452.535])
    assert entries == [
        ("out lap", 95.762),
        ("1:16.510", 194.277),
        ("1:34.011", 270.787),
        ("1:27.737", 364.798),
        ("in lap", 452.535),
    ]
    assert search.format_lap_report(entries) == [
        "out lap            1:35.762 ( 95.762)",
        coloured("hot lap  1:16.510  3:14.277 (194.277)"),
        "hot lap  1:34.011  4:30.787 (270.787)",
        "hot lap  1:27.737  6:04.798 (364.798)",
        "in lap             7:32.535 (452.535)",
    ]
    assert 452.535 not in flying


def test_lap_report_time_column_stays_blank_and_keeps_the_index_aligned():
    short_times = search.format_lap_report([("out lap", 1.0), ("45.500", 2.5), ("in lap", 3.0)])
    assert short_times == [
        "out lap            0:01.000 (1.000)",
        coloured("hot lap  45.500    0:02.500 (2.500)"),
        "in lap             0:03.000 (3.000)",
    ]
    long_time = search.format_lap_report([("out lap", 1.0), ("10:00.000", 2.0), ("in lap", 3.0)])
    assert long_time == [
        "out lap             0:01.000 (1.000)",
        coloured("hot lap  10:00.000  0:02.000 (2.000)"),
        "in lap              0:03.000 (3.000)",
    ]
    visible_lines = [visible(line) for line in long_time]
    assert (
        visible_lines[0].index("0:01.000 (1.000)")
        == visible_lines[1].index("0:02.000 (2.000)")
        == visible_lines[2].index("0:03.000 (3.000)")
    )


def test_tied_fastest_hot_laps_are_both_coloured():
    report = search.format_lap_report([("1:16.510", 10.0), ("1:20.000", 90.0), ("1:16.510", 180.0)])
    assert report[0] == coloured("hot lap  1:16.510  0:10.000 ( 10.000)")
    assert report[1] == "hot lap  1:20.000  1:30.000 ( 90.000)"
    assert report[2] == coloured("hot lap  1:16.510  3:00.000 (180.000)")


def test_lap_report_with_no_finished_laps_is_empty():
    assert search.format_lap_report([]) == []


def test_hot_lap_time_follows_the_printed_time_indexes():
    start = 364.7976
    end = 452.5354
    assert f"{start:.3f}" == "364.798"
    assert f"{end:.3f}" == "452.535"
    assert search.classify_finished_laps([start], [], [end]) == [
        ("1:27.737", start),
        ("in lap", end),
    ]


def test_later_stint_can_open_on_lap_two():
    entries = search.classify_finished_laps([1044.860], [950.0], [1135.085])
    assert entries == [
        ("out lap", 950.0),
        ("1:30.225", 1044.860),
        ("in lap", 1135.085),
    ]


def test_an_unfinished_hot_lap_is_omitted():
    entries = search.classify_finished_laps([3075.472], [2980.0], [])
    assert entries == [("out lap", 2980.0)]


def test_overlay_gone_after_the_minute_closes_the_hot_lap():
    timer = [
        (104.605, "long"),
        (137.637, "long"),
        (192.692, "other"),
        (198.198, "absent"),
    ]
    digits = [
        (104.605, 2),
        (137.637, None),
        (192.692, None),
        (198.198, None),
    ]
    assert search.overlay_gone_finish_brackets(timer, digits) == [(137.637, 192.692)]
    assert search.hot_lap_spans([104.605], [0.0], [], [192.200]) == [
        (104.605, 192.200, None),
    ]
    assert search.classify_finished_laps([104.605], [0.0], [], [192.200]) == [
        ("out lap", 0.0),
        (None, 104.605),
    ]
    filled = search.apply_overlay_labels(
        [("out lap", 0.0), (None, 104.605)],
        {104.605: "1:26.489"},
    )
    assert filled == [("out lap", 0.0), ("1:26.489", 104.605)]
    assert search.apply_overlay_labels([("out lap", 0.0), (None, 104.605)], {}) == [
        ("out lap", 0.0),
    ]


def test_clock_restart_without_a_digit_is_not_an_overlay_finish():
    timer = [
        (765.264, "long"),
        (770.770, "short"),
        (825.825, "long"),
        (875.375, "short"),
        (884.300, "absent"),
    ]
    digits = [(time_seconds, None) for time_seconds, _state in timer]
    assert search.overlay_gone_finish_brackets(timer, digits) == []


def test_each_session_can_end_when_the_overlays_leave():
    timer = [
        (2092.090, "long"),
        (2125.123, "other"),
        (2229.727, "dashes"),
        (2334.332, "short"),
        (2934.432, "long"),
        (2965.646, "absent"),
    ]
    digits = [
        (2092.090, None),
        (2125.123, None),
        (2229.727, 0),
        (2334.332, 1),
        (2934.432, None),
        (2965.646, None),
    ]
    assert search.overlay_gone_finish_brackets(timer, digits) == [
        (2092.090, 2125.123),
        (2934.432, 2965.646),
    ]


def test_a_short_overlay_gap_does_not_end_the_hot_lap():
    timer = [(100.0, "long"), (105.0, "other"), (108.0, "long"), (140.0, "long")]
    digits = [(time_seconds, None) for time_seconds, _state in timer]
    assert search.overlay_gone_finish_brackets(timer, digits) == []


def test_hud_leaving_with_the_digit_still_up_is_not_the_finish():
    timer = [(1833.332, "short"), (1840.355, "absent")]
    digits = [(1833.332, 3), (1840.355, None)]
    assert search.overlay_gone_finish_brackets(timer, digits) == []


def test_an_overlay_finish_does_not_cross_a_garage_exit():
    assert search.classify_finished_laps([100.0], [150.0], [], [200.0]) == []


def test_showinfo_pts_times_ignores_other_lines():
    stderr = "\n".join([
        "frame=1 fps=0.0",
        "[Parsed_showinfo_1 @ 0x1] n:   0 pts:  100 pts_time:280.78 duration: 1001",
        "side data pts_time:1.0",
        "[Parsed_showinfo_1 @ 0x1] n:   1 pts_time:374.37",
    ])
    assert search.showinfo_pts_times(stderr) == [280.78, 374.37]


def test_counter_crop_contains_the_qualifying_lap_label():
    assert search.counter_crop_for_frame(1920, 1080) == (220, 28, 100, 128)
    letter_box, digit_box = search.quali_boxes_in_counter_crop(1920, 1080)
    assert letter_box == (65, 0, 52, 28)
    assert digit_box == (116, 0, 24, 28)
    crop_width, crop_height, _x, _y = search.counter_crop_for_frame(1920, 1080)
    for box in (letter_box, digit_box):
        x, y, width, height = box
        assert x >= 0 and y >= 0
        assert x + width <= crop_width
        assert y + height <= crop_height


def test_race_digit_templates_match_themselves_and_stay_apart():
    for digit in range(10):
        template = search.race_digit_template(digit)
        assert template.shape == (search.RACE_DIGIT_CANVAS_HEIGHT, search.RACE_DIGIT_CANVAS_WIDTH)
        assert search.match_race_digit(template) == digit
    closest = 999
    for left in range(10):
        for right in range(left + 1, 10):
            distance = search.lap_digit_distance(
                search.race_digit_template(left), search.race_digit_template(right),
            )
            closest = min(closest, distance)
    assert closest >= search.RACE_DIGIT_MATCH_MARGIN


def tight_race_glyph(digit):
    template = search.race_digit_template(digit)
    rows, columns = np.where(template)
    return template[rows.min():rows.max() + 1, columns.min():columns.max() + 1]


def paint_glyph(image, glyph, x, y):
    height, width = glyph.shape
    image[y:y + height, x:x + width][glyph] = 255


def race_counter_image(digits):
    image = np.zeros((search.RACE_COUNTER_HEIGHT, search.RACE_COUNTER_WIDTH), dtype=np.uint8)
    x = 40
    y = 4
    for digit in digits:
        glyph = tight_race_glyph(digit)
        paint_glyph(image, glyph, x, y)
        x += glyph.shape[1] + 6
    image[9:19, x:x + 2] = 255
    image[10:20, x + 16:x + 32] = 255
    return image


def test_race_counter_reads_one_digit_and_two_digits():
    assert search.read_race_counter(race_counter_image([1])) == ("lap", 1)
    assert search.read_race_counter(race_counter_image([1, 2])) == ("lap", 12)
    assert search.read_race_counter(race_counter_image([3, 9])) == ("lap", 39)


def test_race_counter_ignores_a_digit_with_no_total():
    image = np.zeros((search.RACE_COUNTER_HEIGHT, search.RACE_COUNTER_WIDTH), dtype=np.uint8)
    paint_glyph(image, tight_race_glyph(1), 40, 4)
    assert search.read_race_counter(image) is None


def test_formation_banner_is_wide_lettering_without_a_lap_digit():
    banner = np.zeros((search.RACE_COUNTER_HEIGHT, search.RACE_COUNTER_WIDTH), dtype=np.uint8)
    for x in range(20, 180, 12):
        banner[8:20, x:x + 3] = 255
    assert search.read_race_counter(banner) == ("formation",)
    assert search.read_race_counter(np.zeros_like(banner)) is None
    short = np.zeros_like(banner)
    short[8:20, 20:60] = 255
    assert search.read_race_counter(short) is None


def test_race_session_needs_several_lap_reads():
    lap = ("lap", 4)
    short = [(float(index), lap) for index in range(search.RACE_MIN_LAP_READS - 1)]
    assert search.is_race_session(short) is False
    assert search.is_race_session(short + [(20.0, lap)]) is True
    formation_only = [(float(index), ("formation",)) for index in range(30)]
    assert search.is_race_session(formation_only) is False


def test_race_change_brackets_skip_replays_and_keep_the_formation_start():
    samples = [
        (1.0, None),
        (10.0, ("formation",)),
        (20.0, ("formation",)),
        (30.0, ("lap", 1)),
        (40.0, ("lap", 1)),
        (50.0, ("lap", 2)),
        (80.0, ("lap", 1)),
        (90.0, ("lap", 3)),
    ]
    assert search.race_change_brackets(samples) == [
        (1.0, 10.0, 0, False),
        (20.0, 30.0, 0, True),
        (40.0, 50.0, 1, True),
        (50.0, 90.0, 2, True),
    ]


def test_advancing_race_holds_emit_formation_then_each_new_lap():
    frames = [(0.1 * index, ("formation",)) for index in range(search.LAP_DIGIT_HOLD_FRAMES)]
    frames.extend(
        (1.0 + 0.1 * index, ("lap", 1)) for index in range(search.LAP_DIGIT_HOLD_FRAMES)
    )
    frames.append((2.0, ("lap", 2)))
    assert search.advancing_race_holds(frames, 0, False) == [
        (0.0, "formation"),
        (1.0, 1),
    ]


def test_window_opens_inside_the_screen():
    assert search.window_origin(960, 680, 1440, 900, 0) == (40, 48)
    x, y = search.window_origin(960, 680, 1000, 700, 0)
    assert 0 <= x <= 1000 - 960
    assert y == 0
    cascaded_x, cascaded_y = search.window_origin(960, 680, 1440, 900, search.WINDOW_CASCADE_SLOTS + 1)
    assert cascaded_x == 40 + search.WINDOW_CASCADE_STEP
    assert cascaded_y == 48 + search.WINDOW_CASCADE_STEP


def test_index_progress_names_the_stage():
    assert search.index_progress_message(3, 40, "Finding lap changes") == "Finding lap changes… 3/40"
    assert search.index_progress_message(0, None, "Finding the red lights") == "Finding the red lights…"


def test_red_light_search_looks_back_from_the_clock_start():
    assert search.red_light_search_span(349.5, 355.705) == (
        355.705 - search.RED_LIGHT_LOOKBACK_SECONDS,
        355.705 + search.RED_LIGHT_AFTER_SECONDS,
    )
    assert search.red_light_search_span(349.5, None) == (
        349.5,
        349.5 + search.RACE_LIGHTS_LOOKAHEAD_SECONDS,
    )


def test_red_light_drop_keeps_the_last_lit_frame():
    peak = 0.75
    still_lit = 0.74
    dropped = 0.20
    scores = [peak, still_lit, dropped, dropped]
    assert search.is_significant_red_drop(still_lit, peak) is False
    assert search.is_significant_red_drop(dropped, peak) is True
    assert search.red_light_drop(scores) == (1, 2)
    assert search.red_light_drop([peak, dropped, still_lit]) == (0, None)


def test_lights_search_window_runs_from_the_formation_lap_to_lap_one():
    events = [
        (214.931, "formation"),
        (355.705, 1),
        (440.240, 2),
    ]
    assert search.lights_search_window(events) == (214.931, 355.705)
    assert search.lights_search_window([(214.931, "formation")]) is None
    assert search.lights_search_window([(355.705, 1)]) is None
    assert search.lights_search_window([(400.0, "formation"), (355.705, 1)]) is None


def test_running_clock_starts_after_the_grid_dashes():
    frames = [(0.0, "dashes"), (0.1, "long")]
    frames.extend((0.2 + index / 50, "short") for index in range(search.LAP_DIGIT_HOLD_FRAMES))
    assert search.running_clock_time(frames) == 0.2
    assert search.running_clock_time([(0.0, "short")] * search.LAP_DIGIT_HOLD_FRAMES) is None
    frames = [(0.0, "dashes")]
    frames.extend((0.1 + index / 50, "short") for index in range(search.LAP_DIGIT_HOLD_FRAMES - 1))
    assert search.running_clock_time(frames) is None


def test_race_lap_report_lines_up_the_formation_lap_and_colours_the_fastest():
    rows = [
        ("formation", "", 220.220, 352.352),
        ("lap  1", "1:18.000", 352.352, 430.352),
        ("lap  2", "1:16.000", 430.352, None),
    ]
    report = search.format_race_lap_report(rows)
    visible_lines = [visible(line) for line in report]
    assert visible_lines == [
        "formation            3:40.220 (220.220)",
        "lap  1     1:18.000  5:52.352 (352.352)",
        "lap  2     1:16.000  7:10.352 (430.352)",
    ]
    assert (
        visible_lines[0].index("3:40.220 (220.220)")
        == visible_lines[1].index("5:52.352 (352.352)")
        == visible_lines[2].index("7:10.352 (430.352)")
    )
    assert report[1] == visible(report[1])
    assert report[2] == coloured(visible(report[2]))


def test_cool_down_bracket_is_the_clock_that_does_not_come_back():
    samples = [
        (10.0, "long"),
        (20.0, "absent"),
        (30.0, "short"),
        (90.0, "long"),
        (98.0, "other"),
        (110.0, "absent"),
    ]
    assert search.cool_down_bracket(samples, earliest=40.0) == (90.0, 98.0)
    assert search.cool_down_bracket(samples, earliest=100.0) is None
    assert search.cool_down_bracket([(1.0, "long"), (2.0, "mid")], earliest=0.0) is None


def test_cool_down_bracket_is_the_first_long_absence_not_a_late_flicker():
    samples = [
        (2659.2, "long"),
        (2664.7, "absent"),
        (2670.2, "long"),
        (2675.3, "absent"),
        (2681.2, "other"),
        (2708.7, "long"),
        (2714.2, "absent"),
        (2752.8, "mid"),
        (2758.3, "other"),
        (2785.8, "absent"),
    ]
    assert search.cool_down_bracket(samples, earliest=2597.7) == (2670.2, 2675.3)


def test_cool_down_bracket_uses_a_long_sample_gap_before_post_race_clock_hud():
    samples = [
        (3429.927, "long"),
        (3446.443, "other"),
        (3451.948, "long"),
        (3457.454, "other"),
        (3461.308, "absent"),
    ]
    assert search.cool_down_bracket(samples, earliest=3360.6) == (3429.927, 3446.443)


def test_race_finish_refine_bracket_looks_back_past_post_race_clock_hud():
    earliest = 3360.6
    assert search.race_finish_refine_bracket((3451.9485, 3457.454), earliest) == (
        3451.9485 - search.RACE_FINISH_REFINE_LOOKBACK_SECONDS,
        3457.454,
    )
    assert search.race_finish_refine_bracket((3370.0, 3380.0), earliest) == (earliest, 3380.0)


def test_race_finish_ends_the_lap_before_the_finish_screen_restarts_the_clock():
    frames = [(2672.0, "long"), (2672.1, "long")]
    frames.extend((2672.2 + index / 10, "short") for index in range(search.LAP_DIGIT_HOLD_FRAMES))
    frames.extend((2675.1 + index / 10, "absent") for index in range(search.LAP_DIGIT_HOLD_FRAMES))
    assert search.race_finish(frames) == (2672.1, 2675.1)
    clock_leaves = [(2833.6, "long"), (2833.7, "long")]
    clock_leaves.extend((2833.8 + index / 10, "absent") for index in range(search.LAP_DIGIT_HOLD_FRAMES))
    assert search.race_finish(clock_leaves) == (2833.7, 2833.8)
    assert search.race_finish([(1.0, "long"), (1.1, "absent")]) is None


def test_final_race_lap_is_timed_to_the_last_running_clock():
    events = [(20.0, 1), (95.5, 2), (172.0, "cool down")]
    rows = search.race_lap_rows(events, finish_end=165.0)
    assert rows[-2] == ("lap  2", "1:09.500", 95.5, 165.0)
    assert rows[-1] == ("cool down", "", 172.0, None)


def test_final_lap_rejects_a_held_misread_unless_its_gap_runs_long():
    texts = ["1:03.606"] * 6
    assert search.choose_official_hot_lap_time(texts, 69_703) == "1:03.606"
    assert search.choose_official_hot_lap_time(texts, 69_703, allow_held=False) is None
    assert search.choose_official_hot_lap_time(["1:09.606"], 69_650, allow_held=False) == "1:09.606"
    laps = [68_500, 69_100, 69_400]
    assert not search.final_lap_may_hold(69_703, laps)
    assert search.final_lap_may_hold(74_374, laps)
    assert search.final_lap_may_hold(74_374, [])


def test_choose_official_prefers_held_repair_when_video_gap_includes_a_pause():
    texts = ["1:44.763", "1:34.763", "1:34.763", "1:44.763"]
    assert search.choose_official_hot_lap_time(texts, 104_763) == "1:34.763"
    assert search.choose_official_hot_lap_time(texts, 104_763, allow_held=False) == "1:44.763"


def test_choose_official_repairs_frozen_overlay_four_to_three_near_race_pace():
    texts = ["1:44.640", "1:44.640", "1:54.640", "11.550", "11.594"]
    assert search.choose_official_hot_lap_time(texts, 94_895) == "1:34.640"


def test_pause_split_laps_are_long_then_short_pairs_not_single_pit_stops():
    typical_ms = 94_500
    timed = [
        (100.0, 194.5, 94_500),
        (194.5, 300.7, 106_200),
        (300.7, 383.9, 83_200),
        (383.9, 496.6, 112_700),
        (496.6, 590.1, 93_500),
    ]
    assert search.pause_split_lap_starts(timed, typical_ms) == {194.5, 300.7}
    assert search.accept_pause_overlay_time("1:34.640", typical_ms)
    assert not search.accept_pause_overlay_time("1:30.858", typical_ms)
    assert not search.accept_pause_overlay_time("1:52.694", typical_ms)


def test_choose_overlay_ocr_frames_samples_earlier_holds_for_wide_windows():
    frames = list(range(40))
    assert search.choose_overlay_ocr_frames(frames, search.OVERLAY_TIME_OCR_LIMIT) == frames[-6:]
    chosen = search.choose_overlay_ocr_frames(frames, search.OVERLAY_TIME_PAUSE_OCR_LIMIT)
    assert chosen[-search.OVERLAY_TIME_OCR_LIMIT:] == frames[-search.OVERLAY_TIME_OCR_LIMIT:]
    assert chosen[0] == 0
    assert len(chosen) == search.OVERLAY_TIME_PAUSE_OCR_LIMIT
    assert chosen[1] < frames[-search.OVERLAY_TIME_OCR_LIMIT]


def test_mentions_pit_lane_accepts_ocr_noise_around_the_label():
    assert search.mentions_pit_lane("PIT LANE")
    assert search.mentions_pit_lane("IT PIT LANE IT PIT STOP")
    assert search.mentions_pit_lane("pit-lane")
    assert not search.mentions_pit_lane("CURRENT SPEED")
    assert not search.mentions_pit_lane("PIT STOP")


def test_pit_lane_sample_times_covers_the_span_endpoints():
    assert search.pit_lane_sample_times(10.0, 10.0, 2.0) == (10.0,)
    assert search.pit_lane_sample_times(10.0, 15.0, 2.0) == (10.0, 12.0, 14.0, 15.0)
    with pytest.raises(ValueError, match="positive"):
        search.pit_lane_sample_times(10.0, 15.0, 0.0)


def test_pit_lane_crop_for_frame_scales_from_reference_geometry():
    assert search.pit_lane_crop_for_frame(1920, 1080) == (
        search.PIT_LANE_CROP_WIDTH,
        search.PIT_LANE_CROP_HEIGHT,
        search.PIT_LANE_CROP_X,
        search.PIT_LANE_CROP_Y,
    )


def test_cool_down_time_is_the_first_frame_the_lap_clock_stays_gone():
    frames = [(0.0, "long")]
    frames.extend((0.1 + index / 50, "absent") for index in range(search.LAP_DIGIT_HOLD_FRAMES - 1))
    frames.append((0.2, "other"))
    assert search.cool_down_time(frames) == 0.1
    assert search.cool_down_time([("0", "absent")] * 6) is None
    flickering = [(0.0, "long"), (0.1, "absent"), (0.2, "long")]
    flickering.extend((0.3 + index / 50, "absent") for index in range(search.LAP_DIGIT_HOLD_FRAMES))
    assert search.cool_down_time(flickering) == 0.3


def test_last_race_lap_ends_at_cool_down_with_no_time_of_its_own():
    events = [
        (10.0, "formation"),
        (20.0, 1),
        (95.5, 2),
        (172.0, "cool down"),
    ]
    rows = search.race_lap_rows(events)
    assert rows[-2][:3] == ("lap  2", "1:16.500", 95.5)
    assert rows[-1] == ("cool down", "", 172.0, None)
    assert search.with_cool_down(events[:-1], 172.0) == events
    assert search.with_cool_down(events[:-1], 90.0) == events[:-1]
    report = [visible(line) for line in search.format_race_lap_report(rows)]
    assert report[-1].startswith("cool down")
    assert "1:16.500" in report[-2]


def session_samples(race_samples):
    return search.LapSessionSamples(200.0, None, None, None, None, None, [], [], race_samples)


def test_index_race_laps_returns_structured_rows_for_race_session(monkeypatch):
    race_samples = [(float(index), ("lap", 1)) for index in range(search.RACE_MIN_LAP_READS)]
    expected_rows = [
        ("formation", "", 10.0, 20.0),
        ("lap  1", "1:18.000", 20.0, 98.0),
        ("cool down", "", 98.0, None),
    ]
    monkeypatch.setattr(
        search, "read_lap_session_samples", lambda _path, progress=None: session_samples(race_samples),
    )
    monkeypatch.setattr(search, "race_rows_from_samples", lambda *_args: expected_rows)
    assert search.index_race_laps("race.mp4") == expected_rows


def test_index_race_laps_rejects_a_qualifying_recording(monkeypatch):
    quali_reads = [(index * 10.0, ("quali", 3)) for index in range(search.RACE_MIN_LAP_READS)]
    monkeypatch.setattr(
        search, "read_lap_session_samples", lambda _path, progress=None: session_samples(quali_reads),
    )
    with pytest.raises(ValueError, match="quali.mp4"):
        search.index_race_laps("quali.mp4")


def test_parse_penalty_seconds_accepts_three_five_ten_and_longer_badges():
    assert search.parse_penalty_seconds("3s") == 3
    assert search.parse_penalty_seconds("5s") == 5
    assert search.parse_penalty_seconds("10s") == 10
    assert search.parse_penalty_seconds("15s") == 15
    assert search.parse_penalty_seconds(" 10S ") == 10
    assert search.parse_penalty_seconds("210s") is None
    assert search.parse_penalty_seconds("10") is None
    assert search.parse_penalty_seconds("") is None


def _tower_frame(player_flag=False, other_flag=False):
    frame = np.full((search.TOWER_PENALTY_CROP_HEIGHT, search.TOWER_PENALTY_CROP_WIDTH, 3), 128, dtype=np.uint8)
    frame[40:52, 30:42] = 255
    frame[40:52, 50:62] = 255
    for offset in range(6):
        frame[100:102, 20 + (offset * 12):23 + (offset * 12)] = 255

    def paint_flag(top):
        flag = np.full((20, 36, 3), 255, dtype=np.uint8)
        for row in range(20):
            cut = int(row * 36 / 20)
            flag[row, :cut] = 0
        frame[top:top + 20, 150:186] = flag

    if other_flag:
        paint_flag(36)
    if player_flag:
        paint_flag(92)
    return frame


def test_player_penalty_reads_a_three_second_badge_on_the_player_row():
    frame = _tower_frame(player_flag=True, other_flag=True)
    assert search.player_penalty_seconds(frame, read_text=lambda _image: "3s") == 3


def test_player_penalty_ignores_a_badge_on_another_drivers_row():
    frame = _tower_frame(player_flag=False, other_flag=True)
    assert search.player_penalty_seconds(frame, read_text=lambda _image: "10s") == 0


def test_player_penalty_is_unknown_when_the_player_row_is_missing():
    frame = np.full((search.TOWER_PENALTY_CROP_HEIGHT, search.TOWER_PENALTY_CROP_WIDTH, 3), 128, dtype=np.uint8)
    frame[40:52, 30:42] = 255
    frame[40:52, 50:62] = 255
    assert search.player_penalty_seconds(frame, read_text=lambda _image: "10s") is None


def test_index_race_from_samples_builds_starts_and_report_from_rows(monkeypatch):
    rows = [
        ("formation", "", 10.0, 20.0),
        ("lap  1", "1:18.000", 20.0, 98.0),
        ("lap  2", "1:16.500", 98.0, 174.5),
        ("cool down", "", 174.5, None),
    ]
    monkeypatch.setattr(search, "race_rows_from_samples", lambda *_args: rows)
    starts, report = search.index_race_from_samples("race.mp4", session_samples([]))
    assert starts == [10.0, 20.0, 98.0, 174.5]
    assert report == search.format_race_lap_report(rows)
