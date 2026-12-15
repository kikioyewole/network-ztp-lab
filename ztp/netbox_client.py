"""NetBox API client for the ZTP tooling."""
import pynetbox

from inject import load_env


def get_client():
    env = load_env()
    for key in ("NETBOX_URL", "NETBOX_TOKEN"):
        if not env.get(key):
            raise SystemExit(f"{key} is missing from .env")
    nb = pynetbox.api(env["NETBOX_URL"])
    # NetBox v2 tokens need a Bearer header; this pynetbox sends "Token ...".
    nb.http_session.headers["Authorization"] = "Bearer " + env["NETBOX_TOKEN"]
    return nb


if __name__ == "__main__":
    print("NetBox", get_client().status()["netbox-version"])
