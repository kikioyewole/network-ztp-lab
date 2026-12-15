"""NetBox API client for the ZTP tooling.

Two tokens, kept apart on purpose:
  - NETBOX_TOKEN in .env: read-only, owned by the view-only ztp-reader user.
    Generating, validating and publishing all use this one.
  - NETBOX_WRITE_TOKEN in .env.write: write-enabled, read only when a script
    asks for it with get_client(write=True). Only the seed scripts do.
"""
from pathlib import Path

import pynetbox
import requests
from requests.adapters import HTTPAdapter

from inject import load_env

ROOT = Path(__file__).resolve().parent.parent
TIMEOUT = 10  # seconds; without this a hung NetBox would block forever


class _TimeoutAdapter(HTTPAdapter):
    def send(self, *args, **kwargs):
        if kwargs.get("timeout") is None:
            kwargs["timeout"] = TIMEOUT
        return super().send(*args, **kwargs)


def _read_env_file(name):
    values = {}
    path = ROOT / name
    if path.exists():
        for line in path.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, _, value = line.partition("=")
                values[key.strip()] = value.strip()
    return values


def get_client(write=False):
    env = load_env()
    url = env.get("NETBOX_URL")
    if write:
        token_key, where = "NETBOX_WRITE_TOKEN", ".env.write"
        token = _read_env_file(where).get(token_key)
    else:
        token_key, where = "NETBOX_TOKEN", ".env"
        token = env.get(token_key)
    if not url:
        raise SystemExit("NETBOX_URL is missing from .env")
    if not token:
        raise SystemExit(f"{token_key} is missing from {where}")
    nb = pynetbox.api(url)
    # NetBox v2 tokens need a Bearer header; this pynetbox sends "Token ...".
    nb.http_session.headers["Authorization"] = "Bearer " + token
    for prefix in ("http://", "https://"):
        nb.http_session.mount(prefix, _TimeoutAdapter())
    try:
        nb.status()  # one cheap call: fail early, with one clear line
    except requests.exceptions.RequestException as e:
        raise SystemExit(f"NetBox unreachable at {url} ({type(e).__name__}); "
                         "nothing was generated or published")
    except pynetbox.RequestError as e:
        raise SystemExit(f"NetBox at {url} rejected the request "
                         f"(HTTP {e.req.status_code}); check {token_key}")
    return nb


if __name__ == "__main__":
    print("NetBox", get_client().status()["netbox-version"])
