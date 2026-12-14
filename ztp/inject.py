"""Fill secret placeholders in a config from the .env file."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLACEHOLDER = "@TACACS_KEY@"


def load_env(path=ROOT / ".env"):
    values = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            name, _, value = line.partition("=")
            values[name.strip()] = value.strip()
    return values


def inject(text):
    key = load_env().get("TACACS_KEY")
    if not key:
        raise SystemExit("TACACS_KEY missing from .env")
    return text.replace(PLACEHOLDER, key)
