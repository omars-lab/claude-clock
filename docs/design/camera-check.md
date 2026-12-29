# Camera check: read what the clock really shows

Draft, 2026-12-28. A tool that watches the LaMetric TIME through a camera and reports what its screen shows, so Claude can push frames and check them without a person looking.

**Why it is needed.** The clock's API answers "ok" even when it draws nothing. The My Data (DIY) app answers ok and ignores an update when it is not in Push mode, and shows only the first frame when frames have no `index` ([delivery options](delivery-options.md)). No device endpoint reports what is on the screen. `GET /api/v2/device/display` returns brightness, brightness mode, width, height, display type and screensaver settings only ([LaMetric docs: Display](https://lametric-documentation.readthedocs.io/en/latest/reference-docs/device-display.html)). The streaming API writes pixels to a LaMetric SKY and reads nothing back ([LaMetric docs: Streaming API](https://lametric-documentation.readthedocs.io/en/latest/reference-docs/device-stream.html)). A camera is the only way to see the screen.

**How it is built.** Work on synthetic images first. The tool draws the clock's dot screen from known frames and puts it in a scene in many ways. Then it scores the detector against that known truth. The real camera comes only after the detector meets its targets on the synthetic set.

## 1. The goal and what "good enough" means

**The goal.** Given a camera pointed at the clock, report for each moment whether the screen is in view, whether it is lit, and what it shows: the 37×8 dot grid, the icon (present or absent, and its colours), the text, or a goal bar. Given the frames that were sent, report whether the clock shows them, in order.

**Targets.** Every target is measured on the synthetic set, with a fixed seed, and holds only inside the variation ranges in section 3. Images outside those ranges go in a separate "stress" set. The stress set is reported but has no target.

| Id | Target | Measure |
|---|---|---|
| T1 | The screen is found when it shows the calibration frame and is fully in view | Found in ≥ 99% of those images; every corner within 0.5 dot pitch of the truth |
| T2 | The grid read is correct | ≥ 98% of all cells right, **and** ≥ 90% of images with every cell right. Most cells are off, so the cell rate alone is weak. |
| T3 | Frame text is identified | The exact text in ≥ 95% of text frames (goal frames excluded, see T6) |
| T4 | A blank or off clock is never reported as showing text | 0 images of a blank or off screen reported as `text` or `goal` |
| T5 | "Compare to what was sent" never confirms a wrong frame | 0 false matches on blank or off images; ≤ 1% false matches when the sent text differs from the shown text by one character ("7d 39%" against "7d 38%") |
| T6 | A goal bar's fill is read | Fill within 1 column in ≥ 95% of goal images. The goal frame's look is assumed (section 3), so this target is provisional until the real look is known. |
| T7 | A partly cut-off screen is never read as a whole one | ≥ 95% of cut-off images reported as `partly_visible`; none reported as `read` with a wrong grid |
| T8 | A read is fast enough to follow the screen | One read in under 200 ms on the Mac (so 5 reads a second) |
| T9 | It works on the real clock | After the synthetic targets pass: of 20 known pushes, ≥ 19 confirmed, and no wrong frame confirmed |

When T1 to T9 pass, the work is done. Anything else found on the way is a backlog line.

## 2. The pipeline

Each step is a plain function with arrays in and arrays out, so the synthetic set and the camera feed run through the same code.

