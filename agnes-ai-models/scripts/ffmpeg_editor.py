#!/usr/bin/env python3
"""Generate a Bash/FFmpeg script for assembling vertical video clips."""

import argparse
import json
import math
import shlex
import shutil
import sys
from pathlib import Path
from typing import Any


def _agent_data(run_data: dict[str, Any], agent_name: str) -> dict[str, Any]:
    agents = run_data.get("agents", {})
    if isinstance(agents, dict):
        agent = agents.get(agent_name, {})
    elif isinstance(agents, list):
        agent = next(
            (item for item in agents if isinstance(item, dict) and item.get("name") == agent_name),
            {},
        )
    else:
        agent = {}
    if not isinstance(agent, dict):
        return {}
    output = agent.get("output")
    return output if isinstance(output, dict) else agent


def _as_path(value: Any, label: str, base_directory: Path | None = None) -> Path:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a non-empty path")
    path = Path(value).expanduser()
    if not path.is_absolute() and base_directory:
        path = base_directory / path
    path = path.resolve()
    if not path.is_file():
        raise ValueError(f"{label} does not exist or is not a file: {path}")
    return path


def _read_run_json(run_json: Path) -> tuple[list[dict[str, Any]], Path | None, Path | None]:
    run_json = run_json.expanduser().resolve()
    try:
        run_data = json.loads(run_json.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(f"Could not read run JSON: {error}") from None
    if not isinstance(run_data, dict):
        raise ValueError("Run JSON must contain a JSON object")

    video_data = _agent_data(run_data, "video_agent")
    clips = video_data.get("clips", run_data.get("clips"))
    if not isinstance(clips, list) or not clips:
        raise ValueError(
            "Run JSON contains no video clips with file paths; use --clips to supply sample clips"
        )

    normalized_clips = []
    for index, clip in enumerate(clips, start=1):
        clip_data = {"file_path": clip} if isinstance(clip, str) else clip
        if not isinstance(clip_data, dict):
            raise ValueError(f"Clip {index} must be a path string or JSON object")
        clip_path_value = next(
            (
                clip_data[key]
                for key in ("file_path", "clip_path", "path")
                if key in clip_data
            ),
            None,
        )
        clip_path = _as_path(clip_path_value, f"Clip {index} path", run_json.parent)
        duration = clip_data.get("duration_sec")
        if duration is not None:
            if isinstance(duration, bool):
                raise ValueError(f"Clip {index} duration_sec must be a positive number")
            try:
                duration = float(duration)
            except (TypeError, ValueError):
                raise ValueError(f"Clip {index} duration_sec must be a positive number") from None
            if not math.isfinite(duration) or duration <= 0:
                raise ValueError(f"Clip {index} duration_sec must be a positive number")
        normalized_clips.append({"path": clip_path, "duration_sec": duration})

    audio_path = run_data.get("audio_path")
    if audio_path is None:
        voice_data = _agent_data(run_data, "voice_agent")
        audio_path = voice_data.get("audio_path", voice_data.get("file_path"))
    subtitles_path = run_data.get("subtitles_path")
    if subtitles_path is None:
        editor_data = _agent_data(run_data, "editor_agent")
        subtitles_path = editor_data.get("subtitles_path")

    return (
        normalized_clips,
        _as_path(audio_path, "Audio path", run_json.parent) if audio_path else None,
        _as_path(subtitles_path, "Subtitles path", run_json.parent)
        if subtitles_path
        else None,
    )


def _clips_from_args(paths: list[Path]) -> list[dict[str, Any]]:
    return [{"path": _as_path(str(path), f"Clip {index} path"), "duration_sec": None}
            for index, path in enumerate(paths, start=1)]


def _build_ffmpeg_command(
    clips: list[dict[str, Any]],
    output_path: Path,
    audio_path: Path | None,
    subtitles_path: Path | None,
) -> str:
    filter_parts = []
    labels = []
    for index, clip in enumerate(clips):
        label = f"v{index}"
        labels.append(f"[{label}]")
        video_filter = (
            f"[{index}:v:0]"
            "scale=1080:1920:force_original_aspect_ratio=increase,"
            "crop=1080:1920,setsar=1,fps=30,format=yuv420p"
        )
        duration = clip["duration_sec"]
        if duration is not None:
            video_filter = (
                f"[{index}:v:0]trim=duration={duration:.6f},"
                "setpts=PTS-STARTPTS,"
                "scale=1080:1920:force_original_aspect_ratio=increase,"
                "crop=1080:1920,setsar=1,fps=30,format=yuv420p"
            )
        else:
            video_filter += ",setpts=PTS-STARTPTS"
        filter_parts.append(f"{video_filter}[{label}]")

    filter_parts.append(f"{''.join(labels)}concat=n={len(clips)}:v=1:a=0[vbase]")
    video_label = "vbase"
    if subtitles_path:
        filter_parts.append(
            "[vbase]subtitles=filename=subtitles.srt:original_size=1080x1920[vout]"
        )
        video_label = "vout"

    command = ["ffmpeg", "-hide_banner", "-n"]
    for clip in clips:
        command.extend(["-i", str(clip["path"])])
    if audio_path:
        command.extend(["-i", str(audio_path)])
    command.extend(
        [
            "-filter_complex",
            ";".join(filter_parts),
            "-map",
            f"[{video_label}]",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "20",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
        ]
    )

    durations = [clip["duration_sec"] for clip in clips]
    total_duration = sum(durations) if all(duration is not None for duration in durations) else None
    if audio_path:
        audio_index = len(clips)
        command.extend(["-map", f"{audio_index}:a:0", "-af", "apad"])
        if total_duration is not None:
            command[-1] = f"apad,atrim=duration={total_duration:.6f}"
            command.extend(["-t", f"{total_duration:.6f}"])
        else:
            command.append("-shortest")
        command.extend(["-c:a", "aac", "-b:a", "192k"])
    else:
        command.append("-an")
    command.append(str(output_path))
    return " ".join(shlex.quote(part) for part in command)


def build_script(
    clips: list[dict[str, Any]],
    output_path: Path,
    audio_path: Path | None = None,
    subtitles_path: Path | None = None,
) -> str:
    lines = [
        "#!/usr/bin/env bash",
        "set -euo pipefail",
        "",
        'if ! command -v ffmpeg >/dev/null 2>&1; then',
        '  echo "FFmpeg is required to execute this script." >&2',
        "  exit 127",
        "fi",
        "",
    ]
    if subtitles_path:
        lines.extend(
            [
                'work_dir="$(mktemp -d "${TMPDIR:-/tmp}/ffmpeg-editor.XXXXXX")"',
                """trap 'rm -rf "$work_dir"' EXIT""",
                f"cp -- {shlex.quote(str(subtitles_path))} \"$work_dir/subtitles.srt\"",
                'cd "$work_dir"',
                "",
            ]
        )
    lines.append(
        _build_ffmpeg_command(clips, output_path, audio_path, subtitles_path)
    )
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate (but do not run) an FFmpeg 9:16 assembly script."
    )
    parser.add_argument(
        "run_json",
        nargs="?",
        type=Path,
        help="Run JSON containing video_agent.clips with file_path values",
    )
    parser.add_argument(
        "--clips",
        nargs="+",
        type=Path,
        help="Sample clip paths (alternative to a run JSON file)",
    )
    parser.add_argument("--audio", type=Path, help="Optional voiceover/audio file")
    parser.add_argument("--subtitles", type=Path, help="Optional SRT subtitles file")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("edited_vertical.mp4"),
        help="Rendered MP4 destination (default: edited_vertical.mp4)",
    )
    parser.add_argument(
        "--script-out",
        type=Path,
        help="Write the generated Bash script to this path (also prints it to stdout)",
    )
    args = parser.parse_args()

    if bool(args.run_json) == bool(args.clips):
        parser.error("provide exactly one run JSON path or --clips list")

    try:
        if args.run_json:
            clips, run_audio, run_subtitles = _read_run_json(args.run_json)
            audio_path = _as_path(str(args.audio), "Audio path") if args.audio else run_audio
            subtitles_path = (
                _as_path(str(args.subtitles), "Subtitles path")
                if args.subtitles
                else run_subtitles
            )
        else:
            clips = _clips_from_args(args.clips)
            audio_path = _as_path(str(args.audio), "Audio path") if args.audio else None
            subtitles_path = (
                _as_path(str(args.subtitles), "Subtitles path")
                if args.subtitles
                else None
            )
        output_path = args.output.expanduser().resolve()
        script = build_script(clips, output_path, audio_path, subtitles_path)
        if args.script_out:
            script_path = args.script_out.expanduser().resolve()
            script_path.parent.mkdir(parents=True, exist_ok=True)
            script_path.write_text(script, encoding="utf-8")
    except (OSError, ValueError) as error:
        print(f"Could not generate FFmpeg script: {error}", file=sys.stderr)
        return 1

    if not shutil.which("ffmpeg"):
        print(
            "Dry run: ffmpeg is not installed; the script was generated but not executed.",
            file=sys.stderr,
        )
    if args.script_out:
        print(f"Script saved to: {script_path}", file=sys.stderr)
    print(script, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
