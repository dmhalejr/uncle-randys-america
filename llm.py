"""LLM calls via the Anthropic connector."""
import logging

import httpx
from config import GATEWAY, ANTHROPIC_CONN, ANTHROPIC_MODEL

log = logging.getLogger(__name__)

_base = f"{GATEWAY}/anthropic/{ANTHROPIC_CONN}"


def chat(messages: list[dict]) -> str:
    system = next((m["content"] for m in messages if m["role"] == "system"), None)
    filtered = [m for m in messages if m["role"] != "system"]

    # No sampling params: current models reject non-default temperature.
    # max_tokens leaves room for thinking, which shares the output budget.
    body = {
        "model": ANTHROPIC_MODEL,
        "max_tokens": 4096,
        "messages": filtered,
    }
    if system:
        body["system"] = system

    r = httpx.post(
        f"{_base}/v1/messages",
        json=body,
        headers={"anthropic-version": "2023-06-01"},
        timeout=120,
    )
    if not r.is_success:
        log.error("Anthropic error %s: %s", r.status_code, r.text[:500])
    r.raise_for_status()

    data = r.json()
    # Thinking blocks can precede the answer, so pick out the text blocks.
    text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text").strip()
    if not text:
        raise RuntimeError(f"No text in model response (stop_reason={data.get('stop_reason')})")
    return text
