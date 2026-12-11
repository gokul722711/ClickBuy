"""Zero-dependency .env loader for local development."""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def load_env_file(env_path=None):
    """Load KEY=VALUE pairs from backend/.env into os.environ without overriding existing vars."""
    target = Path(env_path) if env_path else BASE_DIR / ".env"
    if not target.is_file():
        return

    for raw_line in target.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("\"'")
        if key:
            os.environ.setdefault(key, value)
