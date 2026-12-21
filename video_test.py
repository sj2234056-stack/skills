#!/usr/bin/env python3
"""Create a five-second vertical MP4 with a slow zoom from cat_scene1.png."""

import shutil
import subprocess
import sys
from pathlib import Path


def main() -> int:
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        print("ffmpeg is not installed or is not on PATH.", file=sys.stderr)
        return 2

    script_dir = Path(__file__).resolve().parent
    image_path = script_dir / "cat_scene1.png"
    video_path = script_dir / "cat_video.mp4"
    if not image_path.is_file():
        print(f"Input image not found: {image_path}", file=sys.stderr)
        return 2

    command = [
        ffmpeg,
        "-hide_banner",
        "-y",
        "-loop",
        "1",
        "-framerate",
        "25",
        "-i",
        str(image_path),
        "-vf",
        "zoompan=z='min(1+on*0.00064,1.08)':"
        "x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
        "d=1:s=1080x1920:fps=25,format=yuv420p",
        "-frames:v",
        "125",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "20",
        "-movflags",
        "+faststart",
        str(video_path),
    ]

    try:
        subprocess.run(command, check=True)
    except subprocess.CalledProcessError as exc:
        print(f"ffmpeg failed with exit status {exc.returncode}.", file=sys.stderr)
        return exc.returncode

    print(f"Video saved to {video_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
