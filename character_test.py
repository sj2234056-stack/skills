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

    
    prompt = "Tum Character Agent ho. Ek chhoti orange billi ka fixed look banao jo har scene me ek jaisa rahe. Uska rang, aankh, kaan, poonchh aur size Hindi me likho. Last me ek English line me image banane ke liye usi billi ka prompt bhi likho, taaki har photo me wahi billi dikhe."
         
    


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
