#!/usr/bin/env python3
"""Collect agent prompts into a timestamped pipeline log."""

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


PIPELINE_ORDER = (
    "master_manager",
    "research_agent",
    "trend_agent",
    "story_agent",
    "character_agent",
    "image_agent",
    "voice_agent",
    "video_agent",
    "editor_agent",
    "growth_agent",
    "upload_agent",
)

LIVE_TEXT_AGENTS = frozenset(
    {
        "master_manager",
        "research_agent",
        "trend_agent",
        "story_agent",
        "character_agent",
        "growth_agent",
    }
)
LIVE_STUB_AGENTS = frozenset({"image_agent", "voice_agent", "video_agent", "editor_agent", "upload_agent"})
API_URL = "https://apihub.agnes-ai.com/v1/chat/completions"
MODEL = "agnes-2.5-flash"

SCRIPT_DIRECTORY = Path(__file__).resolve().parent
AGENTS_DIRECTORY = SCRIPT_DIRECTORY.parent / "agents"
RUNS_DIRECTORY = SCRIPT_DIRECTORY / "runs"


def load_agent_prompts(agents_directory: Path) -> list[dict[str, Any]]:
    prompt_files = {path.stem: path for path in agents_directory.glob("*.md")}
    if not prompt_files:
        raise FileNotFoundError(f"No agent prompt files (*.md) found in {agents_directory}")

    ordered_names = [name for name in PIPELINE_ORDER if name in prompt_files]
    ordered_names.extend(sorted(set(prompt_files) - set(ordered_names)))

    agents = []
    for name in ordered_names:
        prompt_file = prompt_files[name]
        agent = {
            "name": name,
            "prompt_file": prompt_file.name,
            "prompt": prompt_file.read_text(encoding="utf-8").strip(),
            "status": "prompt_loaded",
            "output": None,
        }
        if name == "upload_agent":
            agent["requires_human_approval"] = True
        agents.append(agent)
    return agents


class LiveAgentError(Exception):
    """A safe-to-report error from a live agent request."""


def call_live_agent(
    prompt: str,
    topic: str,
    previous_outputs: dict[str, Any],
    api_key: str,
) -> Any:
    request_body = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": prompt},
            {
                "role": "user",
                "content": json.dumps(
                    {"topic": topic, "previous_agent_outputs": previous_outputs},
                    ensure_ascii=False,
                ),
            },
        ],
    }
    request = Request(
        API_URL,
        data=json.dumps(request_body, ensure_ascii=False).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    try:
        with urlopen(request, timeout=60) as response:
            response_data = json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        raise LiveAgentError(f"request failed with HTTP {error.code}") from None
    except (URLError, TimeoutError):
        raise LiveAgentError("request could not connect or timed out") from None
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise LiveAgentError("API returned an invalid JSON response") from None

    try:
        content = response_data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise LiveAgentError("API response did not contain a chat completion") from None
    if not isinstance(content, str) or not content.strip():
        raise LiveAgentError("API returned an empty agent response")

    try:
        return json.loads(content)
    except json.JSONDecodeError:
        return {"text": content}


def run_live_pipeline(
    agents: list[dict[str, Any]],
    topic: str,
    api_key: str,
) -> tuple[bool, str | None]:
    previous_outputs: dict[str, Any] = {}
    attempted_request = False

    for index, agent in enumerate(agents):
        name = agent["name"]
        if name in LIVE_STUB_AGENTS:
            agent["status"] = "planned_stub"
            agent["output"] = {
                "status": "not_executed",
                "reason": "Live mode does not generate media, edit video, or publish.",
            }
            if name == "upload_agent":
                agent["requires_human_approval"] = True
            continue
        if name not in LIVE_TEXT_AGENTS:
            agent["status"] = "not_configured"
            continue

        agent["status"] = "running"
        attempted_request = True
        try:
            output = call_live_agent(agent["prompt"], topic, previous_outputs, api_key)
        except LiveAgentError as error:
            agent["status"] = "failed"
            agent["error"] = str(error)
            for remaining_agent in agents[index + 1 :]:
                if remaining_agent["status"] == "prompt_loaded":
                    remaining_agent["status"] = "skipped"
            return attempted_request, f"{name}: {error}"

        agent["status"] = "completed"
        agent["output"] = output
        previous_outputs[name] = output

    return attempted_request, None


def write_pipeline_log(
    topic: str,
    agents_directory: Path = AGENTS_DIRECTORY,
    runs_directory: Path = RUNS_DIRECTORY,
    live: bool = False,
    api_key: str | None = None,
) -> Path:
    created_at = datetime.now(timezone.utc)
    agents = load_agent_prompts(agents_directory)
    pipeline_error = None
    external_api_calls = False
    if live:
        if not api_key:
            raise ValueError("AGNES_API_KEY is required when --live is used")
        external_api_calls, pipeline_error = run_live_pipeline(agents, topic, api_key)

    log = {
        "topic": topic,
        "created_at": created_at.isoformat().replace("+00:00", "Z"),
        "mode": "live" if live else "prompt_collection",
        "external_api_calls": external_api_calls,
        "published": False,
        "execution_order": [agent["name"] for agent in agents],
        "agents": agents,
    }
    if live:
        log["model"] = MODEL
    if pipeline_error:
        log["error"] = pipeline_error

    runs_directory.mkdir(parents=True, exist_ok=True)
    filename = created_at.strftime("%Y%m%dT%H%M%S.%fZ") + ".json"
    output_path = runs_directory / filename
    output_path.write_text(
        json.dumps(log, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return output_path


def non_empty_topic(value: str) -> str:
    topic = value.strip()
    if not topic:
        raise argparse.ArgumentTypeError("topic must not be empty")
    return topic


def main() -> int:
    parser = argparse.ArgumentParser(description="Run or collect prompts for the agent pipeline.")
    parser.add_argument("--topic", required=True, type=non_empty_topic, help="Topic for the pipeline")
    parser.add_argument(
        "--live",
        action="store_true",
        help="Call Agnes AI for text/planning agents (may incur API charges)",
    )
    args = parser.parse_args()

    api_key = None
    if args.live:
        api_key = os.environ.get("AGNES_API_KEY")
        if not api_key or not api_key.strip():
            print("AGNES_API_KEY must be set to use --live.", file=sys.stderr)
            return 2

    try:
        output_path = write_pipeline_log(args.topic, live=args.live, api_key=api_key)
    except OSError as error:
        print(f"Could not create pipeline log: {error}", file=sys.stderr)
        return 1

    print(output_path)
    if args.live:
        log = json.loads(output_path.read_text(encoding="utf-8"))
        if "error" in log:
            print(f"Live pipeline stopped: {log['error']}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