1. **Capture.** Take a short burst of camera frames (3 by default). Averaging the burst evens out LED flicker and noise (section 8).
2. **Find the screen.** Use the saved calibration (section 5) when there is one. Find the screen afresh only during calibration and in the synthetic "find" mode. Finding has two steps:
   - **Coarse.** Blur the image and keep the brightest pixels, then close the gaps between dots with a kernel about one dot pitch wide, so the lit dots merge into one blob. Take the contours, and keep the blob whose rotated rectangle (`cv2.minAreaRect`, which allows for rotation) has a long, thin shape. `cv2.approxPolyDP` reduces a contour to a few corners ([OpenCV tutorial: contour features](https://github.com/opencv/opencv/blob/4.x/doc/py_tutorials/py_imgproc/py_contours/py_contour_features/py_contour_features.markdown)).
   - **Exact.** Inside that region, find each lit dot as a small blob (`cv2.connectedComponentsWithStats`). Work out the dot pitch from the distance to each dot's nearest neighbours, and give each dot a whole-number column and row. Then fit a homography from (column, row) to image position over all lit dots, using RANSAC so stray bright spots are dropped. The screen's corners are where the grid's (0, 0), (W, 0), (W, 8) and (0, 8) land.
   - **Why not the rectangle alone.** The coarse blob covers only the lit dots. With short text, such as "idle", the blob is far smaller than the screen. The grid fit uses dot spacing, so it can reach columns that are dark.
   - **Where row 0 and column 0 are.** The grid fit gives the pitch and the tilt, but not the origin. Only lit dots show, so it cannot tell which dot is in column 0 or row 0. Ordinary frames do not settle it. The repo's own icons in `art/` leave row 7 and column 7 dark, and one animation frame lights only columns 1 to 5, so the lit area moves from frame to frame. One cell wrong is one pitch wrong, which fails T1 and shifts every later read.
   - **The anchor: a calibration frame.** Calibration sends one notification whose icon is a solid, fully lit 8×8 block, with text after it. A notification's icon can be sent as binary data, not only as an id ([LaMetric docs: Notifications](https://lametric-documentation.readthedocs.io/en/latest/reference-docs/device-notifications.html)), and the repo already sends notifications. The solid block's top-left dot is (0, 0), and its rows are 0 to 7. That fixes the origin. It is a push to the clock, so the calibrate command shows what it will send, and runs only when the owner starts it. Whether the clock draws a binary icon edge to edge is a live check (open question 2). If it does not, the click fallback (section 5) sets the origin.
3. **Warp.** `cv2.getPerspectiveTransform` turns the 4 corners into a 3×3 matrix, and `cv2.warpPerspective` maps the screen to a straight W×8 grid at 10 pixels per cell ([OpenCV tutorial: geometric transformations](https://github.com/opencv/opencv/blob/4.x/doc/py_tutorials/py_imgproc/py_geometric_transformations/py_geometric_transformations.markdown)).
4. **Read the dot grid.** Take the mean of a small disc at each cell's centre, about 0.3 of the cell wide, not the whole cell. This keeps glow and moiré from the edges out of the reading. That gives a W×8 array of brightness values and colours. Then:
   - **The contrast gate comes first.** If the brightest cells are not clearly brighter than the darkest (both a fixed floor and a ratio to the "on" level saved at calibration), the screen is `blank`. No threshold is run. Any threshold always splits the cells into two groups, so without this gate it would make up lit cells on a dark screen. T4 depends on this gate.
   - **On or off.** Split the cell values with Otsu's method. Where glare makes one side of the screen brighter, first subtract a smooth background worked out from the off cells. This is the same idea as an adaptive threshold, where each pixel's threshold comes from the region around it ([OpenCV tutorial: thresholding](https://github.com/opencv/opencv/blob/4.x/doc/py_tutorials/py_imgproc/py_thresholding/py_thresholding.markdown)). Each cell also gets a confidence: how far its value is from the threshold.
   - **Colour.** Text dots are white ([LaMetric tech specs](https://lametric.com/en/time/tech-specs)), so the tool uses them as the white reference to remove the camera's colour cast before it reads the icon's colours.
5. **Split the icon from the text.** Columns 0 to 7 are the icon area. If those cells are coloured, or form a block apart from the text, they are an icon. Otherwise the text may use the full width; the tech specs allow white text "on full width". The tool reports the icon as present or absent, its 8×8 colour grid and its main colours. It does not name the icon. Our icon is an animation from the LaMetric gallery whose pixels are not in this repo, and an animation changes from moment to moment.
6. **Match the text.** The text area is matched against a glyph table (section 3). There are two ways:
   - **Open read.** Cut the text area at blank columns, and match each piece to the nearest glyph by how many cells differ.
   - **Compare to what was sent.** Draw the expected text with the glyph table at every horizontal offset, and keep the offset where the fewest cells differ. The frame matches when that count is under a limit **and** clearly lower than for the next-best candidate text. This works on scrolled text, needs no cutting, and is the mode T5 and T9 measure.
7. **Follow the frame rotation over time.** The DIY app shows the frames in `index` order ([lametric/device.py](../../lametric/device.py)). The tool reads about 5 times a second. A run of reads that agree is one shown frame. If the text area moves sideways by whole columns from read to read, the frame is scrolling: the tool lines up the reads and joins them into one strip, then reads the strip. Reads in between frames (the change animation, if there is one) are marked `moving` and dropped. The result is the order of frames seen, with how long each one stayed, compared in a loop against the frames sent. If a read matches none of the sent frames, it is marked `other`, for example when the clock has moved on to another app.
8. **Report.** Section 4.

## 3. The synthetic generator

The generator makes images whose right answer is known. Each image is decided by one seed, so a run with the same seed gives the same images.

### 3.1 From a frame to a W×8 grid

- **Input.** A frame exactly as `lametric/frames.py` builds it: `{"icon", "text"}` or `{"icon", "goalData": {start, current, end, unit}}`. The text corpus is every text `frames.build` can make: `5h 39%`, `7d 100%`, `R 2:05`, `930.5M`, `$12`, `WAIT 10`, `idle`, `working`, `waiting`, `done`. It also adds random strings from the same characters, and one-character near misses for T5.
- **Characters needed.** Digits `0-9`; `h d R M K B W A I T % : $ .`; space; and the letters of `idle working waiting done`.
- **Glyph table.** A glyph table is one data file per font. Each glyph is a variable-width bitmap with up to 8 rows, plus the spacing between glyphs. The stand-in font and the learned font use the same format, so swapping fonts changes data, not code.
  - **Now: a stand-in font.** We draw a small 3×5 table for the characters above, kept in the repo. No LaMetric font is documented anywhere (not found). Tom Thumb, a BSD-licensed 3×5 font, is the reference if a fuller set is ever needed ([tinyfont: Tom Thumb](https://www.github.com/tinygo-org/tinyfont/blob/release/tomthumb.go)).
  - **Later: learned from real captures.** After a known push, the tool reads the stable grid. It cuts the text at blank columns, and pairs each piece with its character when the counts agree. Each glyph is the vote of at least 3 samples. The learned table is written by the learner alone and marked as generated.
- **Placement.** It is not known whether the clock centres short text, left-aligns it, or how wide the text area is beside the icon (not found). Placement is therefore a generator setting: centred, left, or any scroll offset. The matcher accepts any offset. Text wider than the area is drawn as a scroll, a sequence of offsets one column apart.
- **Icon.** A stand-in from the 8×8 grids in `art/`, given random colours, or no icon.
- **Goal frame (assumed).** The DIY help page shows a goal frame only in a picture; its text says only "frame with the progress indicator" ([LaMetric help: My Data DIY](https://help.lametric.com/support/solutions/articles/6000225467-my-data-di)). The stand-in draws the icon, the value as text, and a one-row bar on the bottom row filled in proportion to current over end. This is a guess, marked as such in each truth file, and replaced once the real look is captured.
- **Grid width.** W is a setting, 37 by default. The tech specs say "37 x 8 white screen with 8 x 8 color section at the left" ([LaMetric tech specs](https://lametric.com/en/time/tech-specs)). That reads as 37 columns that include the icon. The screen area of 19.5 × 4.2 cm gives square dots (about 5.3 mm each way) only if 37 includes the icon. A comparison page describes 37×8 plus a separate 8×8 section ([Divoom comparison](https://divoom.com/blogs/product-compare/divoom-times-gate-vs-lametric-time), seen only as a search snippet). The display endpoint's `width` and `height` settle it with one call, which is the first live check.

### 3.2 From a grid to a dot image

Each cell becomes a square dot on a dark face, drawn at 8 times the final size and then shrunk, so aliasing and moiré appear as they would on a real sensor:

- **Lit dots.** Squares with a soft edge, half-side 0.38 to 0.46 of the pitch, so the gap between neighbours is thin, as on the real clock (first camera pictures, 2026-12-28: lit neighbours dim only 20 to 30% between them). Round dots were the first guess; see `docs/issues/camera-square-pixels.md`. Text is white and icon dots take their colour. A soft glow is added, a Gaussian of 0.2 to 0.6 pitch at 0 to 40% strength.
- **Off dots.** 0 to 8% of the lit level. Whether unlit dots show through the screen is not known (not found), so the range includes none.
- **The clock's body.** A dark border around the screen, 0.5 to 2 pitch wide, slightly lighter than the screen face, with a soft edge.

### 3.3 The scene and its ranges

The dot image is placed on a made-up room background: gradients, noise, random rectangles, and some bright spots such as a lamp or a window. No real photos are used, so the set holds nothing private. Each variation is drawn on its own from its range:

| Variation | In range (targets hold) | Stress set (reported only) |
|---|---|---|
| Image size | 1280×720 and 1920×1080 | 640×480 |
| Screen width in the image | 15% to 80% of the image width (about 5 to 28 pixels per dot at 1280) | 8% to 15% |
| Position | Anywhere with the whole screen in view | |
| Rotation in the image plane | ±15° | ±30° |
| Perspective tilt | Turned ±35°, tipped ±25° | ±50° |
| Focus blur | Gaussian, 0 to 0.35 pitch | up to 0.6 |
| Motion blur | 0 to 0.25 pitch, any direction | up to 0.5 |
| Clock brightness | Lit level 0.3 to 1.0 (the clock dims itself) | 0.15 to 0.3 |
| Camera exposure | Gain 0.5 to 2.0, clipped at white | up to 3.0 |
| Colour cast | ±15% per channel | ±30% |
| Glare | An elliptical bright patch over 0 to 40% of the screen, strength 0 to 0.5 | up to 0.8 |
| Noise | Gaussian, sigma 0 to 8 (of 255), then JPEG quality 50 to 95 | sigma up to 16 |
| Flicker bands | 0 to 3 dimmer horizontal bands, 0 to 50% darker, which is what LED drive and a rolling shutter may cause | |
| Cut off | 15% of images: 5% to 40% of the screen outside the image | |
| Screen state | 70% text, 10% goal, 10% blank (lit app, no dots), 5% off (dark, no glow), 5% another app's look | |

### 3.4 The truth saved with each image

One JSON file per image, beside the PNG:

- the seed, and every variation value drawn;
- the frame as sent, and the scroll offset;
- the true W×8 grid (on or off, and colour, per cell);
- the 4 screen corners in image pixels, and the share of the screen in view;
- the state: `text`, `goal`, `blank`, `off`, `other` or `partly_visible`;
- `"assumed": true` on the parts drawn from a guess (the goal bar, the stand-in font, text placement).

### 3.5 The scoring script

The script runs the pipeline on each image in two modes:

- **Find.** No calibration. Every image in this mode shows the calibration frame (solid icon, then text), as live calibration does, and the screen is found afresh. It measures T1 and T7.
- **Read.** Starts from the true corners, moved by up to 0.3 pitch to act like a saved calibration that has drifted. It measures T2 to T6, and runs on every state, including blank and off, which have no screen to find.

The script writes a summary JSON, prints a table of each target with its result, and breaks the numbers down by each variation, such as cell accuracy by screen size or by tilt. That shows which range is weak. It exits non-zero when a target is missed, so `make` fails loud. The set sizes are 2,000 images for the full run and 200 for the test run.

## 4. The output

- **An `ev=` log line for each read**, in the repo's usual form and log file: UTC time, process id, then key=value. For example:
  `2026-12-28T23:05:01Z pid=4242 ev=camera_read n=17 state=read kind=text text="7d 39%" conf=0.97 cells_on=41 ms=84`.
  It also logs `ev=camera_open`, `ev=camera_calibrated`, `ev=camera_no_screen`, `ev=camera_frame_seen` (one per shown frame, with its duration) and `ev=camera_compare` (`result=match|mismatch|missing`). Each blocking camera call is logged before and after, with a timeout line `ev=camera_timeout` if it hangs.
- **A text picture of the grid**, for a person or for Claude to read in the terminal:
  ```
  ..OO.... | ..###.#.#....###..###.#......
  .OOOO... | ....#.##.....#.#..#.#........
  ```
  (two of the 8 rows shown). It uses one character per cell, with `#` for on and `.` for off, a bar between the icon area and the text, and a letter for the icon's main colour.
- **A JSON result per read**, one line each on standard output: time, read number, `state` (`no_screen`, `partly_visible`, `blank`, `read`), `kind` (`text`, `goal`, `other`), the grid as 8 strings, the icon (present, main colours), the text with its confidence, the goal fill, and the scroll offset. These three states are kept apart on purpose. `no_screen` means the saved corners no longer show a screen grid: the camera or the clock moved. `blank` means the screen is in view but dark. A dark screen gives auto-detect nothing to find, so only the saved corners can tell `blank` from `no_screen`.
- **"Compare to what was sent" mode.** It takes the frames the pusher last sent, watches for one full rotation, and reports each frame as `match`, `mismatch` (with what was seen instead) or `missing`, plus any extra frame seen. The pusher keeps only a hash of what it last sent today, so it must also save the frames themselves. Those frames are what really went to the clock, so saving them stores a fact, not a worked-out value. The mode also takes frames from a file or from `lametric frames`.

## 5. Calibration

The camera and the clock usually stay put, so the screen's corners are found once and saved.

- **Auto-detect first.** `camera calibrate` sends the calibration frame (section 2, step 2) and reads a burst while it shows. It finds the corners (section 2, step 2) and records the "on" brightness level for the contrast gate. It then reads the grid once and prints the text picture, so the result can be checked.
- **4-corner click as the fallback.** The headless OpenCV build has no windows ([PyPI: opencv-python-headless](https://pypi.org/project/opencv-python-headless/)), so `cv2.imshow` cannot take the clicks. Instead, the tool saves one still to the state folder and serves a small page on the loopback address only, using Python's standard library. The person clicks the 4 corners, and the page sends them back. The tool also takes `--corners x1,y1,...,x4,y4`, so Claude can read the corners off the still and pass them in. The still is deleted once the corners are saved.
- **What is saved** goes in `camera/calibration.json` under the repo's state folder (`$CLAUDE_CLOCK_STATE`, by default `~/.local/state/claude-clock`), not in the repo. It holds the 4 corners, W, the "on" level, the image size and the camera's identity. The camera's identity is its unique ID, not its index, because the index can change (section 8).
- **When it goes stale.** Each read checks that the warped image still has the dot grid's spacing. If it does not, the state is `no_screen` with a line that names the fix: "run `make camera-calibrate`". The tool never moves the corners on its own.

## 6. Where the code lives

- **Folder.** A `camera/` package in this repo: `capture.py`, `find.py`, `grid.py`, `glyphs.py`, `track.py`, `synth.py`, `score.py`, `calibrate.py` and `cli.py`, plus `camera/fonts/standin.json`. It uses `lametric.state` for the state folder and the `ev=` log, so both live in one place.
- **Dependencies.** `opencv-python-headless` and `numpy` go in an optional uv dependency group, `camera`, pinned to exact versions like the rest of `pyproject.toml`. They are not part of the main install, so the `lametric` command that every session's hooks run stays small. Install only one OpenCV package in an environment, because they all share the `cv2` name ([PyPI: opencv-python-headless](https://pypi.org/project/opencv-python-headless/)).
- **Make targets.**
  - `camera-synth`: make the full synthetic set (`N=2000`, `SEED=1`) in the state folder and score it; fails when a target is missed.
  - `camera-test`: the camera unit tests and the 200-image scoring run, with `uv run --group camera`.
  - `camera-calibrate`: section 5.
  - `camera-live`: read for `SECONDS=60`, printing text pictures and JSON; `SENT=last` turns on compare mode.
- **Tests stay apart.** `make test` runs with the `dev` group only. So `pyproject.toml` gets `testpaths = ["tests"]`, and the camera tests live in `camera/tests/`, run only by `camera-test`. No test is skipped quietly when OpenCV is missing. The repo has no CI; the pre-push hook is the gate, and `camera-test` joins `pre-push`.

## 7. Test plan (synthetic images only, no camera)

Every test makes its own images in a temporary folder from a fixed seed, so no camera, clock or saved file is needed.

- **Renderer.** A known frame gives the expected grid, such as "7d 39%" in the stand-in font. The glyph table round-trips. A scroll offset moves the grid by exactly that many columns.
- **Generator.** The same seed gives the same image and truth. Every variation stays inside its range. Cut-off images flag the right share in view.
- **Finder.** On clean images and on one image per variation at the edge of its range, the calibration frame's corners land within 0.5 pitch, with row 0 and column 0 in the right place. On an image without the solid icon, the finder stops with "show the calibration frame" instead of guessing the origin.
- **Grid read.** Clean images read with every cell right. Blank and off images give `blank`, never `text` (T4), including with glare and noise at the top of their ranges.
- **Text match.** Open read and compare mode both get the corpus right. Each one-character near miss is rejected (T5).
- **Tracker.** A made-up sequence of reads (3 frames, one of them scrolling, with change animations between) gives the right order and lengths.
- **Scoring gate.** The 200-image run meets T1 to T8. The test fails with the target's name and its number when one is missed.
- **Speed.** One read of a 1280×720 image takes under 200 ms (T8).

## 8. Risks and open questions

**Risks**

- **Moiré on the dot grid.** When the camera's pixels line up badly with the dots, false patterns appear. Mitigations: sample only each cell's centre; drawing at 8× and shrinking puts moiré in the synthetic set; a little defocus helps on the real camera. The stress set shows the smallest screen size that still reads.
- **Auto exposure.** OpenCV's macOS camera backend sets only width, height, frame rate and format; it has no exposure or white-balance control ([OpenCV source: cap_avfoundation_mac.mm](https://github.com/opencv/opencv/blob/4.x/modules/videoio/src/cap_avfoundation_mac.mm)). The camera sets exposure for the room, so the LEDs may glow into each other in a dark room, or look dim beside a bright window. Mitigations: thresholds relative to each read, the contrast gate's ratio, and averaging the burst. One more option needs the owner's yes, because it changes the clock: set the clock's brightness to manual for a check run. `PUT /api/v2/device/display` takes `brightness` 0 to 100 and `brightness_mode` "manual" ([LaMetric docs: Display](https://lametric-documentation.readthedocs.io/en/latest/reference-docs/device-display.html)).
- **Frame rate against scroll speed.** The scroll speed is not documented (not found). The phone app has a "text scroll animation" setting (the App Store listing, seen only as a search snippet). At 5 reads a second, a scroll faster than about 5 columns a second skips columns between reads. Mitigations: the strip joiner accepts any whole-column shift, and the camera's frame rate is the limit (usually 30 a second). The first live trial measures the speed.
- **LED flicker.** LED screens are often driven in fast pulses, and a rolling shutter can then catch dark bands. LaMetric does not document how it drives its LEDs (not found). The synthetic set has flicker bands, and the burst average evens them out.
- **Frame timing.** The DIY help page says a frame's optional `duration` has "a limit of 10 seconds" and "works only with frames that do not scroll" ([LaMetric help: My Data DIY](https://help.lametric.com/support/solutions/articles/6000225467-my-data-di)). One user's forum post says each frame shows for 4 seconds by default ([LaMetric forum](https://help.lametric.com/support/discussions/topics/6000054946)); this is not from LaMetric. The tracker measures each frame's time; it does not assume 4 seconds.
- **Camera access on macOS.** The first `cv2.VideoCapture` asks for camera access. The grant goes to the app that starts Python, such as Terminal or the editor, and is changed in System Settings, Privacy & Security, Camera. OpenCV prints "not authorized to capture video ... requesting", asks for access, and then fails that first open anyway, so the first run always fails: grant access, then run again. The prompt shows only when OpenCV runs on the main thread. When access was refused, it tells you to run `tccutil reset Camera` or change the setting ([OpenCV source](https://github.com/opencv/opencv/blob/4.x/modules/videoio/src/cap_avfoundation_mac.mm); [OpenCV forum](https://forum.opencv.org/t/opencv-not-authorized-to-capture-video-status-0-requesting/8512)). The owner grants this once, which is a step on his side. OpenCV prints these messages itself and only reports that the camera did not open, so the tool cannot tell a refusal from a busy camera: it writes one `ev=camera_open_failed` line that names both fixes (`camera/capture.py`).
- **Which camera is which.** OpenCV numbers cameras by sorting them by unique ID ([OpenCV source](https://github.com/opencv/opencv/blob/4.x/modules/videoio/src/cap_avfoundation_mac.mm)), and gives no names. When an iPhone joins as a Continuity Camera, the numbers can shift. So `camera devices` lists names and unique IDs from `system_profiler SPCameraDataType`, sorted the same way. Calibration saves the unique ID, and each run looks up its number. If the saved camera is missing, the tool stops with an error that names it. Continuity Camera needs iOS 16 and macOS Ventura 13 or later, an iPhone XR or newer, the same Apple Account with two-factor sign-in, Bluetooth and Wi-Fi on, and it works wired or wireless ([Apple: Continuity Camera](https://support.apple.com/en-us/102546)). Apple does not promise that every Mac app sees it. Whether OpenCV sees it, and whether `system_profiler` lists it, is not found and is checked live.
- **Privacy.** The camera sees the room. By default no image is kept: a read keeps only the W×8 grid and the JSON. `--debug` saves only the warped screen, which is 370×80 pixels of dots. `--debug-full` saves whole frames. Both write only to `camera/debug/` in the state folder, outside the repo, and `make camera-clean` deletes them. The calibration still is deleted once the corners are saved. The live run lasts only for `SECONDS` and never runs as a background job, and the camera's light shows while it runs. The synthetic set uses made-up rooms only.

**Open questions** (each settled by a capture or one call, in this order)

1. Is the screen 37 columns including the icon? One call: `GET /api/v2/device/display`, `width` and `height`.
2. Does a notification with a solid 8×8 binary icon light all 64 icon dots? One notification, one capture. If not, the click fallback sets the origin at calibration.
3. What does a goal frame look like? One capture of a pushed goal frame.
4. Is short text centred or left-aligned? Does lowercase look different from capitals? How wide is the text area beside the icon? Answered by the captures that teach the glyphs.
5. How fast does text scroll, and is there an animation between frames? Answered by the first live trial.
6. Can the learned glyph table be committed to the repo? It copies the shapes of LaMetric's own font. Until that is answered, it stays in the state folder.
7. May a check run set the clock's brightness to manual? That changes the clock, so it needs the owner's yes.

## 9. Work list, in build order

| # | Work | Hours |
|---|---|---|
| 1 | The `camera` dependency group, the `camera/` package, the make targets, and `testpaths` | 1 |
| 2 | The stand-in glyph table, and frame-to-grid drawing (text, stand-in icon, assumed goal bar, scroll offsets) | 2 |
| 3 | The dot image, the scene variations, and the truth files, with a fixed seed | 4 |
| 4 | The screen finder: coarse blob, then the grid fit | 5 |
| 5 | Warp, the cell read, the contrast gate, and colour | 3 |
| 6 | Text match: open read and compare mode | 3 |
| 7 | The scoring script, the target gate, and the breakdown by variation | 2 |
| 8 | Tune on the synthetic set until T1 to T8 pass | 4 to 8 |
| 9 | Camera capture: device list by unique ID, permission messages, `ev=` lines and timeouts | 2 |
| 10 | Calibration: the calibration notification, auto-detect, the click page and `--corners`, and the saved file | 4 |
| 11 | The frame tracker and the scroll joiner | 4 |
| 12 | The pusher saves the frames it sent; compare mode | 1.5 |
| 13 | First live checks: open questions 1 to 5 (needs the clock and the owner's camera grant) | 1 |
| 14 | Learn glyphs from known pushes (the owner sees each push first) | 3 |
| 15 | Live trial: 20 known pushes, T9, then tune | 3 |

The total is about 42.5 to 46.5 hours. Items 1 to 8 need nothing from the owner. The owner's steps start at item 13: grant camera access once, point the camera at the clock, and approve the known pushes.
