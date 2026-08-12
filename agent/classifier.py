"""
Classifies an inbound message into routine / high_value / ignore, and drafts
owner-voice replies (both for inbound escalations and the owner's own
"!draft <raw intention>" expression feature), using any OpenAI-compatible
chat completions endpoint.

Defaults to Groq (https://console.groq.com) — genuinely free tier, no card
required to sign up, OpenAI-compatible API. Config is resolved from LLM_*
vars, falling back to the README-documented FEATHERLESS_* block so either
key works. Swap to OpenRouter, Gemini's OpenAI-compat endpoint, etc. via
LLM_BASE_URL / LLM_MODEL; nothing else in the codebase needs to change.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass

import requests

from . import memory
from .prompts import (
    SYSTEM_PROMPT,
    RELATIONSHIP_NOTES,
    RELATIONSHIP_UNKNOWN,
    EXPRESSION_SYSTEM_PROMPT,
)

OWNER_NAME = os.getenv("OWNER_NAME", "the owner")


def _llm_config() -> tuple[str, str, str]:
    """Resolves (base_url, api_key, model). Prefers explicit LLM_* vars; falls
    back to the FEATHERLESS_* block so both documented setups work."""
    base = (
        os.getenv("LLM_BASE_URL")
        or os.getenv("FEATHERLESS_BASE_URL")
        or "https://api.groq.com/openai/v1"
    )
    key = os.getenv("LLM_API_KEY") or os.getenv("FEATHERLESS_API_KEY") or ""
    model = (
        os.getenv("LLM_MODEL")
        or os.getenv("FEATHERLESS_MODEL")
        or "llama-3.3-70b-versatile"
    )
    return base, key, model


def _auth_hint(e: Exception) -> str:
    msg = str(e)
    if "401" in msg or "Unauthorized" in msg or "invalid_api_key" in msg:
        return (
            "401 Unauthorized — your LLM key is missing/expired. Set a valid "
            "LLM_API_KEY (or FEATHERLESS_API_KEY) in .env."
        )
    return f"classifier error, escalating to be safe: {e}"


@dataclass
class Classification:
    category: str            # "routine" | "high_value" | "ignore"
    confidence: str          # "high" -> answer for the owner; "low" -> ask
    reasoning: str
    draft_reply: str | None


def classify(text: str, sender: str, channel: str) -> Classification:
    if not text or not text.strip():
        return Classification("ignore", "low", "empty message", None)

    base, key, model = _llm_config()
    if not key:
        return Classification(
            category="high_value",
            confidence="low",
            reasoning="no LLM key configured — set LLM_API_KEY or FEATHERLESS_API_KEY in .env",
            draft_reply=None,
        )

    pattern_summary = memory.recent_pattern_summary()
    relationship_note = RELATIONSHIP_NOTES.get(
        memory.get_contact_label(sender), RELATIONSHIP_UNKNOWN,
    )
    voice_samples = memory.voice_summary()
    system = SYSTEM_PROMPT.format(
        owner_name=OWNER_NAME,
        pattern_summary=pattern_summary,
        relationship_note=relationship_note,
        voice_samples=voice_samples,
    )

    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": f"Channel: {channel}\nFrom: {sender}\nMessage: {text}"},
        ],
        "temperature": 0.5,
        "max_tokens": 500,
    }
    headers = {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }

    try:
        resp = requests.post(
            f"{base}/chat/completions",
            headers=headers, json=payload, timeout=30,
        )
        resp.raise_for_status()
        raw = resp.json()["choices"][0]["message"]["content"]
        raw = raw.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        parsed = json.loads(raw)
        confidence = str(parsed.get("confidence", "low")).strip().lower()
        if confidence not in ("high", "low"):
            confidence = "low"
        return Classification(
            category=parsed.get("category", "high_value"),
            confidence=confidence,
            reasoning=parsed.get("reasoning", ""),
            draft_reply=parsed.get("draft_reply"),
        )
    except Exception as e:  # noqa: BLE001 - fail safe: never silently drop a message
        # If the LLM call or parsing fails, default to low confidence so a
        # human is asked rather than a wrong reply going out in the owner's
        # name, or the message silently disappearing.
        return Classification(
            category="high_value",
            confidence="low",
            reasoning=_auth_hint(e),
            draft_reply=None,
        )


def draft_expression(intention: str, target_context: str = "",
                     tone: str = "neutral") -> str | None:
    """Drafts a reply from the owner's raw intention, in their voice. Returns
    the draft text, or None on failure (missing key, LLM error, no draft)."""
    if not intention or not intention.strip():
        return None

    base, key, model = _llm_config()
    if not key:
        return None

    target = target_context.strip() or "None — the owner will send this themselves."
    system = EXPRESSION_SYSTEM_PROMPT.format(
        owner_name=OWNER_NAME,
        target_context=target,
        voice_samples=memory.voice_summary(),
        tone=tone,
    )

    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": f"Raw intention: {intention}"},
        ],
        "temperature": 0.7,
        "max_tokens": 400,
    }
    headers = {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }

    try:
        resp = requests.post(
            f"{base}/chat/completions",
            headers=headers, json=payload, timeout=30,
        )
        resp.raise_for_status()
        raw = resp.json()["choices"][0]["message"]["content"]
        raw = raw.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        parsed = json.loads(raw)
        draft = parsed.get("draft")
        return draft if draft and draft.strip() else None
    except Exception:  # noqa: BLE001
        return None
