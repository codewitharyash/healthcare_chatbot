import json
import os
from pathlib import Path
from typing import Optional

CHAT_LOG_DIR = Path(os.environ.get("CHAT_LOG_DIR", "chat_logs"))
CHAT_LOG_DIR.mkdir(parents=True, exist_ok=True)


def session_log_path(session_id: str) -> Path:
    return CHAT_LOG_DIR / f"{session_id}.json"


def save_session(session_id: str, data: dict) -> bool:
    path = session_log_path(session_id)
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, default=str)
        return True
    except OSError as e:
        print(f"[storage] failed to write {path}: {e}")
        return False


def load_session(session_id: str) -> Optional[dict]:
    path = session_log_path(session_id)
    if not path.exists():
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        print(f"[storage] failed to read {path}: {e}")
        return None


def list_sessions() -> list:
    files = sorted(CHAT_LOG_DIR.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    return [
        {
            "session_id": f.stem,
            "path": str(f),
            "modified_at": f.stat().st_mtime,
        }
        for f in files
    ]