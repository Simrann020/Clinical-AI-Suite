"""Load environment variables from multiple likely .env locations (no secrets here)."""

from pathlib import Path

from dotenv import load_dotenv


def clean_env_value(value: str | None) -> str:
    """Strip whitespace and optional surrounding quotes from a secret value."""
    v = (value or "").strip()
    if len(v) >= 2 and ((v[0] == v[-1] == '"') or (v[0] == v[-1] == "'")):
        v = v[1:-1].strip()
    return v


def load_dotenv_files() -> None:
    """
    1) clinical-trial-agent/.env (override)
    2) Parent folder .env (e.g. Clinical Trial Agent/.env) — fills vars missing from (1)
    """
    root = Path(__file__).resolve().parent
    load_dotenv(root / ".env", override=True)
    load_dotenv(root.parent / ".env", override=False)
