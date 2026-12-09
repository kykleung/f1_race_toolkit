---
name: align-videos
description: >-
  Open f1_search_frame.py so a person can narrow down a sync timestamp.
  Use when finding lights-out, editing mask.png, or changing that script.
---

# Align videos

The user finds the sync time by hand in two GUI windows. Leave `f1_23_search_start_frame.py` and `f1_23_search_matching_frame.py` alone unless the user names them. Do not open the video files in the editor.

## Two windows

When asked to open the footage, background one process per file:

```bash
python f1_search_frame.py jackey.mp4 &
python f1_search_frame.py keith.mp4 &
```

Use the paths the user gave. Stop after the windows are up. The timestamp comes from the user narrowing down inside each window, not from the agent.

## Lap index

Opening the window indexes laps. It reads the top-left counter from keyframes, then decodes only the short span around each change.

Qualifying is a single `LAP` digit (`0`–`5`). `0` is the out-lap. A step that holds is a flying-lap start. The top-right clock separates the out-lap, the hot laps, and the in-lap. After session time expires the tower digit can drop while the car is still flying; a long-to-short clock restart with no digit is another hot-lap start, not an in-lap. When that clock has reached a minute with the digit already gone, and then stays away for 10 seconds or through the end of the file, that disappearance ends the hot lap. From the line until the tower disappears the clock holds the lap time, and the printed time is those held digits. A file that opens mid-out-lap synthesises that out-lap from the first digit; the first plus-one is the hot-lap start, and when that clip also ends on a final plus-one with no further step, that last step is the in-lap. Keyframe digit steps may span up to 20 seconds.

A race counter reads `LAP current / total`. The formation lap is the banner `FORMATION LAP`. The banner becomes lap 1 on the grid. Lap 1 in the index is the last frame where the five red lights are still lit. Later steps are the start/finish crossings. The last lap's time is the lap clock in the moment before that clock leaves. The next row is `cool down`, on the first frame the clock is gone, with no lap time. That is the frame after the finish line. Qualifying is a single lap digit and has no start lights, so the red-light search does not run. The status line names the step in progress: keyframes, lap changes, the red lights, cool down, then lap times. Race-counter crops and digit templates live next to the qualifying ones in `f1_search_frame.py`.

The slider under the lap buttons scrubs the lap under the playhead, from its start through the frame before the next start. The last segment runs to the end of the video, including cool down when a race has one. The finished index enables the slider.

## Lights-out scoring

`mask.png` sits at the repo root. The script scores red inside the mask (closeness to pure red blended with red dominance, minus a nearby-pixel penalty) and can walk forward to the last stable frame before the drop. The drop is 70% of the peak and at least 0.07, held for two frames. Change these thresholds only when editing this script, and update this skill in the same change.

While indexing a race, lap 1 is the last frame with the five red lights still lit. The lap clock start is already known, so the score only reads the few seconds just before that.

## Done

Each recording has a search window open, or the user has supplied one sync timestamp per file. Pass those timestamps to the split-screen skill. Do not invent them.
