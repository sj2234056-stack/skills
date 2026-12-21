#!/usr/bin/env python3
"""Send a short Hindi Creator Agent prompt to Gemini.

Install dependencies with ``python -m pip install google-genai python-dotenv``.
You can set ``GEMINI_API_KEY`` in the environment or put it in a local ``.env``
file beside this script.
"""

import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from google import genai


def main() -> int:
    load_dotenv(Path(__file__).with_name(".env"))
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print("GEMINI_API_KEY is not set.", file=sys.stderr)
        return 2

    prompt = (
        "आप Creator Agent हैं। 'सुबह की सैर' विषय पर एक छोटा वीडियो हुक और "
        "एक संवाद हिंदी में लिखें। जवाब अधिकतम दो पंक्तियों का हो।"
    )

    with genai.Client(api_key=api_key) as client:
        response = client.interactions.create(
            model="gemini-helium",
            input=prompt,
        )

    if not response.output_text.strip():
        print("Gemini returned an empty response.", file=sys.stderr)
        return 1

    print(response.output_text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
