"""Post-boot bootstrap over the serial console: make sure SSH is usable.

SSH needs an RSA key, and a key cannot be stored in the config file, so it
has to be created on the device after the config loads. Idempotent.
IOS 12.2 asks for the key size interactively, so we answer its prompt.
"""
import sys

from netmiko import ConnectHandler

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


def bootstrap():
    with ConnectHandler(**SERIAL) as conn:
        conn.enable()
        if ssh_enabled(conn):
            print("SSH already enabled; nothing to do")
            return 0
        print("no RSA key yet; generating (can take a minute)")
        print(generate_key(conn))
        if ssh_enabled(conn):
            print("SSH enabled")
            return 0
        print("SSH still disabled")
        return 1


if __name__ == "__main__":
    sys.exit(bootstrap())
