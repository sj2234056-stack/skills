#!/usr/bin/env python3
"""Generate a cat scene with Pollinations and save it as ``cat_scene1.png``.

Install Pillow with ``python -m pip install pillow``.
"""

import sys
from io import BytesIO
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import urlopen

from PIL import Image


def main() -> int:
    prompt = (
        "Create a high-quality, cinematic, ultra-detailed photorealistic portrait "
        "of a small fluffy orange tabby kitten with vivid green eyes in a lush "
        "garden during gentle rain. Show raindrops on its fur and wet leaves, "
        "soft dramatic light, realistic fur, shallow depth of field, vertical "
        "9:16 composition, no text."
    )
    url = f"https://image.pollinations.ai/prompt/{quote(prompt, safe='')}?width=432&height=768"
    output_path = Path(__file__).with_name("cat_scene1.png")

    try:
        with urlopen(url, timeout=60) as response:
            if not response.headers.get_content_type().startswith("image/"):
                print("Pollinations did not return an image.", file=sys.stderr)
                return 1
            image_data = response.read()
    except HTTPError as exc:
        print(f"Pollinations request failed: HTTP {exc.code} {exc.reason}", file=sys.stderr)
        return 1
    except (TimeoutError, URLError) as exc:
        print(f"Could not fetch image from Pollinations: {exc}", file=sys.stderr)
        return 1

    if not image_data:
        print("Pollinations returned an empty image.", file=sys.stderr)
        return 1

    try:
        with Image.open(BytesIO(image_data)) as image:
            image.convert("RGB").resize(
                (1080, 1920),
                Image.Resampling.LANCZOS,
            ).save(output_path, format="PNG")
    except OSError as exc:
        print(f"Pollinations returned an invalid image: {exc}", file=sys.stderr)
        return 1

    print(f"Image saved to {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
