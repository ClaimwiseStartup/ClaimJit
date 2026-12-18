"""Server configuration, read once from the environment and checked at startup.

Secrets are only ever read here, on the server. Nothing in this file is sent to
the browser. Locally, put values in a .env.local file (gitignored); on Render,
set them in the service's Environment tab. See .env.example for the full list.
"""
import os
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent

# .env.local wins over .env; real environment variables win over both.
load_dotenv(ROOT / ".env.local")
load_dotenv(ROOT / ".env")

DEFAULT_ORIGINS = "https://claim-jit.vercel.app,http://localhost:3000"
_ORIGIN_RE = re.compile(r"^https?://[A-Za-z0-9.-]+(:\d+)?$")


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class Settings:
    anthropic_api_key: str | None
    anthropic_model: str
    allowed_origins: list[str]
    analyze_per_hour: int
    validate_per_minute: int

    @property
    def note_parsing_enabled(self) -> bool:
        return bool(self.anthropic_api_key)


def _int(name: str, default: int, problems: list[str]) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    if not raw.isdigit() or int(raw) < 1:
        problems.append(f"{name} must be a whole number of 1 or more (got '{raw}').")
        return default
    return int(raw)


def load() -> Settings:
    problems: list[str] = []

    parsing = os.environ.get("NOTE_PARSING_ENABLED", "true").strip().lower()
    if parsing not in ("true", "false"):
        problems.append(f"NOTE_PARSING_ENABLED must be true or false (got '{parsing}').")
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip() or None
    if parsing == "false":
        key = None
    elif key is None:
        problems.append(
            "ANTHROPIC_API_KEY is not set. The note-to-codes demo needs it. Add it to .env.local "
            "(local) or the Render Environment tab, or set NOTE_PARSING_ENABLED=false to run "
            "claim validation without the AI."
        )
    elif not key.startswith("sk-ant-"):
        problems.append("ANTHROPIC_API_KEY doesn't look like an Anthropic key (it should start with 'sk-ant-').")

    origins = [o.strip().rstrip("/") for o in os.environ.get("ALLOWED_ORIGINS", DEFAULT_ORIGINS).split(",") if o.strip()]
    bad = [o for o in origins if o == "*" or not _ORIGIN_RE.match(o)]
    if bad:
        problems.append(
            f"ALLOWED_ORIGINS has entries that aren't a site address like https://claim-jit.vercel.app: {bad}. "
            "'*' is not allowed because it lets any website spend the API's credits."
        )
    if not origins:
        problems.append("ALLOWED_ORIGINS is empty, so no website could call the API.")

    settings = Settings(
        anthropic_api_key=key,
        anthropic_model=os.environ.get("ANTHROPIC_MODEL", "claude-haiku-4-5").strip(),
        allowed_origins=origins,
        analyze_per_hour=_int("RATE_LIMIT_ANALYZE_PER_HOUR", 20, problems),
        validate_per_minute=_int("RATE_LIMIT_VALIDATE_PER_MINUTE", 60, problems),
    )
    if problems:
        raise ConfigError("ClaimJit can't start until these settings are fixed:\n  - " + "\n  - ".join(problems))
    return settings


@lru_cache(maxsize=1)
def get() -> Settings:
    return load()
