---
name: camera-capture
description: Take pictures or a video of the LaMetric TIME with a Mac camera (the built-in one or an iPhone as a Continuity Camera), split a video into frames, list the cameras, and delete what was kept. Use when asked to "take a picture of the clock", "film the clock", "record the clock for 20 seconds", "split the video into frames", "which cameras are there", "measure the real dip", or before a calibration run. Do NOT use to score the synthetic set (make camera-synth) or to read the screen from a picture (python -m camera.cli read / find).
---

# Camera capture

The camera check (`docs/design/camera-check.md`) needs real pictures of the clock: to measure the
real gap between lit pixels, and later to calibrate. This skill takes them. Everything it keeps
goes in the state folder (`camera/captures/`, outside the repo), never in git.

## Before the first run

- **Camera access is the owner's step.** The first run asks macOS for camera access for the app
  that runs the command (Terminal, the editor), and that first run always fails. The owner allows
  it in System Settings > Privacy & Security > Camera, then runs it again. The tool says so in an
  `ev=camera_open_failed` line. Don't try to grant it yourself.
- **The camera light comes on** while it runs. Say so before running it, since it sees the room.
- **Pick the camera by name or id**, never by number: an iPhone joining shifts the numbers. With
  one camera, no `CAMERA=` is needed.

## Scripts — when to use each

| Command | What it does | When to use |
|---|---|---|
| `make camera-devices` | Lists the cameras macOS sees, with OpenCV's number, name and id | First, and whenever an iPhone joins or leaves |
| `make camera-snap CAMERA=<name or id> N=3` | Waits 15 frames for exposure to settle, then saves a burst of N JPEGs | A still of a frame on the clock; a burst evens out LED flicker |
| `make camera-record SECONDS=20 CAMERA=<name or id>` | Records a video at the camera's measured frame rate | Watching frames change, or a scrolling text |
| `make camera-split VIDEO=<file> EVERY=0.2` | Saves one frame every EVERY seconds of the video (0 keeps every frame) | Turning a video into pictures for `camera.cli find` / `read` |
| `make camera-dip IMAGE=<jpg> CORNERS=x1,y1,...,x4,y4` | The dip between lit side-by-side pixels on a real picture, with the same sampler `diagnose` uses on made-up ones; also says if the lit pixels are clipped to white | After a snap of the clock showing text (its own clock face is enough, no push needed). The corners are the screen's outer corners, top-left first, clockwise; read them off the picture |
| `python -m camera.cli snap --dim 20 --camera <name>` | A burst with the clock dimmed to a manual brightness; the clock always goes back to its own brightness and mode after, even on an error | When the lit pixels come out clipped to white |
| `python -m camera.cli sweep --levels 5,10,20,40,75 --camera <name> [--corners ...] [--calibrate]` | At each clock brightness: a burst, the corners (the finder's, else the ones given), and the dip; then the clock goes back. `--calibrate` shows the calibration frame meanwhile (a solid 8x8 icon and dots to the edge) so the finder places the screen in every picture, then sends the usage frames back | Choosing the brightness the camera reads at. Keep the camera still and the whole clock in view: the corners only fit while the view does not move |
| `make camera-diagnose N=500 SEED=5` | Which finder step missed on a scored synthetic set, and the dip between lit pixels | Comparing the made-up pictures with real ones |
| `make camera-clean` | Deletes `camera/captures` and `camera/debug` in the state folder, nothing else | When the pictures are no longer needed |

All of them run `python -m camera.cli <command>`; `--help` on each gives the flags.

## Changing the clock

`--dim`, `sweep` and `--calibrate` change the live clock (its brightness, or what it shows) for a few seconds. Ask the owner the first
time in a session. The log shows `ev=clock_display_saved` and `ev=clock_display_restored`; an
`ev=clock_display_restore_failed` line names the command that puts it back. With `--calibrate` the log also shows `ev=clock_calibration_shown` and `ev=clock_usage_frames_back`.

## Privacy

A picture shows the room. Keep pictures in the state folder; never commit one, and never put one
on a page or in a pull request without the owner's yes. Delete them with `make camera-clean` once
they are measured.
