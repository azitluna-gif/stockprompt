"""Runtime configuration: env vars, paths, API keys."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


def _project_root() -> Path:
    # src/stockprompt/config.py -> project root is parents[2]
    return Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    project_root: Path
    data_dir: Path
    reports_dir: Path
    db_path: Path
    cache_dir: Path
    dart_api_key: str | None
    naver_client_id: str | None
    naver_client_secret: str | None
    anthropic_api_key: str | None
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "gemma4:12b"

    @property
    def prices_cache_dir(self) -> Path:
        return self.cache_dir / "prices"

    @property
    def marketcap_cache_dir(self) -> Path:
        return self.cache_dir / "marketcap"

    def ensure_dirs(self) -> None:
        for p in (
            self.data_dir,
            self.reports_dir,
            self.cache_dir,
            self.prices_cache_dir,
            self.marketcap_cache_dir,
        ):
            p.mkdir(parents=True, exist_ok=True)


def load_settings() -> Settings:
    root = _project_root()
    data_dir = Path(os.getenv("STOCKMANAGER_DATA_DIR", root / "data"))
    reports_dir = Path(os.getenv("STOCKMANAGER_REPORTS_DIR", root / "reports"))
    s = Settings(
        project_root=root,
        data_dir=data_dir,
        reports_dir=reports_dir,
        db_path=data_dir / "stockprompt.db",
        cache_dir=data_dir / "cache",
        dart_api_key=os.getenv("DART_API_KEY") or None,
        naver_client_id=os.getenv("NAVER_CLIENT_ID") or None,
        naver_client_secret=os.getenv("NAVER_CLIENT_SECRET") or None,
        anthropic_api_key=os.getenv("ANTHROPIC_API_KEY") or None,
        ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
        ollama_model=os.getenv("OLLAMA_MODEL", "gemma4:12b"),
    )
    s.ensure_dirs()
    return s


settings = load_settings()
