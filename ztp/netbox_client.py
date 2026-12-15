"""NetBox API client for the ZTP tooling."""
import pynetbox
import requests
from requests.adapters import HTTPAdapter

from inject import load_env

TIMEOUT = 10  # seconds; without this a hung NetBox would block forever


class _TimeoutAdapter(HTTPAdapter):
    def send(self, *args, **kwargs):
        if kwargs.get("timeout") is None:
            kwargs["timeout"] = TIMEOUT
        return super().send(*args, **kwargs)


def get_client():
    env = load_env()
    for key in ("NETBOX_URL", "NETBOX_TOKEN"):
        if not env.get(key):
            raise SystemExit(f"{key} is missing from .env")
    url = env["NETBOX_URL"]
    nb = pynetbox.api(url)
    # NetBox v2 tokens need a Bearer header; this pynetbox sends "Token ...".
    nb.http_session.headers["Authorization"] = "Bearer " + env["NETBOX_TOKEN"]
    for prefix in ("http://", "https://"):
        nb.http_session.mount(prefix, _TimeoutAdapter())
    try:
        nb.status()  # one cheap call: fail early, with one clear line
    except requests.exceptions.RequestException as e:
        raise SystemExit(f"NetBox unreachable at {url} ({type(e).__name__}); "
                         "nothing was generated or published")
    except pynetbox.RequestError as e:
        raise SystemExit(f"NetBox at {url} rejected the request "
                         f"({type(e).__name__}); check NETBOX_TOKEN")
    return nb


if __name__ == "__main__":
    print("NetBox", get_client().status()["netbox-version"])
