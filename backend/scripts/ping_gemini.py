"""Times plain Gemini calls so we can see which model / thinking level is fast enough."""
import asyncio
import sys
import time

sys.path.insert(0, ".")

from google import genai
from google.genai import types

from app.config import settings


async def main():
    client = genai.Client(api_key=settings.gemini_api_key)
    models = list(dict.fromkeys([settings.gemini_model, "gemini-3.5-flash"]))
    for model in models:
        for level in ["minimal", "low", "medium"]:
            t = time.perf_counter()
            try:
                r = await client.aio.models.generate_content(
                    model=model,
                    contents="Say hello in three words.",
                    config=types.GenerateContentConfig(
                        thinking_config=types.ThinkingConfig(thinking_level=types.ThinkingLevel(level.upper()))
                    ),
                )
                print(f"{model:24} {level:8} {time.perf_counter() - t:6.1f}s  {r.text.strip()[:30]!r}")
            except Exception as e:
                print(f"{model:24} {level:8} ERROR {type(e).__name__}: {str(e)[:100]}")


asyncio.run(main())