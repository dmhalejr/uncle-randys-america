"""Store the receipts in Box — real headline vs Randy's version, forever."""
import json
import httpx
from datetime import datetime, timezone
from config import GATEWAY, BOX_CONN, BOX_FOLDER_ID

_base = f"{GATEWAY}/box/{BOX_CONN}" if BOX_CONN else None


def _ensure_randy_folder() -> str:
    """Return the Box folder ID for Randy's archives, creating it if needed."""
    r = httpx.get(
        f"{_base}/2.0/folders/{BOX_FOLDER_ID}/items",
        params={"fields": "id,name", "limit": 200},
        timeout=15,
    )
    r.raise_for_status()
    for item in r.json().get("entries", []):
        if item["name"] == "uncle-randys-america":
            return item["id"]

    create_r = httpx.post(
        f"{_base}/2.0/folders",
        json={"name": "uncle-randys-america", "parent": {"id": BOX_FOLDER_ID}},
        timeout=15,
    )
    create_r.raise_for_status()
    return create_r.json()["id"]


def archive_day(day: int, entries: list[dict]) -> str | None:
    """Upload a JSON file with today's real vs Randy entries. Returns Box file ID, or None if Box isn't configured."""
    if not _base:
        return None
    folder_id = _ensure_randy_folder()
    filename = f"day-{day:03d}-{datetime.now(timezone.utc).strftime('%Y-%m-%d')}.json"
    content = json.dumps({"day": day, "entries": entries, "archived_at": datetime.now(timezone.utc).isoformat()}, indent=2).encode()

    r = httpx.post(
        f"{_base}/upload/files/content",
        data={"attributes": json.dumps({"name": filename, "parent": {"id": folder_id}})},
        files={"file": (filename, content, "application/json")},
        timeout=30,
    )
    r.raise_for_status()
    return r.json()["entries"][0]["id"]
