# Network ZTP Lab

A zero-touch provisioning (ZTP) lab: a factory-default Cisco Catalyst 2960 is plugged in, finds the provisioning server by DHCP, downloads its own generated config over TFTP, and applies it with no console work.

Built on a Dell PowerEdge R610 (Ubuntu Server 24.04) with an isolated lab network. The design follows common large-scale network automation patterns: inventory as the source of truth, templated config generation, a validated "golden" config, and strict separation between generating and deploying.

## Pipeline

    inventory (YAML) -> template (Jinja2) -> generate -> validate -> publish -> DHCP/TFTP -> switch -> bootstrap -> postcheck

Everything up to "validate" only writes to `output/`. Only a config that passes validation can be published to the TFTP directory.

## What it demonstrates

- **Generation separate from deployment.** The generator can never touch the TFTP root. Publishing is its own step with its own gate.
- **Validation gate.** A config is refused unless it has no unfilled variables, contains the required lines, contains no secrets, and ends correctly. A test checks the output against a known-good file.
- **Safe publishing.** Files are copied atomically (temp file, then rename) so a switch never downloads a half-written config. Each publish keeps a timestamped history copy for rollback.
- **Identity by MAC.** dnsmasq maps the switch's VLAN 1 MAC to its own config file. Unknown devices get an address but no config.
- **Strict templating.** Jinja2 runs with `StrictUndefined`, so a missing variable is an error, not a silent blank.
- **Secrets stay out of Git.** The repo holds a placeholder for the TACACS+ key. The real key lives in a git-ignored `.env` and is injected only into the TFTP copy at publish time; history copies keep the placeholder, and the validator refuses a config containing a real key.
- **TACACS+ logins.** The server runs tac_plus-ng (built from a pinned source commit, managed by systemd). The switch authenticates SSH logins against it and receives privilege 15 from the server's profile.
- **Generated DHCP mapping.** `gen_dhcp.py` writes the per-device dnsmasq host entries from the inventory, so adding a device means adding one YAML file.
- **Drift detection.** `postcheck.py` pulls the running config over SSH and compares it with a freshly generated golden config, order-independent and aware of IOS hidden defaults. The saved running config has the key redacted.

## Repository layout

| Path | Purpose |
| --- | --- |
| `inventory/skus/` | One YAML file per hardware model: platform, template, port ranges |
| `inventory/devices/` | One YAML file per device: hostname, MAC, management IP, interfaces |
| `templates/` | Jinja2 config templates |
| `ztp/generate.py` | Renders a device's golden config into `output/` |
| `ztp/validate.py` | Read-only checks on a generated config |
| `ztp/publish.py` | Validates, saves history, and atomically publishes to the TFTP root, injecting the TACACS+ key into the published copy only |
| `ztp/inject.py` | Reads the key from the git-ignored `.env` and fills the placeholder |
| `ztp/gen_dhcp.py` | Generates per-device dnsmasq host entries from the inventory |
| `ztp/bootstrap.py` | Creates the switch's RSA key over the serial console so SSH works (idempotent) |
| `ztp/postcheck.py`, `ztp/compare.py` | Post-deployment validation over SSH: golden vs running config |
| `ztp/rollback.py` | Restores a previously published config from history |
| `tests/expected/` | Known-good generated output used as a regression fixture |
| `server/ztp-lab.conf` | Static dnsmasq DHCP/TFTP config (per-device entries are generated) |
| `server/tac_plus-ng.cfg.template` | TACACS+ server config with placeholders for the key and password hash |
| `server/tac_plus-ng.service` | systemd unit for the TACACS+ server |

## Usage

    python ztp/gen_dhcp.py
    python ztp/generate.py lab-access-sw01
    python ztp/validate.py lab-access-sw01
    python ztp/publish.py lab-access-sw01
    python ztp/bootstrap.py
    python ztp/postcheck.py lab-access-sw01 <switch-ip>
    python ztp/rollback.py lab-access-sw01

`validate` and `publish` exit non-zero on failure, so they chain safely: `validate && publish`.

Setup: `python3 -m venv venv && source venv/bin/activate && pip install -r requirements.txt`

Secrets: create `.env` in the repo root (git-ignored, mode 600) containing `TACACS_KEY=<shared key>`. `bootstrap.py` runs over the serial console once after the switch's first boot; `postcheck.py` prompts for the TACACS+ password and never stores it.

## Lab environment

- Server: Dell PowerEdge R610, Ubuntu Server 24.04, dnsmasq for DHCP and TFTP bound to the lab NIC only
- Target: Cisco Catalyst 2960 (WS-C2960-24TC-L, IOS 12.2(55)SE12) using IOS AutoInstall over DHCP
- Lab network isolated from the home network
- Access control: tac_plus-ng TACACS+ server on the lab NIC; SSH logins on the switch are authenticated against it

## Roadmap

- [x] Inventory, template, generator, validator, publish gate
- [x] Per-device DHCP mapping and end-to-end boot
- [x] Post-deployment validation: compare the switch's running config with its golden config (Netmiko), ignoring volatile lines
- [x] Rollback procedure
- [x] Generate DHCP host entries from the inventory
- [x] TACACS+ switch logins over SSH, with post-deployment validation over SSH
- [ ] NetBox as an inventory source
- [ ] Device health acceptance checks and CI

## Known limitations

- The published config contains the real TACACS+ key, and TFTP is unauthenticated, so any host on the lab segment could fetch it. Acceptable for an isolated lab; a production design would keep secrets out of the config a device pulls.
- IOS 12.2 on the 2960 offers only a SHA-1 key exchange (`diffie-hellman-group1-sha1`) that current paramiko removed, so `requirements.txt` pins paramiko below 5. Revisit if the switch software is upgraded.
- An RSA key cannot be stored in a config file, so `bootstrap.py` creates it over the serial console after boot.
