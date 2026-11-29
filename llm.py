"""LLM calls via the Anthropic connector."""
import httpx
from config import GATEWAY, ANTHROPIC_CONN, ANTHROPIC_MODEL

_base = f"{GATEWAY}/anthropic/{ANTHROPIC_CONN}"


def chat(messages: list[dict], temperature: float = 0.9) -> str:
    # Separate system message from user/assistant messages
    system = None
    filtered = []
    for m in messages:
        if m["role"] == "system":
            system = m["content"]
        else:
            filtered.append(m)

    body = {
        "model": ANTHROPIC_MODEL,
        "max_tokens": 1024,
        "temperature": temperature,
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
        import logging
        logging.getLogger(__name__).error("Anthropic error %s: %s", r.status_code, r.text[:500])
    r.raise_for_status()
    return r.json()["content"][0]["text"].strip()
