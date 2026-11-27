"""会话持久化：多会话 JSON 存储。"""

from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from .config import SESSIONS_DIR, atomic_write_json, ensure_dirs

DEFAULT_TITLE = "新会话"


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _new_id() -> str:
    return "ses_" + uuid.uuid4().hex[:12]


def make_title(text: str, limit: int = 24) -> str:
    """从首条用户消息生成会话标题。"""
    cleaned = re.sub(r"\s+", " ", str(text or "")).strip()
    cleaned = cleaned.replace("```", " ")
    cleaned = re.sub(r"[$#>*_`]", "", cleaned).strip()
    if not cleaned:
        return DEFAULT_TITLE
    if len(cleaned) > limit:
        cleaned = cleaned[:limit].rstrip() + "…"
    return cleaned


@dataclass
class Session:
    id: str = field(default_factory=_new_id)
    title: str = DEFAULT_TITLE
    created_at: str = field(default_factory=_now)
    updated_at: str = field(default_factory=_now)
    messages: list[dict[str, Any]] = field(default_factory=list)
    plots: list[dict[str, Any]] = field(default_factory=list)
    current_plot: str = ""
    python_allowed: bool = False

    @property
    def path(self) -> Path:
        return SESSIONS_DIR / f"{self.id}.json"

    @property
    def has_messages(self) -> bool:
        return any(
            isinstance(message, dict) and message.get("role") == "user"
            for message in self.messages
        )

    def touch(self) -> None:
        self.updated_at = _now()

    def meta(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "updated_at": self.updated_at,
            "message_count": sum(
                1 for m in self.messages if isinstance(m, dict) and m.get("role") == "user"
            ),
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": 1,
            "id": self.id,
            "title": self.title,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "messages": self.messages,
            "plots": self.plots,
            "current_plot": self.current_plot,
            "python_allowed": self.python_allowed,
        }

    @classmethod
    def from_dict(cls, raw: Any) -> "Session | None":
        if not isinstance(raw, dict):
            return None
        session_id = str(raw.get("id") or "").strip()
        if not session_id:
            return None
        messages = [
            message
            for message in raw.get("messages") or []
            if isinstance(message, dict) and message.get("role")
        ]
        plots = [plot for plot in raw.get("plots") or [] if isinstance(plot, dict)]
        return cls(
            id=session_id,
            title=str(raw.get("title") or DEFAULT_TITLE).strip() or DEFAULT_TITLE,
            created_at=str(raw.get("created_at") or _now()),
            updated_at=str(raw.get("updated_at") or _now()),
            messages=messages,
            plots=plots,
            current_plot=str(raw.get("current_plot") or ""),
            python_allowed=bool(raw.get("python_allowed", False)),
        )


def session_path(session_id: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9_\-]", "", session_id)
    return SESSIONS_DIR / f"{safe}.json"


def save_session(session: Session) -> None:
    ensure_dirs()
    session.touch()
    atomic_write_json(session.path, session.to_dict())


def load_session(session_id: str) -> Session | None:
    path = session_path(session_id)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    session = Session.from_dict(raw)
    if session is None:
        return None
    if session.id != session_id:
        session.id = session_id
    return session


def delete_session(session_id: str) -> bool:
    path = session_path(session_id)
    try:
        path.unlink()
        return True
    except OSError:
        return False


def list_sessions() -> list[dict[str, Any]]:
    ensure_dirs()
    items: list[dict[str, Any]] = []
    for path in SESSIONS_DIR.glob("*.json"):
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        session = Session.from_dict(raw)
        if session is None:
            continue
        items.append(session.meta())
    items.sort(key=lambda item: item.get("updated_at", ""), reverse=True)
    return items


def create_session() -> Session:
    session = Session()
    save_session(session)
    return session
