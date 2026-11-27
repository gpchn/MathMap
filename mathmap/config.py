"""应用配置：.env 读写、数据目录、用户偏好。"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv, set_key

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = PROJECT_ROOT / ".env"
DATA_DIR = PROJECT_ROOT / "data"
SESSIONS_DIR = DATA_DIR / "sessions"
PREFERENCES_PATH = DATA_DIR / "preferences.json"
TMP_DIR = DATA_DIR / "tmp"

DEFAULT_BASE_URL = "https://open.bigmodel.cn/api/paas/v4/"
DEFAULT_MODEL = "GLM-4-Flash-250414"

ENV_KEYS = {
    "base_url": "BIGMODEL_BASE_URL",
    "api_key": "BIGMODEL_API_KEY",
    "model": "BIGMODEL_MODEL",
}


def ensure_dirs() -> None:
    for path in (DATA_DIR, SESSIONS_DIR, TMP_DIR):
        path.mkdir(parents=True, exist_ok=True)


def atomic_write_json(path: Path, data: object) -> None:
    """原子写入 JSON，避免中途崩溃留下半个文件。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


@dataclass
class AppConfig:
    base_url: str = DEFAULT_BASE_URL
    api_key: str = ""
    model: str = DEFAULT_MODEL

    @classmethod
    def load(cls) -> "AppConfig":
        load_dotenv(dotenv_path=ENV_PATH, override=False)
        return cls(
            base_url=(os.getenv("BIGMODEL_BASE_URL") or DEFAULT_BASE_URL).strip()
            or DEFAULT_BASE_URL,
            api_key=(os.getenv("BIGMODEL_API_KEY") or "").strip(),
            model=(os.getenv("BIGMODEL_MODEL") or DEFAULT_MODEL).strip()
            or DEFAULT_MODEL,
        )

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    @property
    def masked_key(self) -> str:
        key = self.api_key
        if not key:
            return "（未配置）"
        if len(key) <= 10:
            return key[:2] + "***"
        return f"{key[:6]}…{key[-4:]}"

    def save(self) -> None:
        """写回 .env，并立即更新当前进程环境变量。"""
        ensure_dirs()
        ENV_PATH.touch(exist_ok=True)
        values = {
            ENV_KEYS["base_url"]: self.base_url.strip() or DEFAULT_BASE_URL,
            ENV_KEYS["api_key"]: self.api_key.strip(),
            ENV_KEYS["model"]: self.model.strip() or DEFAULT_MODEL,
        }
        for key, value in values.items():
            set_key(str(ENV_PATH), key, value, quote_mode="always")
            os.environ[key] = value


@dataclass
class Preferences:
    theme: str = "light"
    last_session: str = ""
    geometry: str = ""
    splitter: list[int] = field(default_factory=list)

    @classmethod
    def load(cls) -> "Preferences":
        try:
            raw = json.loads(PREFERENCES_PATH.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                return cls()
            return cls(
                theme="dark" if raw.get("theme") == "dark" else "light",
                last_session=str(raw.get("last_session") or ""),
                geometry=str(raw.get("geometry") or ""),
                splitter=[int(x) for x in raw.get("splitter") or [] if isinstance(x, (int, float))],
            )
        except (OSError, ValueError, TypeError):
            return cls()

    def save(self) -> None:
        ensure_dirs()
        atomic_write_json(
            PREFERENCES_PATH,
            {
                "theme": self.theme,
                "last_session": self.last_session,
                "geometry": self.geometry,
                "splitter": self.splitter,
            },
        )
