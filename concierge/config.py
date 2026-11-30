"""Loads the YAML config files, the .env file and the shared signing secret.

Everything configurable lives in config/*.yaml so it can be changed in one place.
"""

from __future__ import annotations

import os
import secrets
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"

load_dotenv(ROOT / ".env")


def _load_yaml(name: str) -> dict[str, Any]:
    with open(CONFIG_DIR / name, encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


@lru_cache(maxsize=1)
def settings() -> dict[str, Any]:
    return _load_yaml("settings.yaml")


@lru_cache(maxsize=1)
def features() -> dict[str, Any]:
    return _load_yaml("features.yaml")


@lru_cache(maxsize=1)
def strings() -> dict[str, Any]:
    return _load_yaml("strings.yaml")


@lru_cache(maxsize=1)
def approval_required_tools() -> frozenset[str]:
    """Tool names that must pause for the guest's approval (config/approval.yaml)."""
    return frozenset(_load_yaml("approval.yaml").get("requires_approval") or [])


def path_setting(key: str) -> Path:
    return ROOT / settings()[key]


def mcp_url() -> str:
    s = settings()
    return f"http://{s['host']}:{s['mcp_port']}{s['mcp_path']}"


def gemini_model() -> str:
    return os.environ.get("GEMINI_MODEL") or settings()["gemini_model"]


def today() -> date:
    """The app's idea of today: demo_today from settings, or the real date."""
    override = os.environ.get("DEMO_TODAY") or settings().get("demo_today") or ""
    if str(override).strip():
        return date.fromisoformat(str(override).strip())
    return date.today()


def now() -> datetime:
    """Current time of day on the app's 'today' (seconds dropped)."""
    real = datetime.now().replace(second=0, microsecond=0)
    return datetime.combine(today(), real.time())


@lru_cache(maxsize=1)
def signing_secret() -> bytes:
    """Secret shared by the web app and the MCP server to sign guest context.

    Taken from CONTEXT_SIGNING_SECRET in .env, or created once in data/.signing-secret
    so both processes on this machine agree without any setup.
    """
    env_value = os.environ.get("CONTEXT_SIGNING_SECRET", "").strip()
    if env_value:
        return env_value.encode("utf-8")
    secret_file = ROOT / "data" / ".signing-secret"
    if not secret_file.exists():
        secret_file.parent.mkdir(parents=True, exist_ok=True)
        tmp = secret_file.with_suffix(".tmp")
        tmp.write_text(secrets.token_hex(32), encoding="utf-8", newline="\n")
        try:
            os.replace(tmp, secret_file)
        except OSError:
            tmp.unlink(missing_ok=True)
    return secret_file.read_text(encoding="utf-8").strip().encode("utf-8")
