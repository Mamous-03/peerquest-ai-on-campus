"""Locations that stay at the backend root when modules live in subpackages."""

from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent
REPO_ROOT = BACKEND_ROOT.parent
ENV_PATH = BACKEND_ROOT / ".env"
