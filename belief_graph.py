"""
Randy's accumulated worldview.

Beliefs are stored in a local JSON file (fast, persistent on the Sprite).
Pinecone stores them as searchable metadata for the UI worldview display,
using random vectors (we care about metadata retrieval, not semantic search).
Contradiction detection is done via LLM — more accurate than vector similarity.
"""
import json
import uuid
import random
import httpx
import logging
from datetime import datetime, timezone
from pathlib import Path

import llm
from config import GATEWAY, PINECONE_CONN, PINECONE_INDEX

log = logging.getLogger(__name__)

_base = f"{GATEWAY}/pinecone/{PINECONE_CONN}" if PINECONE_CONN else None
BELIEFS_FILE = Path("/home/sprite/randy/beliefs.json")


# ── Local belief store ────────────────────────────────────────────────────────

def _load() -> list[dict]:
    if BELIEFS_FILE.exists():
        return json.loads(BELIEFS_FILE.read_text())
    return []


def _save(beliefs: list[dict]) -> None:
    BELIEFS_FILE.parent.mkdir(parents=True, exist_ok=True)
    BELIEFS_FILE.write_text(json.dumps(beliefs, indent=2))


def store_belief(belief_text: str, source_headline: str, day: int,
                 is_conspiracy: bool = False) -> str:
    vec_id = str(uuid.uuid4())
    entry = {
        "id": vec_id,
        "belief": belief_text,
        "source": source_headline,
        "day": day,
        "is_conspiracy": is_conspiracy,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    beliefs = _load()
    beliefs.append(entry)
    _save(beliefs)

    if not _base:
        return vec_id

    # Also push to Pinecone for the UI worldview display (random vector, metadata only)
    try:
        rand_vec = [random.gauss(0, 1) for _ in range(1024)]
        httpx.post(
            f"{_base}/indexes/{PINECONE_INDEX}/vectors/upsert",
            json={"vectors": [{"id": vec_id, "values": rand_vec, "metadata": {
                "belief": belief_text,
                "source": source_headline[:200],
                "day": day,
                "is_conspiracy": is_conspiracy,
            }}]},
            timeout=15,
        )
    except Exception:
        log.warning("Pinecone upsert failed — belief saved locally only")

    return vec_id


def find_contradictions(new_belief: str) -> list[dict]:
    """Use LLM to find beliefs that contradict the new one."""
    beliefs = _load()
    if not beliefs:
        return []

    # Only check the last 20 beliefs to keep cost down
    recent = beliefs[-20:]
    belief_list = "\n".join(f"- {b['belief']}" for b in recent)

    prompt = (
        f"New belief: {new_belief}\n\n"
        f"Existing beliefs:\n{belief_list}\n\n"
        "Does the new belief directly contradict any existing belief? "
        "Reply with JUST the contradicting belief text exactly as written, or 'NONE' if no contradiction."
    )

    try:
        result = llm.chat(
            [{"role": "user", "content": prompt}],
        ).strip()
        if result == "NONE" or not result:
            return []
        # Find the matching belief dict
        for b in recent:
            if b["belief"].lower() in result.lower() or result.lower() in b["belief"].lower():
                return [b]
    except Exception:
        pass
    return []


def get_relevant_beliefs(query: str, top_k: int = 8) -> list[str]:
    """Return on-topic beliefs plus 3 random off-topic ones — forces Randy to cross-contaminate stories."""
    beliefs = _load()
    if not beliefs:
        return []

    query_words = set(query.lower().split())
    relevant, off_topic = [], []
    for b in beliefs:
        overlap = len(query_words & set(b["belief"].lower().split()))
        if overlap > 0:
            relevant.append((overlap, b["belief"]))
        else:
            off_topic.append(b["belief"])

    relevant.sort(reverse=True)
    result = [b for _, b in relevant[:max(1, top_k - 3)]]
    result += random.sample(off_topic, min(3, len(off_topic)))
    return result[:top_k]


def get_all_beliefs(limit: int = 100) -> list[dict]:
    return _load()[-limit:]


def ensure_index() -> None:
    if not _base:
        log.info("Pinecone not configured — beliefs stored locally only")
        return
    r = httpx.get(f"{_base}/indexes/{PINECONE_INDEX}", timeout=15)
    if r.status_code == 404:
        httpx.post(
            f"{_base}/indexes",
            json={
                "name": PINECONE_INDEX,
                "dimension": 1024,
                "metric": "cosine",
                "spec": {"serverless": {"cloud": "aws", "region": "us-east-1"}},
            },
            timeout=30,
        ).raise_for_status()
        log.info("Pinecone index created")
    else:
        log.info("Pinecone index ready")
