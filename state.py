"""Simple JSON state file — persists across Randy's lifetime on the Sprite."""
import json
import os
from config import STATE_FILE

_DEFAULT = {
    "day": 0,
    "total_beliefs": 0,
    "total_conspiracies": 0,
    "last_ingest": None,
    "started_at": None,
    "history": [],
}


def load_state() -> dict:
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE) as f:
            return {**_DEFAULT, **json.load(f)}
    return dict(_DEFAULT)


def save_state(state: dict) -> None:
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    with open(STATE_FILE, "w") as f:
        json.dump(state, f, indent=2)
