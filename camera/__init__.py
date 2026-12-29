"""The camera check: read what the LaMetric clock really shows (docs/design/camera-check.md).

Needs the `camera` dependency group (OpenCV and numpy): `uv sync --group camera`, or run through
`make camera-test` / `make camera-synth`, which use `uv run --group camera`.
"""
try:
    import cv2  # noqa: F401
    import numpy  # noqa: F401
except ModuleNotFoundError as e:  # fail loud, and name the fix
    raise ModuleNotFoundError(
        f"the camera check needs {e.name}, from the camera dependency group: run `uv sync --group camera` "
        "or use `make camera-test`") from e
