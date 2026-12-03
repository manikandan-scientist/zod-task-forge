from __future__ import annotations

import json
import os
from typing import Any

from google import genai
from google.genai import types

from app.config import DEFAULT_GEMINI_MODEL


def is_gemini_configured() -> bool:
    key = os.getenv("GEMINI_API_KEY", "").strip()
    return bool(key and key != "MY_GEMINI_API_KEY")


def get_gemini_client() -> genai.Client:
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if not key or key == "MY_GEMINI_API_KEY":
        raise RuntimeError(
            "GEMINI_API_KEY is not configured in the server environment. "
            "Configure GEMINI_API_KEY in AI Studio Secrets or .env."
        )
    return genai.Client(
        api_key=key,
        http_options=types.HttpOptions(headers={"User-Agent": "aistudio-build"}),
    )


def generate_structured_json(
    *,
    prompt: str,
    system_instruction: str,
    response_schema: dict[str, Any],
    model: str | None = None,
) -> tuple[Any, str]:
    client = get_gemini_client()
    chosen_model = model or os.getenv("TASKFORGE_GEMINI_MODEL", DEFAULT_GEMINI_MODEL)
    response = client.models.generate_content(
        model=chosen_model,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=system_instruction,
            response_mime_type="application/json",
            response_schema=response_schema,
        ),
    )
    raw_text = (response.text or "").strip()
    if not raw_text:
        raise RuntimeError(f"Gemini model '{chosen_model}' returned an empty response.")
    try:
        return json.loads(raw_text), chosen_model
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            f"Gemini model '{chosen_model}' returned invalid JSON: {exc}"
        ) from exc
