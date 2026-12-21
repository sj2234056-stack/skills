#!/usr/bin/env python3
"""Generate a cat scene with Gemini and save it as ``cat_scene1.png``.

Install dependencies with ``python -m pip install google-genai python-dotenv``.
You can set ``GEMINI_API_KEY`` in the environment or put it in a local ``.env``
file beside this script.
"""

import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types


def main() -> int:
    load_dotenv(Path(__file__).with_name(".env"))
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print("GEMINI_API_KEY is not set.", file=sys.stderr)
        return 2

    prompt = (
        "Create a single photorealistic image: a small fluffy orange tabby kitten "
        "with bright green eyes sitting in a sunlit garden, surrounded by flowers. "
        "Warm natural light, detailed fur, candid animal photography, no text."
    )

    with genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=60_000),
    ) as client:
        response = client.models.generate_content(
            model="gemini-2.5-flash-image",
            contents=prompt,
            config=types.GenerateContentConfig(
                response_modalities=["TEXT", "IMAGE"],
            ),
        )

    output_path = Path(__file__).with_name("cat_scene1.png")
    for candidate in response.candidates or []:
        if candidate.content is None:
            continue
        for part in candidate.content.parts or []:
            if part.inline_data is not None and part.inline_data.data is not None:
                output_path.write_bytes(part.inline_data.data)
                print(f"Image saved to {output_path}")
                return 0

    print("Gemini did not return an image.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
