"""One command: publish -> bootstrap -> deploy -> health, stopping at the first failure.

No new logic lives here. Each step already fails closed and records its own
lifecycle state; this only runs them in order and reports where it stopped.
Passwords are asked once and held in memory only.
"""
import sys
from getpass import getpass

import postcheck as pc
from bootstrap import bootstrap
from deploy import deploy
from health import run as health_run
from publish import publish


def default_steps(name, console_secret, tacacs_password):
    return [
        ("publish", lambda: 0 if publish(name) else 1),
        ("bootstrap", lambda: bootstrap(name, secret=console_secret)),
        ("deploy", lambda: deploy(name, tacacs_password)),
        ("health", lambda: health_run(name, tacacs_password, apply=True)),
    ]


def provision(name, console_secret="", tacacs_password="", steps=None):
    steps = steps or default_steps(name, console_secret, tacacs_password)
    for label, step in steps:
        print(f"== {label} ==")
        try:
            code = step()
        except Exception as err:
            print(f"{label} crashed: {type(err).__name__}")
            code = 1
        if code != 0:
            print(f"STOPPED at {label}; later steps not run")
            return 1
    print(f"PROVISIONED: {name} (production)")
    return 0


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 1:
        sys.exit("usage: python ztp/provision.py <device-name>")
    console = getpass("enable password for the switch console (Enter if none): ")
    tacacs = getpass(f"TACACS password for {pc.USER}: ")
    return provision(args[0], console, tacacs)


if __name__ == "__main__":
    sys.exit(main())
