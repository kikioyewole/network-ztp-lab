"""Post-boot bootstrap over the serial console: make sure SSH is usable.

SSH needs an RSA key, and a key cannot be stored in the config file, so it
has to be created on the device after the config loads. The config is then
saved: the key lives with the saved config, and without a save it is lost on
the next reload. Idempotent.
IOS 12.2 asks for the key size interactively, so we answer its prompt.
"""
import sys
from getpass import getpass

from netmiko import ConnectHandler

from lifecycle_hooks import advance_from, fail_if_provisioning
from os_check import run as os_check_run
from serial_check import run as serial_check_run

SERIAL = {"device_type": "cisco_ios_serial",
          "serial_settings": {"port": "/dev/ttyS0", "baudrate": 9600}}


def ssh_enabled(conn):
    return "SSH Enabled" in conn.send_command("show ip ssh")


def generate_key(conn):
    conn.config_mode()
    out = conn.send_command_timing("crypto key generate rsa",
                                   read_timeout=30, last_read=3)
    if "How many bits" in out:
        out += conn.send_command("2048", expect_string=r"\[OK\]|% (Please|Invalid|Incomplete|Ambiguous)",
                                 read_timeout=240, cmd_verify=False)
    conn.exit_config_mode()
    return out


def save_config(conn):
    out = conn.send_command_timing("write memory", read_timeout=60, last_read=3)
    return "[OK]" in out


def bootstrap(name, secret=""):
    with ConnectHandler(**SERIAL, secret=secret) as conn:
        conn.enable()
        version_text = conn.send_command("show version")
        if not serial_check_run(name, version_text):
            return 1
        if ssh_enabled(conn):
            print("SSH already enabled")
        else:
            print("no RSA key yet; generating (can take a minute)")
            print(generate_key(conn))
            if not ssh_enabled(conn):
                print("SSH still disabled")
                fail_if_provisioning(name, "bootstrap could not enable SSH")
                return 1
            print("SSH enabled")
        if not save_config(conn):
            print("could not save the config")
            fail_if_provisioning(name, "bootstrap could not save the config")
            return 1
        print("config saved")
        if not advance_from(name, "init_config"):
            return 1
        return 0 if os_check_run(name, version_text) else 1


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python ztp/bootstrap.py <device-name>")
    password = getpass("enable password for the switch console (Enter if none): ")
    sys.exit(bootstrap(sys.argv[1], secret=password))
